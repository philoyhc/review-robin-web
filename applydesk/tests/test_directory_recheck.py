"""*Recheck* (segment AD2Y rung 5): a list's people not yet matched to a
directory account asked of the directory again, those now found bound and
the counts audited; an expired sign-in binds nothing."""

from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from applydesk import db, directory
from applydesk.models import AuditEvent, Exercise, Person
from applydesk.tests._host import host_with
from cordware.graph import DirectoryUser, GraphError

pytestmark = pytest.mark.usefixtures("applydesk_db")

LOBBY = "/applydesk/operator/exercises"
MODEL = "wa9juxbc2t"
FOUND = "arun.kumar@example.edu"  # in the fake directory, in no sample
MISSING = "nobody.here@example.edu"
FILE = f"Name,Email\nArun,{FOUND}\nNobody,{MISSING}\n"


def _client() -> TestClient:
    return TestClient(host_with(("applydesk",))[0], follow_redirects=False)


def _no_directory(monkeypatch: pytest.MonkeyPatch) -> None:
    def no_token(request: object) -> object:
        raise GraphError("no_token")

    monkeypatch.setattr(directory, "for_request", no_token)


def _bound(address: str) -> bool:
    session = db.new_session()
    try:
        found = session.scalar(select(Person).where(Person.email_key == address))
        return found is not None and found.object_id is not None
    finally:
        session.close()


def _last_recheck() -> dict[str, Any]:
    session = db.new_session()
    try:
        event = session.scalar(
            select(AuditEvent)
            .where(AuditEvent.event_type == "exercise.directory_rechecked")
            .order_by(AuditEvent.id.desc())
        )
        assert event is not None
        return dict(event.detail or {})
    finally:
        session.close()


