"""The scheduled mail proof of concept's page (segment U5, rung 3: the
scaffold): its five cards, inert, behind the super-admin gate."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from cordware.settings import identity_settings
from utilityapps.tests._host import host_with

PAGE = "/utilities/mail-poc/"


@pytest.fixture
def client() -> TestClient:
    return TestClient(host_with(("utilities",))[0])


def test_the_page_shows_five_inert_cards(client: TestClient) -> None:
    page = client.get(PAGE)
    assert page.status_code == 200
    assert page.headers["cache-control"] == "no-store"
    assert "<h1>Mail proof of concept</h1>" in page.text
    for heading in ("Token check", "Compose", "Scheduled sends", "Scope check", "Diagnostics log"):
        assert f">{heading}</h2>" in page.text
    for n in range(1, 6):
        assert f'id="mail-at-{n}" disabled>' in page.text
    assert 'id="mail-at-6"' not in page.text
    for control in ("mail-token", "mail-schedule", "mail-now", "mail-scope", "mail-log-csv"):
        assert f'id="{control}" disabled>' in page.text
    assert "Up to 10 addressees." in page.text


def test_someone_not_super_admin_gets_a_403(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(identity_settings, "fake_auth_super_admin", False)
    page = client.get(PAGE)
    assert page.status_code == 403 and "<h1>Not available</h1>" in page.text


def test_the_page_is_not_on_the_index(client: TestClient) -> None:
    assert "/mail-poc/" not in client.get("/utilities/").text
