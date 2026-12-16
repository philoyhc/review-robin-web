"""A detached gate's new Review Robin session (segment AD6D; ruling 58
amended): *Set up in Review Robin* again on a gate unlinked in Review
Robin starts the next session round, a create rather than an update; the
card, the creator and every later step read that round alone; the old
session's steps and progress go, its pairs and transfers stay."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from applydesk import db, rr_store
from applydesk.models import AuditEvent, Exercise, Gate, GateProgress
from applydesk.tests.test_rr_live import _answer, _pull, _sent
from applydesk.tests.test_rr_steps import EX, _client, _post, _transfers

pytestmark = pytest.mark.usefixtures("applydesk_db")


@pytest.fixture(autouse=True)
def _live(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(rr_store, "simulated", lambda public_id: False)


def _gate() -> tuple[int, int, str | None, int]:
    """g3's round, revision, `sent_at` (as text) and progress rows."""
    session = db.new_session()
    try:
        gate = session.scalars(
            select(Gate)
            .join(Exercise, Exercise.id == Gate.exercise_id)
            .where(Exercise.public_id == EX, Gate.key == "g3")
        ).one()
        progress = len(
            session.scalars(select(GateProgress).where(GateProgress.gate_id == gate.id)).all()
        )
        sent = gate.sent_at.isoformat() if gate.sent_at else None
        return gate.rr_round, gate.rr_revision, sent, progress
    finally:
        session.close()


def _detached(client: TestClient) -> str:
    """g3 sent, opened with progress, then unlinked in Review Robin; the
    first round's creating transfer."""
    emails = _sent(client)
    first = rr_store.creating(EX, "g3")
    assert _pull(client, {"state": "ready", "reviewers": [[emails[0], 1]]}).status_code == 200
    assert _pull(client, {"notLinked": True}).status_code == 200
    assert rr_store.kept(EX, "g3").state == "detached"
    return first


def test_a_detached_gate_sets_up_a_new_session_as_a_create() -> None:
    client = _client()
    first = _detached(client)
    got = _post(client, "set_up", code=f"{EX}-g3-2").json()
    pending = got["pending"]
    # The next round's set-up is a create, never an update of the old draft.
    assert pending["creates"] is True and pending["path"] == "sessions"
    assert pending["body"]["session_suggestion"]["code"] == f"{EX}-g3-2"
    assert rr_store.kept(EX, "g3").state == "detached"  # nothing moves until it answers
    assert _answer(client, pending["transfer"], "created").status_code == 200
    kept = rr_store.kept(EX, "g3")
    assert kept.state == "set_up"
    round_, _, sent, progress = _gate()
    # The old session's steps and progress go (author, 2026-12-15).
    assert (round_, sent, progress) == (2, None, 0)
    # Its creator is the new round's; the old one's transfers stay on record.
    assert rr_store.creating(EX, "g3") == pending["transfer"] != first
    rounds = {t.transfer_id: t.session_round for t in _transfers()}
    assert rounds[first] == 1 and rounds[pending["transfer"]] == 2


def test_the_card_and_later_steps_read_the_new_round() -> None:
    client = _client()
    _detached(client)
    old = rr_store.card(EX, "g3")
    assert old.sent is not None  # the first round's send
    pending = _post(client, "set_up", code=f"{EX}-g3-2").json()["pending"]
    _answer(client, pending["transfer"], "created")
    card = rr_store.card(EX, "g3")
    assert card.set_up is not None and card.set_up.code == f"{EX}-g3-2"
    assert card.sent is None  # the new session is not sent yet
    # Its rosters go as an update naming the new round's creator.
    send = _post(client, "send", code=f"{EX}-g3-2").json()
    assert send["pending"]["path"] == f"{pending['transfer']}/update", send
    _answer(client, send["pending"]["transfer"], "updated")
    assert rr_store.kept(EX, "g3").state == "sent"
    assert rr_store.card(EX, "g3").sent is not None


def test_the_new_set_up_is_audited_with_its_round() -> None:
    client = _client()
    _detached(client)
    pending = _post(client, "set_up", code=f"{EX}-g3-2").json()["pending"]
    _answer(client, pending["transfer"], "created")
    session = db.new_session()
    try:
        last = session.scalars(
            select(AuditEvent)
            .where(AuditEvent.event_type == "gate.set_up")
            .order_by(AuditEvent.id.desc())
        ).first()
        assert last is not None and (last.detail or {}).get("context", {}).get("round") == 2
    finally:
        session.close()


