"""Which dossier an application is for, where the Form follows *Create
dossiers* (segment AD4F; rulings 83, 84): the person's own dossiers, those
free to apply for, and the draft's first answers drawn from the one picked.

A dossier is offered once it is minted and while its entry stands, and is
free while no application for it is a draft or submitted: a withdrawn one
frees it. The pick is made at *Start* (`submissions.start`) and kept on
``application.dossier_id``. At submit its *Pre-fill, editable* answers are
written back to the dossier's fields (``write_back``); a *Show only* question
takes no answer and is drawn from its field (``shown``). Never commits.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, cast

from sqlalchemy import exists, select
from sqlalchemy.orm import Session

from applydesk import audit, db, dossier_fields, eligibility
from applydesk.models import Application, Candidate, Dossier, Exercise, Person
from applydesk.sample_data import FormCard

#: The states in which an application holds its dossier.
LIVE = ("draft", "submitted")


@dataclass(frozen=True)
class Offered:
    """One of the person's dossiers: its row, its ID, what it goes by, and
    whether it may be applied for."""

    row_id: int
    public_id: str
    title: str
    free: bool


def offered(session: Session, exercise: Exercise, person: Person) -> tuple[Offered, ...]:
    """The person's dossiers in the exercise, in the order their entries
    were added; an entry whose dossier is not yet minted is left out. An
    untitled one is *Dossier n*, by its place among the person's entries."""
    taken = exists().where(Application.dossier_id == Dossier.id, Application.state.in_(LIVE))
    rows = session.execute(
        select(Candidate.title, Dossier.id, Dossier.public_id, taken)
        .outerjoin(Dossier, (Dossier.candidate_id == Candidate.id) & Dossier.retired_at.is_(None))
        .where(
            Candidate.exercise_id == exercise.id,
            Candidate.person_id == person.id,
            Candidate.removed_at.is_(None),
        )
        .order_by(Candidate.added_at, Candidate.id)
    ).all()
    return tuple(
        Offered(row_id, public_id, title.strip() or f"Dossier {n}", not held)
        for n, (title, row_id, public_id, held) in enumerate(rows, start=1)
        if row_id is not None  # pyright: ignore[reportUnnecessaryComparison]  -- an outer join
    )


def free_of(exercise_id: str, person_id: int | None) -> tuple[Offered, ...]:
    """The person's dossiers free to apply for, read in a session of their
    own for a page; none where no Create dossiers is on the timeline."""
    if person_id is None:
        return ()
    session = db.new_session()
    try:
        exercise = session.scalar(select(Exercise).where(Exercise.public_id == exercise_id))
        person = session.get(Person, person_id)
        if exercise is None or person is None or not eligibility.from_dossiers(session, exercise):
            return ()
        return tuple(d for d in offered(session, exercise, person) if d.free)
    finally:
        session.close()


def _drawn(card: FormCard, value: Any) -> Any:
    """A field's value as its question draws it: a choose-any field's one
    pick, kept as a list, is its value once the field is choose one
    (`dossier_fields.rule_view`); None where the question cannot draw it."""
    if card.type == "list" and card.exclusive and isinstance(value, list):
        picks = cast(list[Any], value)
        return picks[0] if len(picks) == 1 else None
    return value


def fitting(
    session: Session, exercise: Exercise, asked: tuple[FormCard, ...]
) -> tuple[FormCard, ...]:
    """The questions linked *Pre-fill, editable* to a live field they fit."""
    live = {f.key: f for f in dossier_fields.listing(session, exercise)}
    return tuple(
        c
        for c in asked
        if c.prefill_mode == "edit"
        and (field := live.get(c.prefill)) is not None
        and dossier_fields.fits(c, field)
    )


def first_answers(
    session: Session, exercise: Exercise, dossier_id: int, asked: tuple[FormCard, ...]
) -> dict[str, Any]:
    """What a draft for the dossier starts with: each question linked
    *Pre-fill, editable*, by key, with its field's value; a field no longer
    kept, or one the question no longer fits, gives none."""
    held = session.scalar(
        select(Candidate.fields)
        .join(Dossier, Dossier.candidate_id == Candidate.id)
        .where(Dossier.id == dossier_id)
    )
    values = held or {}
    return {
        c.key: _drawn(c, values[c.prefill])
        for c in fitting(session, exercise, asked)
        if c.prefill in values
    }


def entry_of(session: Session, application: Application) -> Candidate | None:
    """The Create dossiers entry ``application`` is for, locked and read
    afresh, so an upload or a removal and this submit take turns; None once
    it was removed, its dossier retired."""
    return session.scalar(
        select(Candidate)
        .join(Dossier, Dossier.candidate_id == Candidate.id)
        .where(
            Dossier.id == application.dossier_id,
            Dossier.retired_at.is_(None),
            Candidate.removed_at.is_(None),
        )
        .with_for_update(of=Candidate)
        .execution_options(populate_existing=True)
    )


def write_back(
    session: Session,
    exercise: Exercise,
    application: Application,
    entry: Candidate,
    asked: tuple[FormCard, ...],
    actor: Person,
) -> dict[str, str]:
    """Each *Pre-fill, editable* answer written over its field on the
    dossier's entry; a blank one clears it. An answer its field's rules
    refuse is returned by its question's key, and nothing is written. A
    field no longer kept is passed over, and one the question no longer
    fits, or whose value it cannot draw, is not cleared by a blank, which
    its applicant never saw filled.
    Audited once with the fields changed. Flushes."""
    answers: Mapping[str, Any] = application.answers or {}
    live = {f.key: f for f in dossier_fields.listing(session, exercise)}
    before = dict(entry.fields or {})
    after = dict(before)
    found: dict[str, str] = {}
    for card in asked:
        field = live.get(card.prefill) if card.prefill_mode == "edit" else None
        if field is None:
            continue
        value = answers.get(card.key)
        if value is None and (
            not dossier_fields.fits(card, field) or _drawn(card, before.get(field.key)) is None
        ):
            continue
        said = dossier_fields.check(field, value)
        if said:
            found[card.key] = said
        elif value is None:
            after.pop(field.key, None)
        else:
            after[field.key] = value
    if found:
        return found
    changed = sorted(k for k in before.keys() | after.keys() if before.get(k) != after.get(k))
    if changed:
        entry.fields = after or None
        session.flush()
        audit.write_event(
            session,
            event_type="candidate.fields_written",
            actor=actor,
            exercise=exercise,
            payload=audit.counts(changed=len(changed)),
            refs={
                "application_id": application.id,
                "candidate_id": entry.id,
            },
            context={"fields": ", ".join(changed)},
        )
    return {}


@dataclass(frozen=True)
class Held:
    """The dossier an application is for, as its page reads it: whether it
    was removed, and its live fields' values by key, as text."""

    removed: bool
    fields: Mapping[str, str]


def held(application_id: str) -> Held | None:
    """The dossier the application is for, read in a session of its own;
    None for one that names none (a Form first)."""
    session = db.new_session()
    try:
        row = session.execute(
            select(Candidate, Dossier.retired_at, Exercise)
            .join(Dossier, Dossier.candidate_id == Candidate.id)
            .join(Application, Application.dossier_id == Dossier.id)
            .join(Exercise, Exercise.id == Application.exercise_id)
            .where(Application.public_id == application_id)
        ).one_or_none()
        if row is None:
            return None
        entry, retired_at, exercise = row
        values = entry.fields or {}
        return Held(
            retired_at is not None or entry.removed_at is not None,
            {
                f.key: dossier_fields.text(values.get(f.key))
                for f in dossier_fields.listing(session, exercise)
            },
        )
    finally:
        session.close()
