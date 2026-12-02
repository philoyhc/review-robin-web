"""The gate page saves (segment AD2P rung 5; rulings 34 and 82): +Pair,
Remove and Approve on or off, each saved at once under the gate's pairs
revision; a dossier acted on is hand decided, its flag cleared; refused
once its session has opened, on a stale revision, and for a pair the
gate's rules forbid."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from applydesk import db, pairs, people, stages, workflow
from applydesk.models import AuditEvent, Dossier, Exercise, Gate, GateDossier, Pair, Person
from applydesk.tests._host import host_with

pytestmark = pytest.mark.usefixtures("applydesk_db")

MODEL = "wa9juxbc2t"
G3 = "g3"  # Suggested, then approved; entered, not yet sent


def _gate(session: Session, key: str = G3) -> Gate:
    ex = session.scalars(select(Exercise).where(Exercise.public_id == MODEL)).one()
    return session.scalars(select(Gate).where(Gate.exercise_id == ex.id, Gate.key == key)).one()


def _held(session: Session, dossier_id: int) -> list[tuple[str, int, str]]:
    """A dossier's pairs at g3: (email, source rank, made by)."""
    return [
        (email or "", rank, by)
        for email, rank, by in session.execute(
            select(Person.email, Pair.source_rank, Pair.made_by)
            .join(Person, Person.id == Pair.person_id)
            .where(Pair.gate_id == _gate(session).id, Pair.dossier_id == dossier_id)
            .order_by(Pair.position)
        )
    ]


def _entered() -> list[stages.Dossier]:
    return [
        r.dossier
        for r in stages.plan_of(MODEL).rows
        if r.cells.get(G3, stages.Cell("")).value == "Entered"
    ]


def _dossier_id(session: Session, d: stages.Dossier) -> int:
    return session.scalars(select(Dossier.id).where(Dossier.public_id == d.public_id)).one()


def test_the_gate_is_suggested_and_its_dossiers_paired() -> None:
    gate = stages.gate_keyed(stages.plan_of(MODEL), G3)
    assert gate is not None and gate.mode == "suggested"
    assert not workflow.gate_opened(*workflow.gate_sent(MODEL, G3))
    assert len(_entered()) >= 3


def test_remove_then_add_each_saved_at_once() -> None:
    first, other = _entered()[:2]
    session = db.new_session()
    try:
        did, oid = _dossier_id(session, first), _dossier_id(session, other)
        before = _held(session, did)
        email, rank, _ = before[0]
        revision = _gate(session).pairs_revision
        got = pairs.edit(
            session, MODEL, G3, revision, "remove", None, dossiers=(first.key,), evaluator=email
        )
        assert got == revision + 1
        assert email not in [e for e, _, _ in _held(session, did)]
        standing = session.scalars(
            select(GateDossier).where(
                GateDossier.gate_id == _gate(session).id, GateDossier.dossier_id == did
            )
        ).one()
        assert standing.edited_at is not None
        # Someone from the same source, on another dossier and not this one.
        on = {e.casefold() for e, _, _ in _held(session, did)}
        new = next(
            e
            for e, r, _ in _held(session, oid)
            if r == rank and e.casefold() not in on and e.casefold() != first.email.casefold()
        )
        got = pairs.edit(session, MODEL, G3, got, "add", None, dossiers=(first.key,), evaluator=new)
        assert (new, rank, "hand") in _held(session, did)
        events = [
            (e.detail or {})
            for e in session.scalars(
                select(AuditEvent)
                .where(AuditEvent.event_type == "pair.edited")
                .order_by(AuditEvent.id)
            )
        ]
        assert [d["context"]["op"] for d in events] == ["remove", "add"]
        # A reconcile now leaves the hand-edited dossier as it is.
        held = _held(session, did)
        pairs.reconcile(
            session,
            session.scalars(select(Exercise).where(Exercise.public_id == MODEL)).one(),
            None,
        )
        assert _held(session, did) == held
    finally:
        session.rollback()
        session.close()


