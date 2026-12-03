"""A gate's Review Robin life, kept (segment AD2T): its state with when
each step happened (`Gate.rr_state`), each transfer and what it sent
(`GateTransfer`), and each evaluator's progress as the last pull reported
it (`GateProgress`). Review Robin itself is reached only through
`review_robin`."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from applydesk import audit, review_robin
from applydesk.models import RR_STATES, Exercise, Gate, GateProgress, Pair, Person

#: Each state's own timestamp, and the steps a gate passed to reach it.
_STEPS: dict[str, tuple[str, ...]] = {
    "set_up": ("set_up_at",),
    "sent": ("sent_at",),
    "opened": ("sent_at", "opened_at"),
    "closed": ("sent_at", "opened_at", "closed_at"),
    "detached": ("sent_at", "opened_at", "detached_at"),
    "results_in": ("sent_at", "opened_at", "closed_at", "concluded_at"),
}
assert tuple(_STEPS) == RR_STATES


@dataclass(frozen=True)
class Kept:
    """A gate's stored Review Robin state (one of `RR_STATES`, or "" for a
    gate never set up or sent) and its progress as last pulled: each
    evaluator's reviews done by casefolded email, and the totals."""

    state: str = ""
    done: dict[str, int] | None = None
    reviewed: int = 0
    pairs: int = 0


def kept(public_id: str, gate_key: str) -> Kept:
    """A gate's stored state and progress, read in a session of its own
    (`workflow`'s readers, which no route hands a session)."""
    from applydesk import db  # a reader's own session

    session = db.new_session()
    try:
        gate = session.scalars(
            select(Gate)
            .join(Exercise, Exercise.id == Gate.exercise_id)
            .where(Exercise.public_id == public_id, Gate.key == gate_key)
        ).first()
        if gate is None or not gate.rr_state:
            return Kept()
        done: dict[str, int] = {}
        reviewed = held = 0
        for email, n, d in session.execute(
            select(Person.email, GateProgress.pairs, GateProgress.done)
            .join(Person, Person.id == GateProgress.person_id)
            .where(GateProgress.gate_id == gate.id)
        ):
            done[(email or "").casefold()] = d
            reviewed += d
            held += n
        return Kept(gate.rr_state, done, reviewed, held)
    finally:
        session.close()


def held_pairs(session: Session, gate_id: int) -> dict[int, int]:
    """Each paired evaluator's pairs at the gate, by person ID."""
    return {
        person_id: n
        for person_id, n in session.execute(
            select(Pair.person_id, func.count())
            .where(Pair.gate_id == gate_id)
            .group_by(Pair.person_id)
        )
    }


def record(session: Session, gate: Gate, report: review_robin.Report, now: datetime) -> None:
    """Record what Review Robin reported: the gate moved to its state,
    each step it passed stamped once, and its progress rows replaced by
    the report's, one per paired evaluator. Flushed, not committed."""
    gate.rr_state = report.state
    for step in _STEPS[report.state]:
        if getattr(gate, step) is None:
            setattr(gate, step, now)
    for row in session.scalars(select(GateProgress).where(GateProgress.gate_id == gate.id)):
        session.delete(row)
    session.flush()
    for person_id, n in held_pairs(session, gate.id).items():
        session.add(
            GateProgress(
                gate_id=gate.id,
                person_id=person_id,
                pairs=n,
                done=min(n, report.done.get(person_id, 0)),
                pulled_at=now,
            )
        )


def seed_samples(session: Session, exercise: Exercise, actor: Person | None) -> int:
    """The sample gates' sessions as Review Robin reports them, recorded
    once: their state and each evaluator's progress, from the pairs the
    seed stored first (segment AD2P). Audited as ``gate.seeded``; the
    number of gates recorded. A gate already holding a state is left."""
    now = datetime.now(UTC)
    seeded = 0
    for gate in session.scalars(
        select(Gate).where(
            Gate.exercise_id == exercise.id, Gate.retired_at.is_(None), Gate.rr_state == ""
        )
    ):
        report = review_robin.pull(exercise.public_id, gate.key, held_pairs(session, gate.id))
        if report is None:
            continue
        record(session, gate, report, now)
        seeded += 1
    if seeded:
        session.flush()
        audit.write_event(
            session,
            event_type="gate.seeded",
            actor=actor,
            exercise=exercise,
            payload=audit.counts(gates=seeded),
        )
    return seeded
