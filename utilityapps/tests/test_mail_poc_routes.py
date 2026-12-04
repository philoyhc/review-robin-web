"""The scheduled mail proof of concept's page and *Compose* (segment U5,
rungs 3 and 4), behind the super-admin gate. The rules themselves are
`test_mail_poc_service.py`'s."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from cordware.settings import identity_settings
from utilityapps.mail_poc import service
from utilityapps.mail_poc.routes import WRITE_HEADER
from utilityapps.tests._host import host_with

PAGE = "/utilities/mail-poc/"
SENDS = "/utilities/mail-poc/sends"
WRITE = {WRITE_HEADER: "1"}


@pytest.fixture
def client(utility_db: None) -> TestClient:
    return TestClient(host_with(("utilities",))[0])


def ahead(minutes: int) -> str:
    at = datetime.now(UTC) + timedelta(minutes=minutes)
    return at.astimezone(service.LOCAL).strftime("%Y-%m-%dT%H:%M")


def message(**overrides: object) -> dict[str, object]:
    body: dict[str, object] = {
        "to": ["ada@example.edu"],
        "subject": "Hello",
        "body": "Body",
        "times": [ahead(10), "", ahead(20), "", ""],
    }
    body.update(overrides)
    return body


def test_the_page_shows_its_five_cards(client: TestClient) -> None:
    page = client.get(PAGE)
    assert page.status_code == 200
    assert page.headers["cache-control"] == "no-store"
    assert "<h1>Mail proof of concept</h1>" in page.text
    assert "<title>Mail proof of concept" in page.text
    assert page.text.count("function add(value") == 1
    for heading in ("Token check", "Compose", "Scheduled sends", "Scope check", "Diagnostics log"):
        assert f">{heading}</h2>" in page.text
    for n in range(1, 6):
        assert f'id="mail-at-{n}" data-mail-at' in page.text
    assert 'id="mail-at-6"' not in page.text
    assert "Up to 10 addressees" in page.text
    assert "Nothing queued yet." in page.text
    # The clock is off unless set: the page says so.
    assert 'id="mail-clock-off"' in page.text
    # Token, scope and log are wired in rung 6.
    for control in ("mail-token", "mail-scope", "mail-log-csv"):
        assert f'id="{control}" disabled>' in page.text


def test_a_schedule_queues_and_lists_each_time(client: TestClient) -> None:
    reply = client.post(SENDS, json=message(), headers=WRITE)
    assert reply.status_code == 200, reply.text
    assert reply.json()["queued"] == 2 and reply.json()["said"] == "Queued 2 sends."
    page = client.get(PAGE).text
    assert page.count(f'data-batch="{reply.json()["batch"]}"') == 2
    assert page.count("<td>Waiting</td>") == 2 and "ada@example.edu" in page


def test_send_now_queues_one_row(client: TestClient) -> None:
    reply = client.post(SENDS, json=message(now=True, times=None), headers=WRITE)
    assert reply.status_code == 200, reply.text
    assert reply.json()["queued"] == 1
    assert reply.json()["said"].startswith("Queued to send now")


def test_a_refusal_queues_nothing(client: TestClient) -> None:
    reply = client.post(SENDS, json=message(times=["", "", ""]), headers=WRITE)
    assert reply.status_code == 422
    assert reply.json()["error"] == "Fill in at least one send time."
    assert "Nothing queued yet." in client.get(PAGE).text


@pytest.mark.parametrize(
    "body",
    [b"not json", b"[1, 2]", b'{"to": "ada@example.edu", "subject": "s", "body": "b"}'],
)
def test_a_malformed_post_is_refused(client: TestClient, body: bytes) -> None:
    reply = client.post(SENDS, content=body, headers={**WRITE, "Content-Type": "application/json"})
    assert reply.status_code == 400


def test_a_write_without_the_page_s_header_is_refused(client: TestClient) -> None:
    assert client.post(SENDS, json=message()).status_code == 403


def test_someone_not_super_admin_gets_a_403(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(identity_settings, "fake_auth_super_admin", False)
    page = client.get(PAGE)
    assert page.status_code == 403 and "<h1>Not available</h1>" in page.text
    assert client.post(SENDS, json=message(), headers=WRITE).status_code == 403


def test_the_page_is_not_on_the_index(client: TestClient) -> None:
    assert "/mail-poc/" not in client.get("/utilities/").text


PEOPLE = "/utilities/mail-poc/people"


def test_the_people_search_answers_from_the_directory(client: TestClient) -> None:
    found = client.get(PEOPLE, params={"q": "ja"}).json()["people"]
    assert found == [{"name": "Jane Tan", "address": "jane.tan@example.edu"}]
    # An account with no mail is offered at its sign-in name.
    assert client.get(PEOPLE, params={"q": "lab"}).json()["people"] == [
        {"name": "Lab Account", "address": "lab01@example.edu"}
    ]


def test_a_search_shorter_than_two_characters_asks_nothing(client: TestClient) -> None:
    assert client.get(PEOPLE, params={"q": " j "}).json() == {"people": []}


def test_a_refused_search_says_so(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    from cordware import graph

    class Expired:
        def search_users(self, prefix: str) -> list[graph.DirectoryUser]:
            raise graph.GraphError("unauthorized", 401)

    monkeypatch.setattr("utilityapps.mail_poc.routes.directory_for", lambda request: Expired())
    reply = client.get(PEOPLE, params={"q": "ja"})
    assert reply.status_code == 502
    assert reply.json()["kind"] == "unauthorized"


def test_the_search_is_super_admin_only(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(identity_settings, "fake_auth_super_admin", False)
    assert client.get(PEOPLE, params={"q": "ja"}).status_code == 403
