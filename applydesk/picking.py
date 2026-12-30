"""Which dossier an application is for, where the Form follows *Create
dossiers* (segment AD4F; rulings 83, 84): the person's own dossiers, those
free to apply for, and the draft's first answers drawn from the one picked.

A dossier is offered once it is minted and while its entry stands, and is
free while no application for it is a draft or submitted: a withdrawn one
frees it. The pick is made at *Start* (`submissions.start`) and kept on
``application.dossier_id``. Reads only; never commits.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from sqlalchemy import exists, select
from sqlalchemy.orm import Session

from applydesk import db, dossier_fields, eligibility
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
    live = {f.key: f for f in dossier_fields.listing(session, exercise)}
    return {
        c.key: values[c.prefill]
        for c in asked
        if c.prefill_mode == "edit"
        and c.prefill in values
        and (field := live.get(c.prefill)) is not None
        and dossier_fields.fits(c, field)
    }