def test_what_is_refused() -> None:
    first = _entered()[0]
    session = db.new_session()
    try:
        did = _dossier_id(session, first)
        email = _held(session, did)[0][0]
        revision = _gate(session).pairs_revision

        def refused(op: str, rev: int = revision, **kw: object) -> str:
            with pytest.raises(pairs.Refused) as why:
                pairs.edit(session, MODEL, G3, rev, op, None, **kw)  # pyright: ignore[reportArgumentType]  -- the test's keywords
            return why.value.key

        assert refused("remove", revision - 1, dossiers=(first.key,), evaluator=email) == "stale"
        assert refused("add", dossiers=(first.key,), evaluator=email) == "already_on"
        people.pending(session, "stranger@example.edu", None)
        assert (
            refused("add", dossiers=(first.key,), evaluator="stranger@example.edu") == "not_offered"
        )
        assert (
            refused("remove", dossiers=(first.key,), evaluator="stranger@example.edu") == "no_pair"
        )
        assert refused("add", dossiers=(first.key, first.key), evaluator=email) == "one_dossier"
        assert refused("remove", dossiers=("zzzzzzzzzz",), evaluator=email) == "not_entered"
        assert refused("swap", dossiers=(first.key,)) == "bad_op"
        # Its results are in: g1's pairs are Review Robin's.
        g1 = _gate(session, "g1").pairs_revision
        with pytest.raises(pairs.Refused) as why:
            pairs.edit(session, MODEL, "g1", g1, "approve", None)
        assert why.value.key == "opened"
        assert _gate(session).pairs_revision == revision  # nothing moved
    finally:
        session.rollback()
        session.close()


def test_approve_one_all_and_back_clears_the_flag() -> None:
    first = _entered()[0]
    session = db.new_session()
    try:
        gate = _gate(session)
        did = _dossier_id(session, first)
        session.add(GateDossier(gate_id=gate.id, dossier_id=did, flagged="Its evaluator left"))
        session.flush()
        rev = pairs.edit(
            session, MODEL, G3, gate.pairs_revision, "approve", None, dossiers=(first.key,)
        )
        standing = {
            g.dossier_id: g
            for g in session.scalars(select(GateDossier).where(GateDossier.gate_id == gate.id))
        }
        assert standing[did].approved_at is not None and standing[did].flagged == ""
        rev = pairs.edit(session, MODEL, G3, rev, "unapprove", None, dossiers=(first.key,))
        assert standing[did].approved_at is None
        # Approve all: no dossiers named is every one entered.
        pairs.edit(session, MODEL, G3, rev, "approve", None)
        approved = session.scalars(
            select(GateDossier.dossier_id).where(
                GateDossier.gate_id == gate.id, GateDossier.approved_at.is_not(None)
            )
        ).all()
        assert len(approved) == len(_entered())
    finally:
        session.rollback()
        session.close()


def test_the_page_posts_and_reads_its_saves() -> None:
    """Saved and committed: the page reads the approvals back, and the
    gate's readiness no longer waits on them."""
    client = TestClient(host_with(("applydesk",))[0], follow_redirects=False)
    page = f"/applydesk/operator/exercises/{MODEL}/evaluations/{G3}"
    url = page + "/pairs"
    assert client.post(url, json={"op": "approve"}).status_code == 400
    revision = pairs.revision(MODEL, G3)
    stale = client.post(url, json={"op": "approve", "revision": revision + 9})
    assert stale.status_code == 409 and "Reload" in stale.json()["error"]
    gate = stages.gate_keyed(stages.plan_of(MODEL), G3)
    assert gate is not None
    assert workflow.gate_readiness(MODEL, gate).endswith(" to approve")
    got = client.post(url, json={"op": "approve", "revision": revision})
    assert got.status_code == 200 and got.json() == {"revision": revision + 1}
    rows, _ = stages.assignments(MODEL, gate)
    assert all(a.approved for a in rows)
    assert not workflow.gate_readiness(MODEL, gate).endswith(" to approve")
    text = client.get(page).text
    assert 'aria-pressed="true"' in text and "Discard" not in text
    assert f'"revision": {revision + 1}' in text


def _model(session: Session) -> Exercise:
    return session.scalars(select(Exercise).where(Exercise.public_id == MODEL)).one()


def _edits(session: Session) -> int:
    return len(
        session.scalars(select(AuditEvent).where(AuditEvent.event_type == "pair.edited")).all()
    )


def test_a_pair_added_takes_the_dossier_s_approval_back() -> None:
    """A pair added later waits for its own approval (ruling 34): approval
    is the dossier's, so adding takes it back."""
    first = _entered()[0]
    session = db.new_session()
    try:
        did = _dossier_id(session, first)
        email = _held(session, did)[0][0]
        rev = pairs.edit(
            session,
            MODEL,
            G3,
            _gate(session).pairs_revision,
            "approve",
            None,
            dossiers=(first.key,),
        )
        rev = pairs.edit(
            session, MODEL, G3, rev, "remove", None, dossiers=(first.key,), evaluator=email
        )
        standing = session.scalars(
            select(GateDossier).where(
                GateDossier.gate_id == _gate(session).id, GateDossier.dossier_id == did
            )
        ).one()
        assert standing.approved_at is not None  # a removal leaves it approved
        pairs.edit(session, MODEL, G3, rev, "add", None, dossiers=(first.key,), evaluator=email)
        assert standing.approved_at is None
    finally:
        session.rollback()
        session.close()


