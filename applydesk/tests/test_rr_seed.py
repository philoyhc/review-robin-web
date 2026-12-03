"""A gate's Review Robin life, kept (segment AD2T rung 2): the seed records
each sample gate's state and each evaluator's progress once, through the
simulated adapter, and they agree with what the pages read today; a second
seed changes nothing."""

from __future__ import annotations

import pytest
from sqlalchemy import func, select

from applydesk import db, review_robin, rr_store, sample_data, workflow
from applydesk.models import AuditEvent, Exercise, Gate, GateProgress

pytestmark = pytest.mark.usefixtures("applydesk_db")


def test_every_sample_gate_holds_what_review_robin_reports() -> None:
    session = db.new_session()
    try:
        compared = 0
        for e in sample_data.EXERCISES:
            ex = session.scalars(select(Exercise).where(Exercise.public_id == e.public_id)).one()
            for gate in session.scalars(select(Gate).where(Gate.exercise_id == ex.id)):
                held = rr_store.held_pairs(session, gate.id)
                report = review_robin.pull(ex.public_id, gate.key, held)
                if report is None:
                    assert gate.rr_state == "" and gate.sent_at is None, (e.public_id, gate.key)
                    continue
                assert gate.rr_state == report.state and gate.sent_at is not None
                stored = {
                    p.person_id: (p.pairs, p.done)
                    for p in session.scalars(
                        select(GateProgress).where(GateProgress.gate_id == gate.id)
                    )
                }
                assert stored == {p: (n, report.done[p]) for p, n in held.items()}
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


def test_the_sample_states_read_as_before() -> None:
    """Rung 3's promise: each sample gate reads the state it did when the
    states were canned; its line now counts the stored pairs (AD-32)."""
    assert workflow.gate_sent("wa9juxbc2t", "g1")[0] == "Results in"
    assert workflow.gate_sent("wa9juxbc2t", "g3") == ("Not sent", "")
    state, line = workflow.gate_sent("k7mfr3pq8z", "g1")
    assert state == "Sent" and workflow.gate_opened(state, line)
    assert workflow.gate_sent("k7mfr3pq8z", "g2")[0] == "Closed"
    state, line = workflow.gate_sent("k7mfr3pq8z", "g3")
    assert state == "Detached" and line.endswith(" reviewed when unlinked")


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


def test_dossiers_reads_each_gate_s_state_a_few_times_not_per_cell(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Codex on #4361: a gate's stored state is read per gate, not per
    dossier cell, on the page that draws one cell per dossier and gate."""
    from fastapi.testclient import TestClient

    from applydesk.tests._host import host_with

    reads: list[tuple[str, str]] = []
    kept = rr_store.kept

    def counted(public_id: str, key: str) -> rr_store.Kept:
        reads.append((public_id, key))
        return kept(public_id, key)

    monkeypatch.setattr(rr_store, "kept", counted)
    client = TestClient(host_with(("applydesk",))[0])
    assert client.get("/applydesk/operator/exercises/wa9juxbc2t/dossiers").status_code == 200
    per_gate = {k: reads.count(k) for k in set(reads)}
    assert per_gate and max(per_gate.values()) <= 10, per_gate
