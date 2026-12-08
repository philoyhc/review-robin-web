"""A real gate's Review Robin steps (segment AD6 rung 2): prepared on the
server as a pending transfer whose envelope the browser sends, then
recorded from Review Robin's answer, received, retried with the same
transfer or refused (`spec/handoffs.md` §4–§7). The sample gate g3 is run
as a real one, the stand-in switched off."""

from __future__ import annotations

import csv
import io
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from applydesk import db, handoff, pairs, rr_store
from applydesk.models import AuditEvent
from applydesk.tests.test_rr_steps import EX, PAGE, _client, _post, _transfers

pytestmark = pytest.mark.usefixtures("applydesk_db")


@pytest.fixture(autouse=True)
def _live(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(rr_store, "simulated", lambda public_id: False)


def _answer(client: TestClient, transfer: str, answer: str) -> Any:
    return client.post(f"{PAGE}/g3/rr/answer", json={"transfer": transfer, "answer": answer})


def _events(event_type: str) -> int:
    session = db.new_session()
    try:
        return (
            session.scalar(
                select(func.count())
                .select_from(AuditEvent)
                .where(AuditEvent.event_type == event_type)
            )
            or 0
        )
    finally:
        session.close()


def _fields(settings: str) -> list[str]:
    return [r[0] for r in list(csv.reader(io.StringIO(settings)))[1:]]


def test_a_set_up_is_pending_until_review_robin_answers() -> None:
    client = _client()
    got = _post(client, "set_up").json()
    pending = got["pending"]
    assert pending["creates"] is True and pending["path"] == "sessions"
    body = pending["body"]
    assert body["operation"] == "reviewrobin.create_draft_session"
    assert body["transfer_id"] == pending["transfer"]
    assert body["session_suggestion"] == {"name": "RA interviews", "code": f"{EX}-g3"}
    assert set(body["files"]) == {"settings"}  # a set-up sends settings alone (§4)
    # Nothing has moved yet: no state, no audit, the card's revision kept.
    assert rr_store.kept(EX, "g3").state == ""
    assert _events("gate.set_up") == 0
    assert got["revision"] == rr_store.card(EX, "g3").revision
    # Pressed again, the same transfer is sent again (§6).
    again = _post(client, "set_up").json()["pending"]
    assert again["transfer"] == pending["transfer"] and again["body"] == body
    assert len(_transfers()) == 1


def test_a_received_answer_records_the_step() -> None:
    client = _client()
    pending = _post(client, "set_up").json()["pending"]
    got = _answer(client, pending["transfer"], "created").json()
    assert got["received"] is True and got["said"].startswith("Set up: Review Robin holds")
    assert "(simulated)" not in got["said"]
    assert rr_store.kept(EX, "g3").state == "set_up" and _events("gate.set_up") == 1
    assert got["setUp"]["code"] == f"{EX}-g3"
    # Recorded once: the same answer again is stale.
    assert _answer(client, pending["transfer"], "created").status_code == 409


def test_the_rosters_go_as_an_update_naming_the_creating_transfer() -> None:
    client = _client()
    created = _post(client, "set_up").json()["pending"]
    _answer(client, created["transfer"], "created")
    got = client.post(
        f"{PAGE}/g3/pairs", json={"op": "approve", "revision": pairs.revision(EX, "g3")}
    )
    assert got.status_code == 200
    update = _post(client, "send").json()["pending"]
    assert update["creates"] is False
    assert update["path"] == f"{created['transfer']}/update"
    body = update["body"]
    assert body["operation"] == "reviewrobin.update_draft_session"
    assert "session_suggestion" not in body
    assert {"reviewers", "reviewees", "settings"} <= set(body["files"])
    # A re-send carries only the rows the profile owns (§6a): the session's
    # owned fields and tags, and the gate's instrument (Codex on #4444).
    fields = _fields(body["files"]["settings"])
    assert fields and all(handoff.owned(f) for f in fields)
    assert "instruments[1].linked_mode" in fields
    assert _answer(client, update["transfer"], "updated").json()["received"] is True
    assert rr_store.kept(EX, "g3").state == "sent"


@pytest.mark.parametrize(
    "answer", ["server_error", "network", "unreadable", "transfer_in_progress"]
)
def test_a_retry_keeps_the_transfer_pending(answer: str) -> None:
    client = _client()
    pending = _post(client, "set_up").json()["pending"]
    got = _answer(client, pending["transfer"], answer).json()
    assert "Press the step again" in got["said"]
    assert rr_store.kept(EX, "g3").state == ""
    assert _post(client, "set_up").json()["pending"]["transfer"] == pending["transfer"]


def test_a_refusal_closes_the_transfer_and_the_next_press_is_new() -> None:
    client = _client()
    pending = _post(client, "set_up").json()["pending"]
    got = _answer(client, pending["transfer"], "not_authorized").json()
    assert "not an operator there" in got["said"]
    assert rr_store.kept(EX, "g3").state == ""
    rows = _transfers()
    assert [r.status for r in rows] == ["not_authorized"]
    fresh = _post(client, "set_up").json()["pending"]
    assert fresh["transfer"] != pending["transfer"]


def test_another_step_waits_while_one_is_pending() -> None:
    client = _client()
    _post(client, "set_up")
    got = _post(client, "send")
    assert got.status_code == 409 and got.json()["key"] == "pending"


def test_an_unknown_or_malformed_answer_is_refused() -> None:
    client = _client()
    assert _answer(client, "not-a-transfer", "created").status_code == 409
    got = client.post(f"{PAGE}/g3/rr/answer", json={"transfer": "x" * 40, "answer": "created"})
    assert got.status_code == 400


def test_the_card_knows_where_review_robin_takes_a_handoff() -> None:
    page = _client().get(f"{PAGE}/g3").text
    assert '"live": true' in page
    assert '"rrHandoffs": "/reviewrobin/operator/handoffs/"' in page
