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


def test_every_sample_gate_stores_the_pairs_the_fill_draws() -> None:
    compared = 0
    for public_id, key in _samples():
        gate = next(
            c
            for c in stages.plan_of(public_id).columns
            if isinstance(c, stages.Gate) and c.key == key
        )
        sources, _ = stages.sources_of(public_id, gate)
        label = {stages.source_label(s, sample_data.panel_pools(public_id)): s for s in sources}
        rows, _ = stages.assignments(public_id, gate)
        want = {
            a.dossier.public_id: [
                (e.casefold(), f"{label[src].kind}:{label[src].ref}") for _, e, src in a.evaluators
            ]
            for a in rows
            if a.evaluators
        }
        assert _stored(public_id, key) == want, (public_id, key)
        compared += sum(len(v) for v in want.values())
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
