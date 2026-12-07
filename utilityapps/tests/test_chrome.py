"""The shared top bar on every Utilities page (segment U7 rung 2,
`cordware/spec/header_chrome.md` §2-§4)."""

from __future__ import annotations

import re

import pytest
from fastapi.testclient import TestClient

from cordware.settings import identity_settings
from utilityapps.tests._host import host_with
from utilityapps.web import initials

PAGES = [
    "/utilities/",
    "/utilities/email-check/",
    "/utilities/diagnostics/telegram-egress",
    "/utilities/interop-poc/",
    "/utilities/photo-poc/",
    "/utilities/mail-poc/",
]


@pytest.fixture
def client(utility_db: None) -> TestClient:
    return TestClient(host_with(("utilities",))[0])


@pytest.mark.parametrize("path", PAGES)
def test_every_page_has_the_bar_and_no_footer(client: TestClient, path: str) -> None:
    text = client.get(path).text
    assert '<header class="topbar">' in text
    assert 'aria-label="Switch area: Utilities"' in text
    assert 'class="tb-icon"' in text
    assert 'data-theme-choice="dark"' in text
    assert "<footer>" not in text


def test_the_account_menu_names_the_viewer_and_signs_out(client: TestClient) -> None:
    text = client.get("/utilities/email-check/").text
    assert re.search(r'<summary aria-label="Account: [^"]+">', text)
    assert "admin@example.edu" in text
    assert "<span>super admin</span>" in text
    assert '<a href="/.auth/logout">Sign out</a>' in text


def test_the_switcher_marks_the_index_and_leads_out(client: TestClient) -> None:
    index = client.get("/utilities/").text
    assert '<a href="/utilities/" aria-current="page">All tools' in index
    assert '<a href="/">All applications</a>' in index
    tool = client.get("/utilities/email-check/").text
    assert '<a href="/utilities/">All tools</a>' in tool


def test_someone_else_sees_no_super_admin_tier(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(identity_settings, "fake_auth_super_admin", False)
    page = client.get("/utilities/email-check/")
    assert page.status_code == 403
    assert '<header class="topbar">' in page.text
    assert "<span>super admin</span>" not in page.text


def test_the_top_line_is_the_workspace_default(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert 'class="sw-unit"' not in client.get("/utilities/").text
    monkeypatch.setattr(identity_settings, "institution_name", "Example University")
    assert '<span class="sw-unit">Example University</span>' in client.get("/utilities/").text


def test_the_theme_is_review_robins_choice(client: TestClient) -> None:
    text = client.get("/utilities/").text
    assert 'localStorage.getItem("rrw-theme")' in text
    assert ':root[data-theme="dark"]' in text
    assert "prefers-color-scheme" not in text


@pytest.mark.parametrize(
    ("label", "expected"),
    [("Jane Tan", "JT"), ("jane.tan@example.edu", "JE"), ("", "?"), ("Ada B Lovelace", "AB")],
)
def test_initials(label: str, expected: str) -> None:
    assert initials(label) == expected


def test_switch_to_lands_both_accounts_on_the_index(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A local run with a second fake account offers *Switch to …* in the
    account menu, landing on the index (the cold read on segment U7)."""
    monkeypatch.setattr(identity_settings, "fake_auth_alt_email", "dp@example.edu")
    monkeypatch.setattr(identity_settings, "fake_auth_alt_name", "Divya Petrova")
    text = client.get("/utilities/email-check/").text
    link = re.search(r'<a href="([^"]+)" data-switch-identity>Switch to Divya Petrova</a>', text)
    assert link, "no Switch to … in the account menu"
    assert "return_to=%2Futilities%2F" in link.group(1)
    assert "email-check" not in link.group(1)
