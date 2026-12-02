"""A gate's pairs, kept (segment AD2P rung 2): the seed records each sample
gate's pairs once through `pairs.reconcile`, the fill proposing them as it
does on every request today; a second reconcile changes nothing."""

from __future__ import annotations

import pytest
from sqlalchemy import func, select

from applydesk import db, pairs, sample_data, stages
from applydesk.models import AuditEvent, Dossier, Exercise, Gate, Pair, Person

pytestmark = pytest.mark.usefixtures("applydesk_db")


def _stored(public_id: str, gate_key: str) -> dict[str, list[tuple[str, str]]]:
    """Each dossier's stored evaluators, by its key on the pages: (email,
    the source's kind and ref), in their order."""
    session = db.new_session()
    try:
        ex = session.scalars(select(Exercise).where(Exercise.public_id == public_id)).one()
        gate = session.scalars(
            select(Gate).where(Gate.exercise_id == ex.id, Gate.key == gate_key)
        ).one()
        keys = {
            d.id: d.public_id
            for d in session.scalars(select(Dossier).where(Dossier.exercise_id == ex.id))
        }
        out: dict[str, list[tuple[str, str]]] = {}
        for p, email in session.execute(
            select(Pair, Person.email)
            .join(Person, Person.id == Pair.person_id)
            .where(Pair.gate_id == gate.id)
            .order_by(Pair.dossier_id, Pair.position)
        ):
            out.setdefault(keys[p.dossier_id], []).append(
                ((email or "").casefold(), f"{p.source_kind}:{p.source_ref}")
            )
        return out
    finally:
        session.close()


def _samples() -> list[tuple[str, str]]:
    return [
        (e.public_id, c.key)
        for e in sample_data.EXERCISES
        for c in stages.plan_of(e.public_id).columns
        if isinstance(c, stages.Gate)
    ]


def test_every_sample_gate_reads_the_pairs_the_fill_draws(monkeypatch: pytest.MonkeyPatch) -> None:
    """Rung 3's promise: a gate's page, Home, Extract and the hand-off read
    stored pairs, and they are the fill's, short and unmet alike."""
    compared = 0
    for public_id, key in _samples():
        gate = next(
            c
            for c in stages.plan_of(public_id).columns
            if isinstance(c, stages.Gate) and c.key == key
        )
        kept = stages.assignments(public_id, gate)
        with monkeypatch.context() as m:
            m.setattr(pairs, "stored", lambda *_: None)  # never reconciled: the fill
            drawn = stages.assignments(public_id, gate)
        assert kept == drawn, (public_id, key)
        assert {d: [e for e, _ in v] for d, v in _stored(public_id, key).items()} == {
            a.dossier.public_id: [e.casefold() for _, e, _ in a.evaluators]
            for a in drawn[0]
            if a.evaluators
        }
        compared += sum(len(a.evaluators) for a in drawn[0])
    assert compared  # the model's gates are filled


def test_a_second_reconcile_changes_nothing() -> None:
    session = db.new_session()
    try:
        before = session.scalar(select(func.count()).select_from(Pair))
        for e in sample_data.EXERCISES:
            ex = session.scalars(select(Exercise).where(Exercise.public_id == e.public_id)).one()
            assert not pairs.reconcile(session, ex, None, seeding=True).changed, e.public_id
            assert not pairs.reconcile(session, ex, None).changed, e.public_id
        session.commit()
        assert session.scalar(select(func.count()).select_from(Pair)) == before
        assert (
            session.scalars(
                select(AuditEvent).where(AuditEvent.event_type == "pair.seeded")
            ).first()
            is not None
        )
    finally:
        session.close()
