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


def test_the_account_menu_offers_switch_to(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Every menu offers *Switch to …* on a local run (author, 2026-12-17,
    reversing 2026-12-07; segment 21G)."""
    monkeypatch.setattr(identity_settings, "fake_auth_alt_email", "dp@example.edu")
    monkeypatch.setattr(identity_settings, "fake_auth_alt_name", "Dee Pee")
    monkeypatch.setattr(identity_settings, "fake_auth_more", "")
    text = client.get("/utilities/email-check/").text
    assert "data-switch-identity>Switch to Dee Pee</a>" in text
    assert "/.cordware/switch-identity?to=dp%40example.edu" in text


def test_about_shows_utilities_own_version(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Segment 21G: About in the menu, last of the entries; its page
    shows `UTILITIES_VERSION`, goes back where it was opened, and hides
    its own entry."""
    monkeypatch.setenv("APP_VERSION", "2026-12-17 09:00 UTC abc1234")
    monkeypatch.setenv("UTILITIES_VERSION", "2026-12-10 08:00 UTC 1234abc")
    page = client.get("/utilities/email-check/").text
    menu = page.split('aria-label="Account"', 1)[1]
    assert menu.index("data-admin-entry") < menu.index("data-about-entry")
    assert menu.index("data-about-entry") < menu.index("data-switch-identity")
    assert 'href="/utilities/about?return_to=/email-check/" data-about-entry' in menu
    about = client.get("/utilities/about?return_to=/email-check/").text
    assert "version 2026-12-10 08:00 UTC 1234abc" in about
    assert 'href="/utilities/email-check/" data-account-back' in about
    assert "data-about-entry" not in about
    assert (
        'href="/utilities/" data-account-back'
        in client.get("/utilities/about?return_to=//evil.example").text
    )


@pytest.mark.parametrize(
    "back",
    [
        "/.auth/logout?post_logout_redirect_uri=/",
        "/././applydesk/",
        "/../applydesk/",
        "/%2E%2e/applydesk/",
        "/.. ",
        "/\\evil.example",
        "/x\\..\\..\\applydesk/",
        "/.\t./applydesk/",
        "email-check/",
    ],
)
def test_about_never_goes_back_off_the_mount(client: TestClient, back: str) -> None:
    about = client.get("/utilities/about", params={"return_to": back}).text
    assert 'href="/utilities/" data-account-back' in about


def test_about_goes_back_with_its_query(client: TestClient) -> None:
    about = client.get("/utilities/about", params={"return_to": "/calibrator/?sample=1"}).text
    assert 'href="/utilities/calibrator/?sample=1" data-account-back' in about


def test_about_from_a_posted_result_goes_back_to_the_tool(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Codex on #4486: a page a form posted records its tool's own page as
    About's way back, never the POST-only path. The probe's own wait page
    stands in for a result, so nothing reaches Telegram."""
    from types import SimpleNamespace

    from utilityapps.diagnostics import routes

    monkeypatch.setattr(routes, "gate", SimpleNamespace(wait_left=lambda _now: 30))
    page = client.post("/utilities/diagnostics/telegram-egress/run").text
    assert 'about?return_to=/diagnostics/telegram-egress"' in page
