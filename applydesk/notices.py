"""The emails an exercise's own events cause (segment AD7B): outcome notices
once a release opens, a notice that a result was corrected or withdrawn, the
reminder to drafts, and what changed in the exercise.

A release opened by *Lock* queues its notices in that Lock (`opened`); one set
for later, and the reminders, are found by the mail clock (`due`). An
applicant is emailed only about a result they can read: a submitted
application's, decided, in a release open to applicants. What an email says is
read again as it is written (`showing`), so one corrected while it waits goes
corrected.
"""

from __future__ import annotations

import logging
from collections.abc import Collection, Iterable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import ColumnElement, and_, func, or_, select
from sqlalchemy.orm import Session

from applydesk import (
    audit,
    changes,
    clock,
    email_store,
    exercise_lock,
    messages,
    panels_store,
    process_store,
    sample_data,
    stages,
    standing,
    workflow,
)
from applydesk.models import (
    Application,
    Dossier,
    Exercise,
    ExerciseChange,
    Gate,
    Message,
    Outcome,
    OutcomeDecision,
    OutcomeRelease,
    OutcomeValue,
    Pair,
    Person,
    ResultChange,
)
from applydesk.models import Stage as StageRow

log = logging.getLogger(__name__)

#: How long before the form closes its reminder goes, and how late it may be.
BEFORE = timedelta(days=7)
LATE = timedelta(days=1)

#: An application's dossier: the one it made, or the one it is for.
_ITS_DOSSIER = or_(Dossier.application_id == Application.id, Application.dossier_id == Dossier.id)


def _moment(exercise: Exercise, now: datetime) -> datetime:
    """``now`` for an exercise: a sample's fixed day."""
    if not sample_data.is_sample(exercise.public_id):
        return now
    return clock.moment(exercise.timezone or clock.DEFAULT_ZONE, sample=True)


def _ticked(session: Session, exercise: Exercise, item: str, audience: str) -> bool:
    saved = email_store.sends(session, exercise.public_id)
    return workflow.ticked(saved, exercise.public_id, item, audience)


# --- Who ---------------------------------------------------------------------


@dataclass(frozen=True)
class _Reader:
    """An applicant who can read a result: ``changes`` is how many times it
    was corrected or withdrawn before, so one decided again is a new one."""

    dossier_id: int
    application_id: int
    person_id: int
    changes: int


def _readers(session: Session, outcome_id: int, where: ColumnElement[bool]) -> list[_Reader]:
    changes = (
        select(func.count())
        .select_from(ResultChange)
        .where(ResultChange.outcome_id == outcome_id, ResultChange.dossier_id == Dossier.id)
        .correlate(Dossier)
        .scalar_subquery()
    )
    rows = session.execute(
        select(Dossier.id, Application.id, Application.person_id, changes)
        .join(OutcomeDecision, OutcomeDecision.dossier_id == Dossier.id)
        .join(Application, _ITS_DOSSIER)
        .where(
            OutcomeDecision.outcome_id == outcome_id,
            Dossier.retired_at.is_(None),
            Application.state == "submitted",
            where,
        )
        .order_by(Application.id)
    )
    return [_Reader(*row) for row in rows]


def _evaluators(session: Session, outcome: Outcome) -> list[int]:
    """Everyone paired at a gate the outcome reads (`stages.scope`: those
    since the outcome before it) that was sent, once each."""
    at = session.scalar(select(StageRow.position).where(StageRow.id == outcome.stage_id))
    before = session.scalar(
        select(func.max(StageRow.position))
        .join(Outcome, Outcome.stage_id == StageRow.id)
        .where(
            Outcome.exercise_id == outcome.exercise_id,
            Outcome.retired_at.is_(None),
            StageRow.retired_at.is_(None),
            StageRow.position < at,
        )
    )
    return list(
        session.scalars(
            select(Pair.person_id)
            .join(Gate, Gate.id == Pair.gate_id)
            .join(StageRow, StageRow.id == Gate.stage_id)
            .where(
                Gate.exercise_id == outcome.exercise_id,
                Gate.retired_at.is_(None),
                Gate.rr_state.in_(workflow.SENT),
                StageRow.retired_at.is_(None),
                StageRow.position < at,
                StageRow.position > (-1 if before is None else before),
            )
            .group_by(Pair.person_id)
            .order_by(Pair.person_id)
        )
    )


@dataclass(frozen=True)
class Told:
    """Whom an outcome's release emails, as Process ticks it: applicants with
    a result, or not; and how many evaluators."""

    applicants: bool
    evaluators: int


