"""Changes to a published exercise that people are told about (segment
AD3, R5 and R6): recorded here, shown on the applicant's exercise page
and on Home, whose *Email everyone concerned* emails what is not yet told
(`notices.tell`, segment AD7B), or whose *Nothing to send* drops it from there.

A kind has at most one entry not yet told. A further change to it before
then updates that entry, whose ``before`` stays what people last knew, and
a change back to it takes the entry off, except a closing date's that
someone began applying under meanwhile: they are told it is back (the
author, 2026-12-31), and the next move starts an entry of its own. The audit trail keeps each
(`exercise.change_noted`).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from applydesk import audit, clock, db, eligibility
from applydesk.models import (
    Application,
    ApplicationVersion,
    Candidate,
    Exercise,
    ExerciseChange,
    Invitee,
    Person,
    Stage,
)

#: The four kinds (R5).
CLOSING_DATE = "closing_date"
FORM = "form"
RESULTS_EXPECTED = "results_expected"
CLOSED = "closed"


@dataclass(frozen=True)
class Entry:
    """One change as the pages list it. ``by`` and ``people``, how many it
    concerns, are Home's, as is ``mark``, which a post names to say what its
    page listed."""

    text: str
    when: str
    by: str = ""
    people: int = 0
    mark: str = ""


def mark(change: ExerciseChange) -> str:
    """The entry as it stands: a further change to it makes another, though
    it comes back to the same value."""
    at = clock.aware(change.changed_at).timestamp()
    return f"{change.id}.{at}.{change.before}.{change.after}"


def _form_stage(session: Session, exercise: Exercise) -> Stage | None:
    return session.scalar(
        select(Stage).where(
            Stage.exercise_id == exercise.id, Stage.kind == "form", Stage.retired_at.is_(None)
        )
    )


def _has_opened(session: Session, exercise: Exercise) -> bool:
    """Whether the form ever opened, though it be off the timeline now: a
    removed one's stage keeps its state (`process_store.save`)."""
    return (
        session.scalar(
            select(Stage.id)
            .where(Stage.exercise_id == exercise.id, Stage.form_state.in_(("open", "closed")))
            .limit(1)
        )
        is not None
    )


def moment(wall: datetime | None, zone: str | None) -> str:
    """An end on the exercise's wall clock as the moment it stands for, so
    a change of timezone alone counts as moving it; "" for none."""
    if wall is None:
        return ""
    there = wall.replace(tzinfo=ZoneInfo(zone or clock.DEFAULT_ZONE))
    return there.astimezone(UTC).isoformat(timespec="minutes")


def closing_at(session: Session, exercise: Exercise) -> str:
    """When applications close, as stored now (`moment`)."""
    form = _form_stage(session, exercise)
    end = form.ends_at if form is not None else None
    if end is not None and end.tzinfo is not None:  # a wall clock, kept as UTC
        end = end.astimezone(UTC).replace(tzinfo=None)
    return moment(end, exercise.timezone)


def pending(session: Session, exercise: Exercise, kind: str) -> ExerciseChange | None:
    """The kind's entry nobody has been told of yet, one moved back apart."""
    return session.scalar(
        select(ExerciseChange).where(
            ExerciseChange.exercise_id == exercise.id,
            ExerciseChange.kind == kind,
            ExerciseChange.told_at.is_(None),
            ExerciseChange.dismissed_at.is_(None),
            ExerciseChange.before != ExerciseChange.after,
        )
    )


def note(
    session: Session,
    exercise: Exercise,
    kind: str,
    before: str,
    after: str,
    actor: Person | None,
) -> None:
    """Record that ``kind`` went from ``before`` to ``after``, once the form
    has opened: before that nobody has applied. A form taken off the
    timeline counts (Codex on #4554), so one put back with its old closing
    date is no change. The caller holds the exercise's lock, and flushed
    what it changed."""
    if before == after or not _has_opened(session, exercise):
        return
    now = datetime.now(UTC)
    entry = pending(session, exercise, kind)
    if entry is None:
        entry = ExerciseChange(exercise_id=exercise.id, kind=kind, before=before, since=now)
        session.add(entry)
    entry.after = after
    entry.changed_at = now
    entry.changed_by_id = actor.id if actor is not None else None
    session.flush()
    if _is_back(entry) and not (kind == CLOSING_DATE and concerned(session, exercise, entry)):
        session.delete(entry)
        session.flush()
    audit.write_event(
        session,
        event_type="exercise.change_noted",
        actor=actor,
        exercise=exercise,
        payload=audit.changes({kind: [before, after]}),
    )


def _is_back(change: ExerciseChange) -> bool:
    """Whether it moved and is again what people last knew."""
    return change.before == change.after


def note_reopened(session: Session, exercise: Exercise, actor: Person | None) -> None:
    """*Reopen exercise*, where its close was recorded."""
    last = session.scalar(
        select(ExerciseChange)
        .where(ExerciseChange.exercise_id == exercise.id, ExerciseChange.kind == CLOSED)
        .order_by(ExerciseChange.id.desc())
        .limit(1)
    )
    if last is not None and last.after == "closed":
        note(session, exercise, CLOSED, "closed", "open", actor)