def test_approving_what_is_approved_changes_nothing() -> None:
    """The cold read: no revision moved and no event for a no-op, and a
    flag raised since stays, so Approve all does not hide it."""
    first = _entered()[0]
    session = db.new_session()
    try:
        did = _dossier_id(session, first)
        rev = pairs.edit(
            session,
            MODEL,
            G3,
            _gate(session).pairs_revision,
            "approve",
            None,
            dossiers=(first.key,),
        )
        standing = session.scalars(
            select(GateDossier).where(
                GateDossier.gate_id == _gate(session).id, GateDossier.dossier_id == did
            )
        ).one()
        standing.flagged = "Its evaluator left Current RAs"
        session.flush()
        events = _edits(session)
        assert pairs.edit(session, MODEL, G3, rev, "approve", None, dossiers=(first.key,)) == rev
        assert _edits(session) == events and standing.flagged
        pairs.edit(session, MODEL, G3, rev, "approve", None)  # all: the others change
        assert standing.flagged == "Its evaluator left Current RAs"
    finally:
        session.rollback()
        session.close()


def test_only_a_suggested_gate_approves_and_an_archived_exercise_changes_nothing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from datetime import UTC, datetime

    session = db.new_session()
    try:
        ex = _model(session)
        monkeypatch.delitem(workflow._GATES[MODEL], "g2")  # pyright: ignore[reportPrivateUsage]  -- not sent
        g2 = _gate(session, "g2")
        gate = stages.gate_keyed(stages.plan_of(MODEL), "g2")
        assert gate is not None and gate.mode != "suggested"
        with pytest.raises(pairs.Refused) as why:
            pairs.edit(session, MODEL, "g2", g2.pairs_revision, "approve", None)
        assert why.value.key == "no_approvals"
        ex.archived_at = datetime.now(UTC)
        session.flush()
        with pytest.raises(pairs.Refused) as why:
            pairs.edit(session, MODEL, G3, _gate(session).pairs_revision, "approve", None)
        assert why.value.key == "archived"
    finally:
        session.rollback()
        session.close()


def test_a_gate_never_reconciled_is_reconciled_alone_first() -> None:
    """The cold read: the first save on a gate never reconciled stores the
    fill the page showed, that gate's alone, so no other open page goes
    stale."""
    session = db.new_session()
    try:
        g3 = _gate(session)
        for p in session.scalars(select(Pair).where(Pair.gate_id == g3.id)):
            session.delete(p)
        g3.pairs_revision = 0
        session.flush()
        others = {
            g.key: g.pairs_revision
            for g in session.scalars(
                select(Gate).where(Gate.exercise_id == g3.exercise_id, Gate.key != G3)
            )
        }
        rev = pairs.edit(session, MODEL, G3, 0, "approve", None)
        assert rev >= 2  # reconciled, then approved
        assert session.scalars(select(Pair).where(Pair.gate_id == g3.id)).first() is not None
        assert {
            g.key: g.pairs_revision
            for g in session.scalars(
                select(Gate).where(Gate.exercise_id == g3.exercise_id, Gate.key != G3)
            )
        } == others
    finally:
        session.rollback()
        session.close()


def test_a_kept_dossier_no_longer_entered_is_listed_and_released(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Ruling 82: an approved dossier withdrawn keeps its pairs, flagged;
    the gate page lists it, and Release lets them go."""
    from applydesk import submissions
    from applydesk.models import Application

    first = _entered()[0]
    monkeypatch.setattr(submissions.workflow, "withdrawal_closed_by", lambda _e, _a: "")
    session = db.new_session()
    try:
        did = _dossier_id(session, first)
        rev = pairs.edit(
            session,
            MODEL,
            G3,
            _gate(session).pairs_revision,
            "approve",
            None,
            dossiers=(first.key,),
        )
        app = session.scalars(select(Application).where(Application.public_id == first.key)).one()
        person = session.get(Person, app.person_id)
        assert person is not None
        submissions.withdraw(session, _model(session), app, person, "")
        assert _held(session, did)  # kept
        session.commit()
        listed = pairs.departed(MODEL, G3)
        assert [(d, why) for d, why, _ in listed] == [
            (first.public_id, "No longer entered at this gate")
        ]
        rev = pairs.revision(MODEL, G3)
        with pytest.raises(pairs.Refused) as why:
            pairs.edit(
                session, MODEL, G3, rev, "release", None, dossiers=(_entered()[0].public_id,)
            )
        assert why.value.key == "entered"
        pairs.edit(session, MODEL, G3, rev, "release", None, dossiers=(first.public_id,))
        session.commit()
        assert not _held(session, did) and pairs.departed(MODEL, G3) == ()
    finally:
        session.rollback()
        session.close()