@pytest.mark.parametrize("path", ["candidates", "invitees"])
def test_recheck_binds_whom_the_directory_now_finds(
    path: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = _client()
    with monkeypatch.context() as m:
        _no_directory(m)
        assert (
            client.post(f"{LOBBY}/{MODEL}/{path}", json={"action": "csv", "text": FILE}).status_code
            == 200
        )
    assert not _bound(FOUND)
    reply = client.post(f"{LOBBY}/{MODEL}/{path}", json={"action": "recheck"})
    assert reply.status_code == 200, reply.text
    assert reply.json()["said"].startswith("Rechecked. Directory: 1 found, 1 not found.")
    assert _bound(FOUND) and not _bound(MISSING)
    listed = {c["email"]: c["verified"] for c in reply.json()["candidates"]}
    assert listed[FOUND] is True
    detail = _last_recheck()
    assert detail["context"]["list"] == path
    assert detail["counts"]["directory_by_mail"] == 1


class _Expired:
    def find_users(self, address: str) -> list[DirectoryUser]:
        raise GraphError("unauthorized", 401)

    def search_users(self, prefix: str) -> list[DirectoryUser]:
        raise GraphError("unauthorized", 401)


def test_an_expired_sign_in_binds_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    client = _client()
    with monkeypatch.context() as m:
        _no_directory(m)
        client.post(f"{LOBBY}/{MODEL}/invitees", json={"action": "csv", "text": FILE})
    monkeypatch.setattr(directory, "for_request", lambda request: _Expired())
    reply = client.post(f"{LOBBY}/{MODEL}/invitees", json={"action": "recheck"})
    assert reply.status_code == 400 and reply.json()["renew"] is True
    assert not _bound(FOUND)


def test_nothing_pending_says_so() -> None:
    client = _client()
    client.post(f"{LOBBY}/{MODEL}/invitees", json={"action": "csv", "text": f"Email\n{FOUND}\n"})
    reply = client.post(f"{LOBBY}/{MODEL}/invitees", json={"action": "recheck"})
    assert reply.json()["said"] == "Everyone here is already verified."


def test_panels_recheck_binds_the_saved_roster(monkeypatch: pytest.MonkeyPatch) -> None:
    client = _client()
    made = client.post(f"{LOBBY}/new", data={"name": "Recheck panels"}).headers["location"]
    made = made.rsplit("/", 1)[-1]
    snapshot = {
        "revision": 0,
        "panels": [{"key": "made-1", "name": "Readers"}],
        "people": [
            {"name": "Arun", "email": FOUND, "note": "", "panels": ["made-1"]},
            {"name": "Nobody", "email": MISSING, "note": "", "panels": ["made-1"]},
        ],
    }
    with monkeypatch.context() as m:
        _no_directory(m)
        assert client.post(f"{LOBBY}/{made}/panels", json=snapshot).status_code == 200
    assert not _bound(FOUND)
    reply = client.post(f"{LOBBY}/{made}/panels/recheck", json={})
    assert reply.status_code == 200, reply.text
    assert reply.json()["said"].startswith("Rechecked. Directory: 1 found")
    assert _bound(FOUND)
    assert _last_recheck()["context"]["list"] == "panels"
    session = db.new_session()
    try:
        assert (
            session.scalar(select(Exercise.panels_revision).where(Exercise.public_id == made)) == 1
        )
    finally:
        session.close()


def test_an_account_held_under_another_address_is_held_not_found() -> None:
    """Cold read: a pending person by an account's UPN, while that account's
    person is on record by its mail, stays pending; Recheck says so rather
    than counting them found every time."""
    from applydesk import invitees, people
    from cordware.graph import FAKE_USERS

    jane = FAKE_USERS[0]  # mail jane.tan@, UPN e0123456@
    session = db.new_session()
    try:
        people.from_directory(session, jane, "local-tenant", None)
        waiting = people.pending(session, jane.user_principal_name, None)
        invitees.add(session, MODEL, waiting, "csv", None)
        session.commit()
    finally:
        session.close()
    reply = _client().post(f"{LOBBY}/{MODEL}/invitees", json={"action": "recheck"})
    assert reply.status_code == 200, reply.text
    said = reply.json()["said"]
    assert "0 found" in said and "1 on an account already on record under another address" in said
    assert _last_recheck()["counts"]["directory_held"] == 1


def test_panels_recheck_with_an_expired_sign_in_binds_nothing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = _client()
    made = client.post(f"{LOBBY}/new", data={"name": "Expired recheck"}).headers["location"]
    made = made.rsplit("/", 1)[-1]
    snapshot = {
        "revision": 0,
        "panels": [{"key": "made-1", "name": "Readers"}],
        "people": [{"name": "Arun", "email": FOUND, "note": "", "panels": ["made-1"]}],
    }
    with monkeypatch.context() as m:
        _no_directory(m)
        assert client.post(f"{LOBBY}/{made}/panels", json=snapshot).status_code == 200
    monkeypatch.setattr(directory, "for_request", lambda request: _Expired())
    reply = client.post(f"{LOBBY}/{made}/panels/recheck", json={})
    assert reply.status_code == 400 and reply.json()["renew"] is True
    assert not _bound(FOUND)


def test_a_held_mail_match_leaves_by_mail_not_by_upn() -> None:
    """Codex on #4289: a held answer leaves the category it was counted
    in, so a bound UPN match beside a held mail match stays by UPN."""
    from applydesk import invitees, people
    from cordware.graph import FAKE_USERS
    from cordware.graph import DirectoryUser as User

    jane = FAKE_USERS[0]  # mail jane.tan@, UPN e0123456@
    moved = User(jane.id, jane.display_name, "jane.old@example.edu", jane.user_principal_name)
    session = db.new_session()
    try:
        people.from_directory(session, moved, "local-tenant", None)  # on record by an old mail
        for address in ("jane.tan@example.edu", "lab01@example.edu"):  # lab01: by UPN, no mail
            invitees.add(session, MODEL, people.pending(session, address, None), "csv", None)
        session.commit()
    finally:
        session.close()
    reply = _client().post(f"{LOBBY}/{MODEL}/invitees", json={"action": "recheck"})
    assert reply.status_code == 200, reply.text
    counts = _last_recheck()["counts"]
    assert (counts["directory_by_mail"], counts["directory_by_upn"]) == (0, 1)
    assert counts["directory_held"] == 1