def test_a_refused_new_set_up_leaves_the_gate_detached() -> None:
    client = _client()
    first = _detached(client)
    pending = _post(client, "set_up", code=f"{EX}-g3").json()["pending"]
    _answer(client, pending["transfer"], "session_code_conflict")
    assert rr_store.kept(EX, "g3").state == "detached"
    assert _gate()[0] == 1
    assert rr_store.creating(EX, "g3") == first


@pytest.mark.parametrize("step", ["send", "resend"])
def test_a_detached_gate_still_refuses_the_other_steps(step: str) -> None:
    client = _client()
    _detached(client)
    got = _post(client, step)
    assert got.status_code == 409 and got.json()["key"] == "opened"


def test_only_a_detached_gate_sets_up_again() -> None:
    """Results in is final; an opened or closed session is Review Robin's."""
    client = _client()
    _sent(client)
    assert _pull(client, {"state": "ready", "reviewers": []}).status_code == 200
    got = _post(client, "set_up", code=f"{EX}-g3-2")
    assert got.status_code == 409 and got.json()["key"] == "opened"
    _pull(client, {"notLinked": True})
    assert _post(client, "conclude").status_code == 200
    got = _post(client, "set_up", code=f"{EX}-g3-2")
    assert got.status_code == 409 and got.json()["key"] == "opened"


def test_its_pairs_are_kept_and_editable_again() -> None:
    """Author, 2026-12-15: the pairs stay, and unlock until the new session
    opens (ruling 29's lock follows the state)."""
    from applydesk import workflow

    client = _client()
    _detached(client)
    assert workflow.gate_opened(*workflow.gate_sent(EX, "g3"))
    session = db.new_session()
    try:
        gate_id = session.scalars(
            select(Gate.id)
            .join(Exercise, Exercise.id == Gate.exercise_id)
            .where(Exercise.public_id == EX, Gate.key == "g3")
        ).one()
        before = rr_store.held_pairs(session, gate_id)
    finally:
        session.close()
    pending = _post(client, "set_up", code=f"{EX}-g3-2").json()["pending"]
    _answer(client, pending["transfer"], "created")
    assert not workflow.gate_opened(*workflow.gate_sent(EX, "g3"))
    session = db.new_session()
    try:
        assert rr_store.held_pairs(session, gate_id) == before
    finally:
        session.close()


def test_a_gate_is_not_concluded_while_its_new_set_up_is_pending() -> None:
    """Codex on #4476: a conclusion pressed while the new session's set-up
    awaits its answer would be undone when the answer lands, so it waits."""
    client = _client()
    _detached(client)
    pending = _post(client, "set_up", code=f"{EX}-g3-2").json()["pending"]
    got = _post(client, "conclude")
    assert got.status_code == 409 and got.json()["key"] == "pending"
    assert rr_store.kept(EX, "g3").state == "detached"
    _answer(client, pending["transfer"], "created")
    assert rr_store.kept(EX, "g3").state == "set_up"


def test_a_new_set_up_closes_the_unlinked_session_s_pending_transfer() -> None:
    """The cumulative read: a re-send left pending when the session was
    unlinked would hold the new set-up until it expired, its button gone."""
    from applydesk.tests.test_rr_live import _sent as sent

    client = _client()
    sent(client)
    held = _post(client, "resend", name="RA interviews, renamed").json()["pending"]
    assert _pull(client, {"notLinked": True}).status_code == 200
    assert rr_store.kept(EX, "g3").state == "detached"
    got = _post(client, "set_up", code=f"{EX}-g3-2")
    assert got.status_code == 200, got.json()
    status = {t.transfer_id: t.status for t in _transfers()}
    assert status[held["transfer"]] == "expired"
    # A late answer to it is refused, never received into the new round.
    assert _answer(client, held["transfer"], "updated").status_code == 409


def test_the_stand_in_knows_a_sample_gate_s_first_session_alone() -> None:
    """The cumulative read: a sample gate's new session is not the one the
    stand-in reports, so a pull keeps its state rather than detaching it."""
    from applydesk import review_robin

    assert review_robin.pull("k7mfr3pq8z", "g3", {1: 4}) is not None
    assert review_robin.pull("k7mfr3pq8z", "g3", {1: 4}, session_round=2) is None


def test_a_real_detached_card_names_both_ways_out_and_no_sample() -> None:
    """AD6D's browser check: the Link line names the new way out, and a real
    gate's card never says *Sent (sample)*."""
    from applydesk.tests.test_rr_steps import PAGE

    client = _client()
    _detached(client)
    card = client.get(f"{PAGE}/g3").text.split('id="ev-rr"')[1]
    assert "mark it concluded, or set up a new session" in card
    assert "<dd data-rr-last>Sent</dd>" in card
