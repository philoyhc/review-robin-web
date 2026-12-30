"""Closing an exercise (segment AD3, R8): what Home's *Close exercise*
card shows. A scaffold: the card's controls do nothing until rung 5.
"""

from __future__ import annotations

from dataclasses import dataclass

from applydesk import locks, stages, workflow
from applydesk.sample_data import Exercise

#: The longest reason an early close takes, as *Return to draft*'s.
MAX_REASON = 500


@dataclass(frozen=True)
class Card:
    """What is outstanding, in words, and the gates whose Review Robin
    session is still out; both empty once every stage is Completed."""

    outstanding: tuple[str, ...]
    gates_out: tuple[str, ...]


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


def of(e: Exercise, rows: list[locks.StageRow]) -> Card | None:
    """The card, or None for a draft, which is archived without closing."""
    if locks.is_draft(e):
        return None
    held = tuple(w for row in rows for w in _holding(e, row))
    out = tuple(
        f"Gate {c.number} · {c.label or 'untitled'}"
        for c in stages.plan_of(e.public_id).columns
        if isinstance(c, stages.Gate)
        and workflow.gate_state(e.public_id, c.key)[0] in ("Sent", "Closed")
    )
    return Card(held, out)
