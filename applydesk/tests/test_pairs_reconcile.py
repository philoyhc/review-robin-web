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

from applydesk import applications, cells, db, locks, pairs, people, sample_data, stages
from applydesk.models import Application, Dossier, Exercise, Gate, GateDossier, Pair, Person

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


def test_a_returned_dossier_takes_its_pairs_back_once_entered_again(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Returned to draft its pairs go. Submitted again it is undecided at a
    gate not yet sent (the author, 2026-12-31), so they come back when the
    operator enters it."""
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
        # Undecided, so it holds no pairs until it is entered again.
        assert dossier.id not in _held(session, "g3")
        session.commit()
        monkeypatch.setattr(locks, "cells_lock", lambda e, g: locks.OPEN)
        cells.save(
            session,
            MODEL,
            cells.revision(MODEL),
            (cells.Change(row.dossier.key, "g3", "Entered", "hand"),),
            None,
            lambda g: False,
            stages.day(2026, 11, 17, 12),
        )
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
                status="Draft" if n > 2 else st.status,  # a published gate's mode is fixed
                columns=tuple(
                    replace(c, mode="assigned") if c.key == "g3" else c for c in st.columns
                ),
            )
            for n, st in enumerate(stages.plan_of(MODEL).stages)
        )
        process_store.save(session, MODEL, built, process_store.revision(MODEL), None)
        assert _held(session, "g3") == {edited: before[edited]}
    finally:
        session.rollback()
        session.close()


GRANT = "r6tm4kq9wz"  # its form asks for a preferred evaluator


def _offered(session: Session, source: stages.Source) -> tuple[str, ...]:
    """Whom the source gives the grant's first application, as the fill is
    offered it, read in ``session``."""
    exercise = session.scalars(select(Exercise).where(Exercise.public_id == GRANT)).one()
    app = applications.in_session(session, exercise.id)[0]
    entered = pairs._Entered(1, app.dossier_id, app.email, app)
    return pairs._offers(GRANT, (source,), {}, entered)[0]


def test_a_nominated_source_offers_whom_the_applicant_named() -> None:
    """Ruling 27: the saved answer, in its order and as not yet committed,
    never a pick from the question's pool."""
    key = next(k for k, _ in stages.nominee_questions(GRANT))
    by_key = stages.Source("nominated", key, 0, 2)
    by_label = stages.Source("nominated", "Preferred evaluator", 0, 2)  # stored before keys
    session = db.new_session()
    try:
        app = session.scalars(
            select(Application)
            .join(Exercise, Exercise.id == Application.exercise_id)
            .where(Exercise.public_id == GRANT)
            .order_by(Application.id)
        ).first()
        assert app is not None
        named = ["zed@example.edu", "amy@example.edu"]  # on none of its panels
        app.answers = {key: named}
        session.flush()
        assert _offered(session, by_key) == _offered(session, by_label) == tuple(named)
        app.answers = {}  # saved, naming no one
        session.flush()
        assert _offered(session, by_key) == ()
    finally:
        session.rollback()
        session.close()


def test_only_a_sample_s_nominees_are_made_up(monkeypatch: pytest.MonkeyPatch) -> None:
    key = next(k for k, _ in stages.nominee_questions(GRANT))
    apps = sample_data.applications_of(GRANT)
    assert all(a.answers is None for a in apps)
    assert any(sample_data.nominees(GRANT, a, key) for a in apps)
    # The same exercise, were it an ordinary one.
    monkeypatch.setattr(sample_data, "is_sample", lambda _id: False)
    assert not any(sample_data.nominees(GRANT, a, key) for a in apps)