def told(session: Session, public_id: str) -> dict[str, Told]:
    """Each outcome's `Told`, by key: what Dossiers' prompts say."""
    exercise = session.scalar(select(Exercise).where(Exercise.public_id == public_id))
    if exercise is None:
        return {}
    saved = email_store.sends(session, public_id)
    out: dict[str, Told] = {}
    for o in session.scalars(
        select(Outcome).where(Outcome.exercise_id == exercise.id, Outcome.retired_at.is_(None))
    ):
        applicants, evaluators = (
            reaches and workflow.ticked(saved, public_id, o.key, who)
            for reaches, who in (
                (o.reaches_applicants, workflow.APPLICANTS),
                (o.reaches_evaluators, workflow.EVALUATORS),
            )
        )
        out[o.key] = Told(applicants, len(_evaluators(session, o)) if evaluators else 0)
    return out


# --- Outcome notices ---------------------------------------------------------


def _announce(
    session: Session, exercise: Exercise, release: OutcomeRelease, outcome: Outcome,
    dossiers: Collection[int] | None = None,
) -> int:  # fmt: skip
    """A release's notices, where Process ticks them: to each applicant who
    can read a result (of ``dossiers``, else all), or each evaluator. How
    many were queued."""
    if release.audience == "reviewers":
        if dossiers is not None or not _ticked(session, exercise, outcome.key, workflow.EVALUATORS):
            return 0
        # One a server is about to write, for a release withdrawn since, says this.
        held = set(
            session.scalars(
                select(Message.person_id).where(
                    Message.exercise_id == exercise.id,
                    Message.item == outcome.key,
                    Message.kind == "outcome-evaluators",
                    messages.unwritten(),
                )
            )
        )
        return sum(
            messages.queue(
                session,
                Message(
                    exercise_id=exercise.id,
                    person_id=person_id,
                    kind="outcome-evaluators",
                    item=outcome.key,
                    audience=workflow.EVALUATORS,
                    occasion=f"outcome:{release.id}:person:{person_id}",
                ),
            )
            for person_id in _evaluators(session, outcome)
            if person_id not in held
        )
    if not _ticked(session, exercise, outcome.key, workflow.APPLICANTS):
        return 0
    only = Dossier.id.is_not(None) if dossiers is None else Dossier.id.in_(dossiers)
    readers = _readers(session, outcome.id, only)
    # A correction not yet written would say the same result: this one goes
    # instead, unless a server is already about to write it. So would a notice
    # of a release withdrawn since, if a server holds it.
    about = (Message.exercise_id == exercise.id, Message.item == outcome.key)
    messages.stop(
        session,
        "replaced",
        *about,
        Message.kind == "correction",
        Message.application_id.in_([r.application_id for r in readers]),
    )
    going = set(
        session.scalars(
            select(Message.application_id).where(
                *about,
                Message.kind.in_(("correction", "outcome-applicants")),
                messages.unwritten(),
            )
        )
    )
    return sum(
        _notify(session, exercise, release, outcome, r)
        for r in readers
        if r.application_id not in going
    )


def _notify(
    session: Session, exercise: Exercise, release: OutcomeRelease, outcome: Outcome, r: _Reader
) -> bool:
    """Queue one applicant's notice, or put back one canceled while their
    application was returned to draft; whether either."""
    occasion = f"outcome:{release.id}:{r.application_id}:{r.changes}"
    if messages.queue(
        session,
        Message(
            exercise_id=exercise.id,
            person_id=r.person_id,
            application_id=r.application_id,
            kind="outcome-applicants",
            item=outcome.key,
            audience=workflow.APPLICANTS,
            occasion=occasion,
        ),
    ):
        return True
    return messages.put_back(session, occasion)


def _unannounced(now: datetime) -> ColumnElement[bool]:
    return and_(
        OutcomeRelease.withdrawn_at.is_(None),
        OutcomeRelease.notified_at.is_(None),
        or_(OutcomeRelease.opens_at.is_(None), OutcomeRelease.opens_at <= now),
        Outcome.retired_at.is_(None),
    )


def opened(session: Session, exercise: Exercise, now: datetime) -> int:
    """The notices of each of the exercise's releases open by ``now`` that
    has had none, once: how many were queued. The caller holds the
    exercise's lock. Flushes."""
    session.flush()
    queued = 0
    for release, outcome in session.execute(
        select(OutcomeRelease, Outcome)
        .join(Outcome, Outcome.id == OutcomeRelease.outcome_id)
        .where(Outcome.exercise_id == exercise.id, _unannounced(now))
        .order_by(OutcomeRelease.id)
    ).all():
        queued += _announce(session, exercise, release, outcome)
        release.notified_at = now
    session.flush()
    return queued


