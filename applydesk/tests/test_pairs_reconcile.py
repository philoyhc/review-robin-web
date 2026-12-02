"""A change recomputes only the pairs it touches (segment AD2P rung 4;
ruling 82): a dossier whose evaluator no longer fits is refilled and every
other keeps its pairs; an approved or hand-edited dossier is flagged, never
changed; an opened gate is never reconciled; a Lock taking a dossier off a
gate lets its pairs go, in the Lock's own transaction."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from applydesk import cells, db, locks, pairs, people, stages
from applydesk.models import Dossier, Exercise, Gate, GateDossier, Pair, Person

pytestmark = pytest.mark.usefixtures("applydesk_db")

MODEL = "wa9juxbc2t"


def _held(session: Session, key: str) -> dict[int, list[int]]:
    gate = _gate(session, key)
    out: dict[int, list[int]] = {}
    for p in session.scalars(
        select(Pair).where(Pair.gate_id == gate.id).order_by(Pair.dossier_id, Pair.position)
    ):
        out.setdefault(p.dossier_id, []).append(p.person_id)
    return out


def _gate(session: Session, key: str) -> Gate:
    ex = _model(session)
    return session.scalars(select(Gate).where(Gate.exercise_id == ex.id, Gate.key == key)).one()


def _model(session: Session) -> Exercise:
    return session.scalars(select(Exercise).where(Exercise.public_id == MODEL)).one()


def _stranger(session: Session) -> int:
    """Someone on no panel: an evaluator no source offers."""
    return people.pending(session, "stranger@example.edu", None).id


def test_only_the_touched_dossier_is_refilled() -> None:
    session = db.new_session()
    try:
        before = _held(session, "g3")
        touched, first = next(iter(before.items()))
        row = session.scalars(
            select(Pair).where(Pair.gate_id == _gate(session, "g3").id, Pair.dossier_id == touched)
        ).first()
        assert row is not None
        row.person_id = _stranger(session)  # its evaluator left the panel
        session.flush()
        got = pairs.reconcile(session, _model(session), None)
        assert got.changed and got.removed and got.added
        after = _held(session, "g3")
        assert {d: p for d, p in after.items() if d != touched} == {
            d: p for d, p in before.items() if d != touched
        }
        assert after[touched] and _stranger(session) not in after[touched]
        assert first  # it had pairs to begin with
    finally:
        session.rollback()
        session.close()


def test_an_approved_or_edited_dossier_is_flagged_never_changed() -> None:
    session = db.new_session()
    try:
        gate = _gate(session, "g3")
        before = _held(session, "g3")
        approved, edited = list(before)[:2]
        stranger = _stranger(session)
        for dossier_id in (approved, edited):
            row = session.scalars(
                select(Pair).where(Pair.gate_id == gate.id, Pair.dossier_id == dossier_id)
            ).first()
            assert row is not None
            row.person_id = stranger
        now = datetime.now(UTC)
        session.add(GateDossier(gate_id=gate.id, dossier_id=approved, approved_at=now))
        session.add(GateDossier(gate_id=gate.id, dossier_id=edited, edited_at=now))
        session.flush()
        held = _held(session, "g3")
        got = pairs.reconcile(session, _model(session), None)
        assert got.flagged == 2 and not got.added and not got.removed
        assert _held(session, "g3") == held
        flags = {
            g.dossier_id: g.flagged
            for g in session.scalars(select(GateDossier).where(GateDossier.gate_id == gate.id))
        }
        assert all("no longer offered" in flags[d] for d in (approved, edited))
        assert not pairs.reconcile(session, _model(session), None).changed  # flagged once
    finally:
        session.rollback()
        session.close()


def test_an_opened_gate_is_never_reconciled() -> None:
    session = db.new_session()
    try:
        before = _held(session, "g1")  # its results are in
        row = session.scalars(select(Pair).where(Pair.gate_id == _gate(session, "g1").id)).first()
        assert row is not None
        row.person_id = _stranger(session)
        session.flush()
        held = _held(session, "g1")
        pairs.reconcile(session, _model(session), None)
        assert _held(session, "g1") == held != before
    finally:
        session.rollback()
        session.close()


def test_a_lock_taking_a_dossier_off_a_gate_lets_its_pairs_go(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """In the Lock's own transaction: nothing is committed between them."""
    monkeypatch.setattr(locks, "cells_lock", lambda e, g: locks.OPEN)
    row = next(
        r
        for r in stages.plan_of(MODEL).rows
        if r.cells.get("g3", stages.Cell("")).value == "Entered"
    )
    session = db.new_session()
    try:
        dossier_id = session.scalars(
            select(Dossier.id).where(Dossier.public_id == row.dossier.public_id)
        ).one()
        before = _held(session, "g3")
        assert dossier_id in before
        cells.save(
            session,
            MODEL,
            cells.revision(MODEL),
            (cells.Change(row.dossier.key, "g3", "Not entered", "hand"),),
            None,
            lambda g: False,
            stages.day(2026, 11, 17, 12),
        )
        after = _held(session, "g3")
        assert dossier_id not in after
        assert {d: p for d, p in after.items()} == {
            d: p for d, p in before.items() if d != dossier_id
        }
        session.commit()
    finally:
        session.close()


