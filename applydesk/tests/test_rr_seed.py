"""A gate's Review Robin life, kept (segment AD2T rung 2): the seed records
each sample gate's state and each evaluator's progress once, through the
simulated adapter, and they agree with what the pages read today; a second
seed changes nothing."""

from __future__ import annotations

import pytest
from sqlalchemy import func, select

from applydesk import db, rr_store, sample_data, workflow
from applydesk.models import AuditEvent, Exercise, Gate, GateProgress, Pair

pytestmark = pytest.mark.usefixtures("applydesk_db")

#: Today's labels (`workflow.gate_sent`) as stored states; "Sent" with a
#: line has opened (`workflow.gate_opened`).
_LABEL = {
    "results_in": "Results in",
    "closed": "Closed",
    "detached": "Detached",
    "opened": "Sent",
    "sent": "Sent",
}


def test_every_sample_gate_holds_the_state_and_progress_it_shows() -> None:
    session = db.new_session()
    try:
        compared = 0
        for e in sample_data.EXERCISES:
            ex = session.scalars(select(Exercise).where(Exercise.public_id == e.public_id)).one()
            for gate in session.scalars(select(Gate).where(Gate.exercise_id == ex.id)):
                label, line = workflow.gate_sent(ex.public_id, gate.key)
                if label == "Not sent":
                    assert gate.rr_state == "", (ex.public_id, gate.key)
                    assert gate.sent_at is None
                    continue
                assert _LABEL[gate.rr_state] == label, (ex.public_id, gate.key)
                assert (gate.rr_state != "sent") == workflow.gate_opened(label, line)
                assert gate.sent_at is not None
                held = dict(
                    session.execute(
                        select(Pair.person_id, func.count())
                        .where(Pair.gate_id == gate.id)
                        .group_by(Pair.person_id)
                    ).all()
                )
                stored = {
                    p.person_id: (p.pairs, p.done)
                    for p in session.scalars(
                        select(GateProgress).where(GateProgress.gate_id == gate.id)
                    )
                }
                expected = workflow.progress_of(
                    label, line, tuple((str(p), "", n) for p, n in held.items())
                )
                assert stored == {int(p): (n, done) for p, _, n, done in expected}
                compared += 1
        assert compared == 5  # wa9juxbc2t g1, g2; k7mfr3pq8z g1, g2, g3
        assert (
            session.scalars(
                select(AuditEvent).where(AuditEvent.event_type == "gate.seeded")
            ).first()
            is not None
        )
    finally:
        session.close()


def test_a_second_seed_changes_nothing() -> None:
    session = db.new_session()
    try:
        before = session.scalar(select(func.count()).select_from(GateProgress))
        for e in sample_data.EXERCISES:
            ex = session.scalars(select(Exercise).where(Exercise.public_id == e.public_id)).one()
            assert rr_store.seed_samples(session, ex, None) == 0, e.public_id
        session.commit()
        assert session.scalar(select(func.count()).select_from(GateProgress)) == before
    finally:
        session.close()