def concerned(session: Session, exercise: Exercise, change: ExerciseChange) -> set[int]:
    """Who the change concerns (R5): those with an application now submitted
    or in draft, begun before it, whatever they have done since; for *Results
    expected*, those with one now submitted, first submitted before it; for
    the closing date, also those named to apply before it, begun or not; for
    one moved and now back, only those who began while it was moved. A
    withdrawn application alone concerns nobody."""
    at = change.changed_at
    held = select(Application.person_id).where(Application.exercise_id == exercise.id)
    if change.kind == RESULTS_EXPECTED:
        # A submission returned and made again clears `submitted_at`; its
        # versions keep the first. A sample's application has none.
        first = (
            select(func.min(ApplicationVersion.submitted_at))
            .where(ApplicationVersion.application_id == Application.id)
            .scalar_subquery()
        )
        when = func.coalesce(first, Application.submitted_at)
        who = held.where(Application.state == "submitted", when <= at)
    else:
        who = held.where(
            Application.state.in_(("submitted", "draft")), Application.started_at <= at
        )
        if _is_back(change):
            who = who.where(Application.started_at > change.since)
    found = set(session.scalars(who))
    if change.kind == CLOSING_DATE and not _is_back(change):
        found |= named(session, exercise, at)
    return found


def named(session: Session, exercise: Exercise, by: datetime | None = None) -> set[int]:
    """Those invited or named to apply, by then where ``by`` is given, but
    not one whose applications are all withdrawn."""
    kind: type[Candidate] | type[Invitee]
    if eligibility.from_dossiers(session, exercise):
        kind = Candidate
    elif exercise.eligibility == "invitation":
        kind = Invitee
    else:
        return set()
    held = select(Application.person_id).where(Application.exercise_id == exercise.id)
    live = held.where(Application.state.in_(("submitted", "draft")))
    who = select(kind.person_id).where(
        kind.exercise_id == exercise.id,
        kind.removed_at.is_(None),
        # Beginning after it keeps it (Codex on #4554).
        or_(kind.person_id.not_in(held), kind.person_id.in_(live)),
    )
    if by is not None:
        who = who.where(kind.added_at <= by)
    return set(session.scalars(who))


def text(change: ExerciseChange, zone: str | None) -> str:
    was, now = change.before, change.after
    if change.kind == CLOSING_DATE:
        was, now = (
            clock.day_and_time(datetime.fromisoformat(v), zone) if v else "" for v in (was, now)
        )
        if _is_back(change):
            return f"Closing date is {now} again" if now else "Closing date removed again"
        if not now:
            return f"Closing date removed (it was {was})"
        return f"Closing date moved from {was} to {now}" if was else f"Closing date set to {now}"
    if change.kind == FORM:
        return "The application form's questions changed"
    if change.kind == RESULTS_EXPECTED:
        if not now:
            return f"Results expected removed (it was “{was}”)"
        return (
            f"Results expected changed from “{was}” to “{now}”"
            if was
            else f"Results expected set to “{now}”"
        )
    if now == "closed":
        return "The exercise was closed before all its results were released"
    return "The exercise was reopened"


def shown(session: Session, public_id: str) -> tuple[Exercise | None, list[ExerciseChange]]:
    """The exercise's changes, newest first. The closing date's only while
    the date governs: a form closed by hand, kept closed or closed with
    its exercise did not close on it, and one whose stage is back in draft may move
    again before anyone sees it."""
    exercise = session.scalar(select(Exercise).where(Exercise.public_id == public_id))
    if exercise is None:
        return None, []
    found = session.scalars(
        select(ExerciseChange)
        .where(ExerciseChange.exercise_id == exercise.id)
        .order_by(ExerciseChange.changed_at.desc(), ExerciseChange.id.desc())
    ).all()
    form = _form_stage(session, exercise)
    dated = (
        exercise.closed_at is None
        and form is not None
        and form.form_state == "open"
        and form.status == "published"
    )
    # One moved back says what the date is, so not once it has moved again,
    # nor when those who began meanwhile have all withdrawn.
    moved = max((c.id for c in found if c.kind == CLOSING_DATE and not _is_back(c)), default=0)
    return exercise, [
        c
        for c in found
        if (dated or c.kind != CLOSING_DATE)
        and not (_is_back(c) and (c.id < moved or not concerned(session, exercise, c)))
    ]


def waiting(session: Session, public_id: str) -> tuple[Exercise | None, list[ExerciseChange]]:
    """The exercise's changes neither told nor dismissed, newest first."""
    exercise, found = shown(session, public_id)
    return exercise, [c for c in found if c.told_at is None and c.dismissed_at is None]


def untold(public_id: str) -> tuple[Entry, ...]:
    """Home's list: every change not yet told, whoever it concerns."""
    session = db.new_session()
    try:
        exercise, found = waiting(session, public_id)
        if exercise is None:
            return ()
        out: list[Entry] = []
        for c in found:
            who = session.get(Person, c.changed_by_id) if c.changed_by_id is not None else None
            out.append(
                Entry(
                    text(c, exercise.timezone),
                    clock.day_and_time(c.changed_at, exercise.timezone),
                    who.label if who is not None else "",
                    len(concerned(session, exercise, c)),
                    mark(c),
                )
            )
        return tuple(out)
    finally:
        session.close()


def concerning(public_id: str, person_id: int | None) -> tuple[Entry, ...]:
    """The applicant's list: the changes that concern the person."""
    if person_id is None:
        return ()
    session = db.new_session()
    try:
        exercise, found = shown(session, public_id)
        if exercise is None:
            return ()
        return tuple(
            Entry(text(c, exercise.timezone), clock.day_and_time(c.changed_at, exercise.timezone))
            for c in found
            if person_id in concerned(session, exercise, c)
        )
    finally:
        session.close()