def test_a_returned_dossier_submitted_again_takes_its_pairs_back(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Codex on #4355: returned to draft its pairs go; submitted again,
    in the submit's own transaction, they come back."""
    from applydesk import submissions
    from applydesk.models import Application, Person

    row = next(
        r
        for r in stages.plan_of(MODEL).rows
        if r.cells.get("g3", stages.Cell("")).value == "Entered"
    )
    session = db.new_session()
    try:
        dossier = session.scalars(
            select(Dossier).where(Dossier.public_id == row.dossier.public_id)
        ).one()
        app = session.get(Application, dossier.application_id)
        assert app is not None
        person = session.get(Person, app.person_id)
        assert person is not None
        before = _held(session, "g3")[dossier.id]
        # Its earlier gates' results are in; this one's are not.
        monkeypatch.setattr(submissions.workflow, "closed_by", lambda _e: {})
        returned, why = submissions.return_many(session, MODEL, [app.public_id], None, "")
        assert returned == (app.public_id,), why
        assert dossier.id not in _held(session, "g3")
        # Its answers stand as they were: the save and checks are not what
        # this tests.
        monkeypatch.setattr(submissions, "save", lambda _s, _e, a, *_r: a)
        monkeypatch.setattr(submissions, "problems", lambda *_a: {})
        monkeypatch.setattr(submissions, "_at_most", lambda *_a: None)
        assert submissions.submit(session, _model(session), app, person, {}, 0, _known) == {}
        assert sorted(_held(session, "g3")[dossier.id]) == sorted(before)
    finally:
        session.rollback()
        session.close()


def _known(_pool: str, _address: str) -> bool:
    return True


# --- Each writer and touch rung 4 names (the cumulative read) ------------


def test_a_dossier_newly_entered_by_lock_is_filled_and_no_other_moves(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(locks, "cells_lock", lambda e, g: locks.OPEN)
    row = next(
        r
        for r in stages.plan_of(MODEL).rows
        if r.dossier.enterable and r.cells.get("g3", stages.Cell("")).value == "Not entered"
    )
    session = db.new_session()
    try:
        dossier_id = session.scalars(
            select(Dossier.id).where(Dossier.public_id == row.dossier.public_id)
        ).one()
        before = _held(session, "g3")
        assert dossier_id not in before
        cells.save(
            session,
            MODEL,
            cells.revision(MODEL),
            (cells.Change(row.dossier.key, "g3", "Entered", "hand"),),
            None,
            lambda g: False,
            stages.day(2026, 11, 17, 12),
        )
        after = _held(session, "g3")
        assert after[dossier_id]
        assert {d: p for d, p in after.items() if d != dossier_id} == before
    finally:
        session.rollback()
        session.close()


def test_a_withdrawn_dossier_lets_its_pairs_go(monkeypatch: pytest.MonkeyPatch) -> None:
    from applydesk import submissions
    from applydesk.models import Application

    monkeypatch.setattr(submissions.workflow, "withdrawal_closed_by", lambda _e, _a: "")
    session = db.new_session()
    try:
        before = _held(session, "g3")
        dossier_id = next(iter(before))
        dossier = session.get(Dossier, dossier_id)
        assert dossier is not None and dossier.application_id is not None
        app = session.get(Application, dossier.application_id)
        assert app is not None
        person = session.get(Person, app.person_id)
        assert person is not None
        submissions.withdraw(session, _model(session), app, person, "")
        after = _held(session, "g3")
        assert dossier_id not in after
        assert after == {d: p for d, p in before.items() if d != dossier_id}
    finally:
        session.rollback()
        session.close()


def test_an_evaluator_now_the_dossier_s_own_candidate_is_replaced() -> None:
    from applydesk.models import Application

    session = db.new_session()
    try:
        gate = _gate(session, "g3")
        touched = next(iter(_held(session, "g3")))
        dossier = session.get(Dossier, touched)
        assert dossier is not None and dossier.application_id is not None
        app = session.get(Application, dossier.application_id)
        assert app is not None
        row = session.scalars(
            select(Pair).where(Pair.gate_id == gate.id, Pair.dossier_id == touched)
        ).first()
        assert row is not None
        row.person_id = app.person_id  # paired with themself
        session.flush()
        assert pairs.reconcile(session, _model(session), None).changed
        held = _held(session, "g3")[touched]
        assert held and app.person_id not in held
    finally:
        session.rollback()
        session.close()


def test_process_switching_a_gate_to_assigned_keeps_only_hand_decided_pairs() -> None:
    """Semantics, Mode: *Assigned by the operator* fills nothing, so its
    save drops the fill's pairs and keeps a hand-edited dossier's."""
    from dataclasses import replace

    from applydesk import process_store

    session = db.new_session()
    try:
        gate = _gate(session, "g3")
        before = _held(session, "g3")
        edited = next(iter(before))
        session.add(GateDossier(gate_id=gate.id, dossier_id=edited, edited_at=datetime.now(UTC)))
        session.flush()
        built = tuple(
            replace(
                st,
                columns=tuple(
                    replace(c, mode="assigned") if c.key == "g3" else c for c in st.columns
                ),
            )
            for st in stages.plan_of(MODEL).stages
        )
        process_store.save(session, MODEL, built, process_store.revision(MODEL), None)
        assert _held(session, "g3") == {edited: before[edited]}
    finally:
        session.rollback()
        session.close()
