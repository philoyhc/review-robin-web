"""Closing an exercise (segment AD3, R8): what Home's *Close exercise*
card shows. `exercises.close` and `exercises.reopen` make the moves.
"""

from __future__ import annotations

from dataclasses import dataclass

from applydesk import clock, exercises, locks, rr_store, sample_data, stages, workflow
from applydesk.sample_data import Exercise


@dataclass(frozen=True)
class Card:
    """What is outstanding, in words, and the gates whose Review Robin
    session is still out; both empty once every stage is Completed. For a
    closed exercise, when it was closed and by whom."""

    outstanding: tuple[str, ...] = ()
    gates_out: tuple[str, ...] = ()
    closed: str = ""
    by: str = ""


def _holding(e: Exercise, row: locks.StageRow) -> tuple[str, ...]:
    """What keeps one stage from complete: each open item, else its dates."""
    label = row.stage.label
    if row.status == "Draft":
        return (f"{label} is not published",)
    if row.status == "Completed":
        return ()
    why = locks.outstanding(e, row.stage)
    if row.stage.form and workflow.form_state(e) == "Open":
        why = ("Applications are open", *why)
    return why or (f"{label} has not ended",)


def _awaiting(e: Exercise) -> tuple[str, ...]:
    """The gates whose last press Review Robin has yet to answer: closing
    now would refuse its answer."""
    waiting = rr_store.awaiting(e.public_id)
    return tuple(
        f"Gate {c.number} · {c.label or 'untitled'} is waiting for Review Robin's answer"
        for c in stages.plan_of(e.public_id).columns
        if isinstance(c, stages.Gate) and c.key in waiting
    )


def of(e: Exercise, rows: list[locks.StageRow]) -> Card | None:
    """The card, or None for a draft, which is archived without closing."""
    if locks.is_draft(e):
        return None
    if e.closed_at is not None:
        when = clock.day_and_time(e.closed_at, sample_data.timezone(e))
        return Card(closed=when, by=exercises.closed_by(e.public_id))
    held = (*(w for row in rows for w in _holding(e, row)), *_awaiting(e))
    out = tuple(
        f"Gate {c.number} · {c.label or 'untitled'}"
        for c in stages.plan_of(e.public_id).columns
        if isinstance(c, stages.Gate)
        and workflow.gate_state(e.public_id, c.key)[0] in ("Sent", "Closed")
    )
    return Card(held, out)


def is_draft(public_id: str) -> bool:
    """Whether the exercise is still a draft, read afresh for
    `exercises.archive`, which asks under the exercise's lock."""
    found = sample_data.exercise(public_id)
    return found is not None and locks.is_draft(exercises.stored(found))


def now(public_id: str) -> tuple[str, tuple[str, ...], bool]:
    """The exercise's state by its stages, what is outstanding, and whether
    an outcome is still to release (or none is set up yet), read
    afresh for `exercises.close`, which asks under the exercise's lock."""
    found = sample_data.exercise(public_id)
    if found is None:
        return "Draft", (), False
    e = exercises.stored(found)
    state = "Draft" if locks.is_draft(e) else locks.exercise_status(e)
    card = of(e, locks.stage_rows(e))
    outcomes = [c for c in stages.plan_of(public_id).columns if isinstance(c, stages.Outcome)]
    unreleased = not outcomes or any(not c.released for c in outcomes)
    return state, card.outstanding if card is not None else (), unreleased