def decided(session: Session, exercise: Exercise, dossiers: dict[int, set[int]]) -> int:
    """The notices of results first decided in an outcome already open to
    applicants: ``dossiers``, by the outcome's ID. As `opened`."""
    queued = 0
    for outcome_id, those in dossiers.items():
        for release, outcome in session.execute(
            select(OutcomeRelease, Outcome)
            .join(Outcome, Outcome.id == OutcomeRelease.outcome_id)
            .where(
                OutcomeRelease.outcome_id == outcome_id,
                OutcomeRelease.audience == "applicants",
                OutcomeRelease.withdrawn_at.is_(None),
            )
        ).all():
            queued += _announce(session, exercise, release, outcome, those)
    return queued


def submitted(session: Session, exercise: Exercise, application: Application) -> int:
    """The notices of results already open to applicants that a submission
    makes its own to read: returned to draft, or not yet begun, when they
    went. None about an outcome it has had an email about: one corrected
    since was the operator's to tell. In the submit's transaction."""
    session.flush()
    dossier = session.scalar(
        select(Dossier.id)
        .join(Application, _ITS_DOSSIER)
        .where(Application.id == application.id, Dossier.retired_at.is_(None))
    )
    if dossier is None:
        return 0
    queued = 0
    for release, outcome in session.execute(
        select(OutcomeRelease, Outcome)
        .join(Outcome, Outcome.id == OutcomeRelease.outcome_id)
        .where(
            Outcome.exercise_id == exercise.id,
            Outcome.retired_at.is_(None),
            OutcomeRelease.audience == "applicants",
            OutcomeRelease.withdrawn_at.is_(None),
            OutcomeRelease.notified_at.is_not(None),
            or_(
                OutcomeRelease.opens_at.is_(None),
                OutcomeRelease.opens_at <= _moment(exercise, datetime.now(UTC)),
            ),
        )
    ).all():
        had = select(Message.id).where(
            Message.application_id == application.id,
            Message.item == outcome.key,
            Message.state != messages.CANCELED,
        )
        if session.scalar(had.limit(1)) is None:
            queued += _announce(session, exercise, release, outcome, {dossier})
    return queued


# --- Corrected or withdrawn --------------------------------------------------


@dataclass(frozen=True)
class Changed:
    """A result applicants could read that a Lock changed: its kept row, its
    outcome, whether another shows in its place, and whether the operator
    ticked *Email*."""

    change: ResultChange
    outcome: str
    showing: bool
    email: bool


def changed(session: Session, exercise: Exercise, found: Iterable[Changed]) -> int:
    """What waits about each result changed is settled: one still showing
    goes as it now reads, one gone is canceled. Then, where asked, its
    applicant is emailed, unless one waiting already tells them. How many
    were queued. Flushes."""
    session.flush()
    queued = 0
    for c in found:
        if not c.change.to_applicant:
            continue
        row = session.execute(
            select(Application.id, Application.person_id)
            .join(Dossier, _ITS_DOSSIER)
            .where(Dossier.id == c.change.dossier_id, Application.state == "submitted")
        ).first()
        if row is None:
            continue
        application_id, person_id = row
        about = (Message.application_id == application_id, Message.item == c.outcome)
        waits = select(Message.id).where(*about, messages.unwritten())
        if not c.showing:
            messages.stop(session, "withdrawn", *about)
            # A correction a server is about to write will say so; a notice
            # of the result will find none, and not go.
            waits = waits.where(Message.kind == "correction")
        if session.scalar(waits.limit(1)) is not None:
            continue
        if c.email:
            queued += messages.queue(
                session,
                Message(
                    exercise_id=exercise.id,
                    person_id=person_id,
                    application_id=application_id,
                    kind="correction",
                    item=c.outcome,
                    audience=workflow.APPLICANTS,
                    occasion=f"correction:{c.change.id}",
                ),
            )
    return queued


def withdrawn(session: Session, exercise: Exercise, outcome: str) -> None:
    """A release taken back: nothing waiting about it goes."""
    messages.stop(
        session,
        "withdrawn",
        Message.exercise_id == exercise.id,
        Message.item == outcome,
    )


