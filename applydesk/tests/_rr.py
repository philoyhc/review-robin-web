"""A gate's stored Review Robin state, set for one test (segment AD2T):
the sample's states are seeded rows, so a test moves a gate by writing
them. Each test's database is its own, so nothing needs undoing."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import delete, select

from applydesk import db, review_robin, rr_store
from applydesk.models import Exercise, Gate, GateProgress


def put(public_id: str, key: str, state: str, share: float = 1.0) -> None:
    """Move a gate to ``state`` (one of `models.RR_STATES`, or "" for not
    sent), each evaluator ``share`` of their pairs done."""
    session = db.new_session()
    try:
        gate = session.scalars(
            select(Gate)
            .join(Exercise, Exercise.id == Gate.exercise_id)
            .where(Exercise.public_id == public_id, Gate.key == key)
        ).one()
        if state:
            held = rr_store.held_pairs(session, gate.id)
            done = {p: round(n * share) for p, n in held.items()}
            report = review_robin.Report(state=state, done=done)
            rr_store.record(session, gate, report, datetime.now(UTC))
        else:
            gate.rr_state = ""
            for step in ("set_up_at", "sent_at", "opened_at", "closed_at"):
                setattr(gate, step, None)
            gate.detached_at = gate.concluded_at = None
            session.execute(delete(GateProgress).where(GateProgress.gate_id == gate.id))
        session.commit()
    finally:
        session.close()
