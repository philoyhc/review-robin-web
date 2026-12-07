"""The Admin page (segment U8 rung 3, the scaffold): super-admin only,
reached from the account menu, its two cards with real copy, the Users
table's columns the grantable tools."""

from __future__ import annotations

import re

import pytest
from fastapi.testclient import TestClient

from cordware.settings import identity_settings
from utilityapps.tests._host import host_with


@pytest.fixture
def client() -> TestClient:
    return TestClient(host_with(("utilities",))[0])


def test_the_super_admin_gets_the_page_uncached(client: TestClient) -> None:
    page = client.get("/utilities/admin")
    assert page.status_code == 200
    assert page.headers["cache-control"] == "no-store"
    assert "<h1>Admin</h1>" in page.text
    assert '<h2 id="add-h">Add user</h2>' in page.text
    assert '<h2 id="users-h">Users</h2>' in page.text
    assert "No users have been added." in page.text


def test_the_columns_are_the_grantable_tools(client: TestClient) -> None:
    """All but the Interop and Mail proofs of concept (the author's Q1)."""
    head = client.get("/utilities/admin").text.split("<thead>")[1].split("</thead>")[0]
    assert re.findall(r'<th scope="col" class="c">([^<]+)</th>', head) == [
        "Email Address Checker",
        "Calibrator",
        "Photo proof of concept",
        "Telegram egress probe",
    ]


def test_the_scaffold_s_controls_are_inert(client: TestClient) -> None:
    text = client.get("/utilities/admin").text
    assert 'id="add-who" autocomplete="off"' in text
    assert re.search(r'<input[^>]+id="add-who"[^>]+disabled>', text)
    assert '<button type="button" class="btn primary" disabled>Add user</button>' in text


def test_someone_else_gets_a_403(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(identity_settings, "fake_auth_super_admin", False)
    page = client.get("/utilities/admin")
    assert page.status_code == 403
    assert "data-admin-entry" not in page.text


def test_nobody_signed_in_gets_a_401(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(identity_settings, "allow_fake_auth", False)
    assert client.get("/utilities/admin").status_code == 401


def test_the_account_menu_leads_to_admin_except_on_it(client: TestClient) -> None:
    """`cordware/spec/header_chrome.md` §4: an entry is omitted on its own
    page (author, 2026-12-07: Admin in the account menu, as elsewhere)."""
    entry = '<a href="/utilities/admin" data-admin-entry>Admin</a>'
    assert entry in client.get("/utilities/").text
    assert entry in client.get("/utilities/email-check/").text
    assert "data-admin-entry" not in client.get("/utilities/admin").text
