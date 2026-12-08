"""A gate set up in Review Robin, its rosters not sent, removed on Process
(segment AD6 rung 5b; ruling 80): the save names the discard of its empty
draft there (`spec/handoffs.md` §6b), for the page to send."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from applydesk import db, rr_store
from applydesk.models import Exercise, Gate, GateTransfer
from applydesk.tests._host import host_with
from applydesk.tests.test_gate_setup import _people

pytestmark = pytest.mark.usefixtures("applydesk_db")

LOBBY = "/applydesk/operator/exercises"


def _review(*gate_keys: str) -> dict[str, Any]:
    gates = [
        {
            "key": key,
            "label": "Read",
            "from": "",
            "to": "",
            "description": "",
            "confidential": False,
            "rule": None,
            "mode": "automatic",
            "sources": [],
            "total": {"min": 0, "max": 0},
            "fields": [],
            "results": [],
        }
        for key in gate_keys
    ]
    return {
        "name": "Review",
        "from": "",
        "to": "",
        "shown": True,
        "published": False,
        "form": None,
        "gates": gates,
        "outcome": None,
    }


def _made(client: TestClient) -> str:
    made = client.post(f"{LOBBY}/new", data={"name": "Discards"}).headers["location"]
    made = made.rsplit("/", 1)[-1]
    reply = client.post(
        f"{LOBBY}/{made}/process", json={"stages": [_people(), _review("gnew1")], "revision": 0}
    )
    assert reply.status_code == 200, reply.text
    return made


def _set_up(public_id: str, status: str = "created") -> str:
    """g1 set up in Review Robin, as a received set-up leaves it."""
    session = db.new_session()
    try:
        gate = session.scalars(
            select(Gate)
            .join(Exercise, Exercise.id == Gate.exercise_id)
            .where(Exercise.public_id == public_id, Gate.key == "g1")
        ).one()
        gate.rr_state = "set_up"
        transfer = str(uuid.uuid4())
        session.add(
            GateTransfer(
                gate_id=gate.id,
                transfer_id=transfer,
                kind="set_up",
                session_name="Discards — Read",
                session_code=f"{public_id}-g1",
                status=status,
                made_at=datetime.now(UTC),
            )
        )
        session.commit()
        return transfer
    finally:
        session.close()


def test_removing_a_set_up_gate_names_the_discard_of_its_draft() -> None:
    client = TestClient(host_with(("applydesk",))[0], follow_redirects=False)
    made = _made(client)
    creating = _set_up(made)
    reply = client.post(f"{LOBBY}/{made}/process", json={"stages": [_people()], "revision": 1})
    assert reply.status_code == 200, reply.text
    got = reply.json()
    assert got["rrHandoffs"] == "/reviewrobin/operator/handoffs/"
    [discard] = got["discards"]
    assert discard["path"] == f"{creating}/discard"
    assert discard["code"] == f"{made}-g1"
    body = discard["body"]
    assert body["operation"] == "reviewrobin.discard_draft_session"
    assert body["source_app"] == "applydesk" and body["protocol_version"] == 1
    assert body["transfer_id"] != creating and uuid.UUID(body["transfer_id"])
    assert "files" not in body and "session_suggestion" not in body


def test_a_kept_gate_or_one_never_set_up_names_no_discard() -> None:
    client = TestClient(host_with(("applydesk",))[0], follow_redirects=False)
    made = _made(client)
    _set_up(made)
    kept = client.post(
        f"{LOBBY}/{made}/process", json={"stages": [_people(), _review("g1")], "revision": 1}
    )
    assert kept.status_code == 200 and "discards" not in kept.json()
    other = _made(client)
    gone = client.post(f"{LOBBY}/{other}/process", json={"stages": [_people()], "revision": 1})
    assert gone.status_code == 200 and "discards" not in gone.json()


def test_a_set_up_review_robin_never_received_names_no_discard() -> None:
    client = TestClient(host_with(("applydesk",))[0], follow_redirects=False)
    made = _made(client)
    _set_up(made, status="pending")
    session = db.new_session()
    try:
        assert rr_store.set_up_only(session, made) == {}
    finally:
        session.close()


def test_a_sample_exercise_discards_nothing() -> None:
    session = db.new_session()
    try:
        assert rr_store.set_up_only(session, "wa9juxbc2t") == {}
    finally:
        session.close()
