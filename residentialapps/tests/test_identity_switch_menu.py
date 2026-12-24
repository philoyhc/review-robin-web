"""Segment 21G: Residential's account menu offers *Switch to …* for each
other fake account on a local run, as every application's does."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from cordware.settings import identity_settings
from residentialapps.residentialops.main import create_app as ops_app


def test_the_menu_lists_every_other_account(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(identity_settings, "app_env", "local")
    monkeypatch.setattr(identity_settings, "allow_fake_auth", True)
    monkeypatch.setattr(identity_settings, "super_admin_emails", [])
    monkeypatch.setattr(identity_settings, "fake_auth_alt_email", "divya.petrova@example.edu")
    monkeypatch.setattr(identity_settings, "fake_auth_alt_name", "Divya Petrova")
    monkeypatch.setattr(identity_settings, "fake_auth_more", "priya.rao@example.edu=Priya Rao")
    page = TestClient(ops_app()).get("/").text
    assert page.count("data-switch-identity") == 2
    assert "data-switch-identity>Switch to Priya Rao</a>" in page


def test_no_switch_without_another_account(monkeypatch: pytest.MonkeyPatch) -> None:
    """The menu is there (the fake account is signed in), but with no
    other account configured it offers no switch."""
    monkeypatch.setattr(identity_settings, "app_env", "local")
    monkeypatch.setattr(identity_settings, "allow_fake_auth", True)
    monkeypatch.setattr(identity_settings, "fake_auth_alt_email", "")
    monkeypatch.setattr(identity_settings, "fake_auth_more", "")
    page = TestClient(ops_app()).get("/")
    assert page.status_code == 200 and ">Sign out</a>" in page.text
    assert "data-switch-identity" not in page.text


@pytest.mark.parametrize(
    ("factory", "key", "path"),
    [
        ("residentialops", "RESIDENTIALOPS", "/"),
        ("supportlogs", "SUPPORTLOGS", "/who-can-see-what"),
    ],
)
def test_about_is_the_last_entry_with_the_app_s_version(
    monkeypatch: pytest.MonkeyPatch, factory: str, key: str, path: str
) -> None:
    """Segment 21G: About last of the account menu's entries; its page
    shows the application's own version and hides its entry."""
    from residentialapps.supportlogs.main import create_app as logs_app

    monkeypatch.setattr(identity_settings, "app_env", "local")
    monkeypatch.setattr(identity_settings, "allow_fake_auth", True)
    app = ops_app() if factory == "residentialops" else logs_app()
    monkeypatch.setenv(f"{key}_VERSION", "2026-12-10 08:00 UTC 1234abc")
    client = TestClient(app)
    menu = client.get(path).text.split('aria-label="Account"', 1)[1].split("</nav>", 1)[0]
    labels = [chunk.split(">", 1)[1].split("<", 1)[0] for chunk in menu.split("<a href=")[1:]]
    # About, then only the switches and Sign out.
    after = labels[labels.index("About") + 1 :]
    assert after[-1] == "Sign out", labels
    assert all(label.startswith("Switch to ") for label in after[:-1]), labels
    about = client.get("/about?return_to=/who-can-see-what%3Fas%3DX").text
    assert "version 2026-12-10 08:00 UTC 1234abc" in about
    assert 'href="/who-can-see-what?as=X" data-account-back' in about
    assert 'href="/" data-account-back' in client.get("/about?return_to=//evil").text
    assert ">About</a>" not in about.split('aria-label="Account"', 1)[1].split("</nav>", 1)[0]


def test_about_keeps_the_viewer_s_own_bar() -> None:
    """Codex on #4486: About draws the bar of the viewer it was opened as,
    not the sample administrator's."""
    client = TestClient(ops_app())
    ra = client.get("/about").text  # the landing's default viewer, the sample RA
    assert "Sys admin" not in ra and "Rosters and setup" not in ra
    staff = client.get("/about?return_to=/%3Fas%3DSam%2520Lee").text
    assert "Rosters and setup" in staff


@pytest.mark.parametrize("factory", ["residentialops", "supportlogs"])
@pytest.mark.parametrize(
    "return_to",
    [
        "/.auth/logout?post_logout_redirect_uri=https://evil.example",
        "/x/../../.auth/logout",
        "/x/%2e%2e/%2E%2E/.auth/logout",
        "/.. ",
        "//evil.example",
        "/\\evil.example",
        "/\t/evil.example",
        "https://evil.example",
        "rosters/",
    ],
)
def test_about_goes_back_only_within_the_application(factory: str, return_to: str) -> None:
    """The host's sign-out address and anything a browser resolves off the
    mount give Home (findings 2026-12-23 RP1)."""
    from residentialapps.supportlogs.main import create_app as logs_app

    app = ops_app() if factory == "residentialops" else logs_app()
    page = TestClient(app).get("/about", params={"return_to": return_to})
    assert page.status_code == 200
    assert 'href="/" data-account-back' in page.text