# --- Changes to the exercise --------------------------------------------------


class Stale(Exception):
    """The changes waiting are not those the page listed."""


def _waiting(
    session: Session, public_id: str, marks: Collection[str]
) -> tuple[Exercise, list[ExerciseChange]]:
    """The exercise, locked, and its changes waiting, where they are the ones
    the page listed (``marks``); `Stale` where not."""
    exercise = panels_store.lock(session, public_id)
    if exercise.archived_at is not None:
        raise email_store.Refused(standing.ARCHIVED.message, key=standing.ARCHIVED.key)
    _, found = changes.waiting(session, public_id)
    if not found or {changes.mark(c) for c in found} != set(marks):
        raise Stale
    return exercise, found


def tell(session: Session, public_id: str, marks: Collection[str], actor: Person | None) -> int:
    """*Email everyone concerned*: one email to each person a waiting change
    concerns, and the changes are told. How many were queued. Works on a
    closed exercise, whose close may be the news. Flushes."""
    exercise, found = _waiting(session, public_id, marks)
    now = datetime.now(UTC)
    batch = max(c.id for c in found)
    who = set[int]().union(*(changes.concerned(session, exercise, c) for c in found))
    for c in found:
        c.told_at = now
    queued = sum(
        messages.queue(
            session,
            Message(
                exercise_id=exercise.id,
                person_id=person_id,
                kind="change",
                item=str(batch),
                audience=workflow.APPLICANTS,
                occasion=f"change:{batch}:{person_id}",
            ),
        )
        for person_id in sorted(who)
    )
    audit.write_event(
        session,
        event_type="exercise.changes_told",
        actor=actor,
        exercise=exercise,
        payload=audit.counts(changes=len(found), emails=queued),
    )
    session.flush()
    return queued


def dismiss(session: Session, public_id: str, marks: Collection[str], actor: Person | None) -> None:
    """*Nothing to send*: the waiting changes leave Home, emailing nobody."""
    exercise, found = _waiting(session, public_id, marks)
    now = datetime.now(UTC)
    for c in found:
        c.dismissed_at = now
    audit.write_event(
        session,
        event_type="exercise.changes_dismissed",
        actor=actor,
        exercise=exercise,
        payload=audit.counts(changes=len(found)),
    )
    session.flush()


def changes_for(session: Session, exercise: Exercise, batch: int, person_id: int) -> str:
    """What one email says changed: those told together with change ``batch``
    that still concern the person, oldest first, one to a line; else empty."""
    told_at = select(ExerciseChange.told_at).where(ExerciseChange.id == batch).scalar_subquery()
    found = session.scalars(
        select(ExerciseChange)
        .where(ExerciseChange.exercise_id == exercise.id, ExerciseChange.told_at == told_at)
        .order_by(ExerciseChange.changed_at, ExerciseChange.id)
    ).all()
    return "\n".join(
        f"- {changes.text(c, exercise.timezone)}"
        for c in found
        if person_id in changes.concerned(session, exercise, c)
    )


# --- As it is written --------------------------------------------------------


def showing(
    session: Session, exercise: Exercise, outcome: str, application_id: int, now: datetime
) -> str:
    """The result the applicant can read now, else empty."""
    return (
        session.scalar(
            select(OutcomeValue.label)
            .join(OutcomeDecision, OutcomeDecision.value_id == OutcomeValue.id)
            .join(Outcome, Outcome.id == OutcomeDecision.outcome_id)
            .join(Dossier, Dossier.id == OutcomeDecision.dossier_id)
            .join(Application, _ITS_DOSSIER)
            .where(
                Application.id == application_id,
                Application.state == "submitted",
                Dossier.retired_at.is_(None),
                _open(exercise, outcome, "applicants", now),
            )
        )
        or ""
    )


def stage_name(session: Session, exercise: Exercise, plan: stages.Plan, outcome: str) -> str:
    """An outcome's stage as the pages name it; one since removed on
    Process, its own label."""
    found = (st.label for st in plan.stages if any(c.key == outcome for c in st.columns))
    return next(found, "") or (
        session.scalar(
            select(Outcome.label).where(Outcome.exercise_id == exercise.id, Outcome.key == outcome)
        )
        or ""
    )


