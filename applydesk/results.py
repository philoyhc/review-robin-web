"""What applicants read of their results (segment AD7A): each outcome
released to them with the value decided, when it showed or was corrected,
or that it was withdrawn; and, for operators, what each said before."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import select

from applydesk import clock, db, process_store, sample_data, stages
from applydesk.models import (
    Dossier,
    Exercise,
    Outcome,
    OutcomeDecision,
    OutcomeRelease,
    Person,
    ResultChange,
)


@dataclass(frozen=True)
class Result:
    """One outcome's result as its applicant reads it. One withdrawn has no
    ``value`` and ``withdrawn``, the day; one that differs from what they
    could read before has ``corrected``, the day and time; any other
    ``released``, the day."""

    label: str
    value: str = ""
    released: str = ""
    corrected: str = ""
    withdrawn: str = ""


def _day(at: datetime, zone: str | None) -> str:
    """A day with its year: *4 Mar 2026*."""
    return clock.day_and_time(at, zone).partition(",")[0]


def mine(exercise_id: str, public_id: str) -> tuple[Result, ...]:
    """An application's results released to applicants (ruling 41, AD-28),
    in timeline order; none until released, and none undecided, but for one
    they could read that has since been withdrawn (R5)."""
    plan = stages.plan_of(exercise_id)
    row = stages.row_of(plan, public_id)
    if row is None or not row.dossier.public_id or not row.dossier.enterable:
        return ()
    session = db.new_session()
    try:
        exercise = session.scalar(select(Exercise).where(Exercise.public_id == exercise_id))
        dossier_id = session.scalar(
            select(Dossier.id)
            .join(Exercise, Exercise.id == Dossier.exercise_id)
            .where(Exercise.public_id == exercise_id, Dossier.public_id == row.dossier.public_id)
        )
        if exercise is None or dossier_id is None:
            return ()
        zone = exercise.timezone
        now = clock.moment(
            zone or sample_data.DEFAULT_TIMEZONE, sample=sample_data.is_sample(exercise_id)
        )
        opened = {
            key: clock.aware(r.opens_at or r.released_at)
            for r, key in session.execute(
                select(OutcomeRelease, Outcome.key)
                .join(Outcome, Outcome.id == OutcomeRelease.outcome_id)
                .where(
                    Outcome.exercise_id == exercise.id,
                    Outcome.retired_at.is_(None),
                    OutcomeRelease.audience == "applicants",
                    OutcomeRelease.withdrawn_at.is_(None),
                )
            )
            if not process_store.is_waiting(r, now)
        }
        result_at = {
            key: at
            for key, at in session.execute(
                select(Outcome.key, OutcomeDecision.result_at)
                .join(Outcome, Outcome.id == OutcomeDecision.outcome_id)
                .where(OutcomeDecision.dossier_id == dossier_id)
            )
        }
        last = {
            key: change
            for change, key in session.execute(
                select(ResultChange, Outcome.key)
                .join(Outcome, Outcome.id == ResultChange.outcome_id)
                .where(ResultChange.dossier_id == dossier_id, ResultChange.to_applicant.is_(True))
                .order_by(ResultChange.id)
            )
        }
        out: list[Result] = []
        for c in plan.columns:
            if not isinstance(c, stages.Outcome):
                continue
            cell, was = row.cells.get(c.key), last.get(c.key)
            if c.key in opened and cell and cell.value in c.values:
                since = max(opened[c.key], clock.aware(result_at.get(c.key) or opened[c.key]))
                if was is not None and was.label != cell.value:
                    out.append(
                        Result(c.label, cell.value, corrected=clock.day_and_time(since, zone))
                    )
                else:
                    out.append(Result(c.label, cell.value, released=clock.short_at(since, zone)))
            elif was is not None and was.kind == "withdrawn":
                out.append(Result(c.label, withdrawn=_day(was.shown_until, zone)))
        # One since removed on Process still says so, after the rest: it has no
        # result to show in its place (Codex on #4572).
        removed = session.execute(
            select(Outcome.key, Outcome.label)
            .where(Outcome.exercise_id == exercise.id, Outcome.retired_at.is_not(None))
            .order_by(Outcome.id)
        )
        for key, label in removed:
            was = last.get(key)
            if was is not None and was.kind == "withdrawn":
                out.append(Result(label, withdrawn=_day(was.shown_until, zone)))
        return tuple(out)
    finally:
        session.close()


@dataclass(frozen=True)
class Before:
    """A result people could read, as operators see it on the dossier's
    page: what it said, from when to when, and who changed it and why."""

    outcome: str
    value: str
    shown_from: str
    shown_until: str
    kind: str
    by: str
    reason: str


def before(exercise_id: str, dossier_id: str) -> tuple[Before, ...]:
    """A dossier's results that no longer show, newest first (R4)."""
    session = db.new_session()
    try:
        return tuple(
            Before(
                outcome,
                change.label,
                clock.day_and_time(change.shown_from, zone),
                clock.day_and_time(change.shown_until, zone),
                "Corrected" if change.kind == "corrected" else "Withdrawn",
                (person.display_name or person.email or "") if person else "",
                change.reason,
            )
            for change, outcome, person, zone in session.execute(
                select(ResultChange, Outcome.label, Person, Exercise.timezone)
                .join(Outcome, Outcome.id == ResultChange.outcome_id)
                .join(Dossier, Dossier.id == ResultChange.dossier_id)
                .join(Exercise, Exercise.id == Dossier.exercise_id)
                .outerjoin(Person, Person.id == ResultChange.changed_by_id)
                .where(Exercise.public_id == exercise_id, Dossier.public_id == dossier_id)
                .order_by(ResultChange.id.desc())
            )
        )
    finally:
        session.close()
