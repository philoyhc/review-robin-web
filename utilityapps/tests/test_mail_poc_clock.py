"""The mail proof of concept's clock (segment U5, rung 4): off unless
`UTILITYAPPS_MAIL_CLOCK_SECONDS` is set; set, Utilities' lifespan starts
it, it sends a queued message with nobody signed in, and it stops with
the host."""

from __future__ import annotations

import time

import pytest
from fastapi.testclient import TestClient

from utilityapps import db
from utilityapps.mail_poc.routes import WRITE_HEADER
from utilityapps.models import MailPocSend
from utilityapps.tests._host import host_with

NOW_SEND = {"to": ["ada@example.edu"], "subject": "Hello", "body": "Body", "now": True}


def _status(send_id: int) -> str:
    session = db.new_session()
    try:
        row = session.get(MailPocSend, send_id)
        assert row is not None
        return row.status
    finally:
        session.close()


def _only_id() -> int:
    session = db.new_session()
    try:
        (row,) = session.query(MailPocSend).all()
        return row.id
    finally:
        session.close()


@pytest.mark.usefixtures("utility_db")
def test_set_the_clock_sends_a_queued_message(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("UTILITYAPPS_MAIL_CLOCK_SECONDS", "0.05")
    with TestClient(host_with(("utilities",))[0]) as client:
        reply = client.post("/utilities/mail-poc/sends", json=NOW_SEND, headers={WRITE_HEADER: "1"})
        assert reply.status_code == 200, reply.text
        send_id = _only_id()
        deadline = time.monotonic() + 5
        while _status(send_id) != "sent" and time.monotonic() < deadline:
            time.sleep(0.05)
        assert _status(send_id) == "sent"
        assert "mail-clock-off" not in client.get("/utilities/mail-poc/").text


@pytest.mark.usefixtures("utility_db")
def test_unset_the_clock_sends_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("UTILITYAPPS_MAIL_CLOCK_SECONDS", raising=False)
    with TestClient(host_with(("utilities",))[0]) as client:
        client.post("/utilities/mail-poc/sends", json=NOW_SEND, headers={WRITE_HEADER: "1"})
        time.sleep(0.2)
        assert _status(_only_id()) == "pending"