def _open(exercise: Exercise, outcome: str, audience: str, now: datetime) -> ColumnElement[bool]:
    return and_(
        Outcome.exercise_id == exercise.id,
        Outcome.key == outcome,
        Outcome.retired_at.is_(None),
        select(OutcomeRelease.id)
        .where(
            OutcomeRelease.outcome_id == Outcome.id,
            OutcomeRelease.audience == audience,
            OutcomeRelease.withdrawn_at.is_(None),
            or_(
                OutcomeRelease.opens_at.is_(None),
                OutcomeRelease.opens_at <= _moment(exercise, now),
            ),
        )
        .exists(),
    )


def open_to_evaluators(session: Session, exercise: Exercise, outcome: str, now: datetime) -> bool:
    asked = select(Outcome.id).where(_open(exercise, outcome, "reviewers", now))
    return session.scalar(asked) is not None


# --- What the clock finds ----------------------------------------------------


def due(session: Session, now: datetime) -> int:
    """Queue what the time alone causes: the notices of releases that have
    opened, and reminders. One exercise at a time, each committed, so one
    that fails is logged and holds up no other."""
    queued = 0
    live = and_(Exercise.archived_at.is_(None), Exercise.deleted_at.is_(None))
    opening = session.scalars(
        select(Exercise.public_id)
        .join(Outcome, Outcome.exercise_id == Exercise.id)
        .join(OutcomeRelease, OutcomeRelease.outcome_id == Outcome.id)
        .where(live, _unannounced(now))
        .distinct()
    ).all()
    # A close is kept as the exercise's own wall clock reads: a day either
    # side takes in every zone.
    closing = session.scalars(
        select(Exercise.public_id)
        .join(StageRow, StageRow.exercise_id == Exercise.id)
        .where(
            live,
            Exercise.closed_at.is_(None),
            StageRow.retired_at.is_(None),
            StageRow.form_state == "open",
            StageRow.ends_at.between(now + BEFORE - LATE - LATE, now + BEFORE + LATE),
        )
        .distinct()
    ).all()
    session.rollback()
    for public_ids, work in ((opening, _opened_now), (closing, _remind)):
        for public_id in public_ids:
            try:
                queued += work(session, public_id, now)
                session.commit()
            except Exception:
                log.exception(
                    "emails could not be queued",
                    extra={"event": "applydesk.mail_unqueued", "exercise": public_id},
                )
                session.rollback()
    return queued


def _held(session: Session, public_id: str) -> Exercise | None:
    exercise = exercise_lock.take(session, public_id)
    return None if exercise is None or exercise.archived_at is not None else exercise


def _opened_now(session: Session, public_id: str, now: datetime) -> int:
    exercise = _held(session, public_id)
    return opened(session, exercise, _moment(exercise, now)) if exercise is not None else 0


def _remind_at(session: Session, public_id: str) -> datetime | None:
    """When an open form's drafts are reminded; None for one with no end."""
    form = process_store.stored_form(session, public_id)
    zone = session.scalar(select(Exercise.timezone).where(Exercise.public_id == public_id))
    if form is None or form.state != "open" or form.ends_at is None:
        return None
    return clock.at_wall(form.ends_at - BEFORE, zone or clock.DEFAULT_ZONE)


def too_late(session: Session, public_id: str, queued: datetime, now: datetime) -> bool:
    """Whether a reminder ``queued`` in its time has waited past it. One an
    operator tries again after that is queued later, and goes."""
    at = _remind_at(session, public_id)
    return at is not None and clock.aware(queued) <= at + LATE < now


def _remind(session: Session, public_id: str, now: datetime) -> int:
    """The reminder to each draft begun before its time, once per
    application, and not when its time passed over a day ago."""
    at = _remind_at(session, public_id)
    if at is None or not at <= now <= at + LATE:
        return 0
    drafts = (
        select(Application)
        .join(Exercise, Exercise.id == Application.exercise_id)
        .where(
            Exercise.public_id == public_id,
            Application.state == "draft",
            Application.started_at <= at,
            ~select(Message.id)
            .where(Message.application_id == Application.id, Message.kind == "reminder")
            .exists(),
        )
        .order_by(Application.id)
    )
    if session.scalar(drafts.limit(1)) is None:
        return 0
    exercise = _held(session, public_id)
    if exercise is None or not _ticked(session, exercise, "reminder", workflow.APPLICANTS):
        return 0
    return sum(
        messages.queue(
            session,
            Message(
                exercise_id=exercise.id,
                person_id=a.person_id,
                application_id=a.id,
                kind="reminder",
                item="reminder",
                audience=workflow.APPLICANTS,
                occasion=f"reminder:{a.id}",
            ),
        )
        for a in session.scalars(drafts).all()
    )
