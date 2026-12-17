"""Switching between two fake accounts on a local run (segment AD2X):
`SWITCH_PATH` sets or clears `FAKE_AS_COOKIE`, `current_identity` honors
it only while `switch_allowed` holds, and the account menu offers
*Switch to …* (`fake_switches`), one per other account (segment 21G)."""

from __future__ import annotations

import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient

from cordware.identity import (
    FAKE_AS_COOKIE,
    SWITCH_PATH,
    alternates,
    current_identity,
    fake_switches,
    switch_allowed,
)
from cordware.main import AppEntry, create_app
from cordware.settings import identity_settings


def whoami_factory() -> FastAPI:
    app = FastAPI()

    @app.get("/")
    def root(request: Request) -> dict[str, object]:
        signed_in = current_identity(request)
        switches = fake_switches(request)
        return {
            "email": signed_in.email if signed_in else None,
            "super_admin": signed_in.is_super_admin if signed_in else None,
            "switches": [{"label": s.label, "href": s.href} for s in switches],
        }

    return app


def _client() -> TestClient:
    entry = AppEntry(path="/one", factory=f"{__name__}:whoami_factory", logger="stub")
    return TestClient(create_app(apps=("one",), registry={"one": entry}))


@pytest.fixture
def local(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(identity_settings, "app_env", "local")
    monkeypatch.setattr(identity_settings, "allow_fake_auth", True)
    monkeypatch.setattr(identity_settings, "fake_auth_email", "operator@example.edu")
    monkeypatch.setattr(identity_settings, "fake_auth_name", "Local Operator")
    monkeypatch.setattr(identity_settings, "fake_auth_alt_email", "divya.petrova@example.edu")
    monkeypatch.setattr(identity_settings, "fake_auth_alt_name", "Divya Petrova")
    monkeypatch.setattr(
        identity_settings,
        "fake_auth_more",
        "aisha.bello@example.edu=Aisha Bello; priya.rao@example.edu=Priya Rao",
    )
    monkeypatch.setattr(identity_settings, "super_admin_emails", [])


@pytest.mark.usefixtures("local")
def test_switching_flips_the_signed_in_account_and_back() -> None:
    client = _client()
    first = client.get("/one/").json()
    assert first["email"] == "operator@example.edu" and first["super_admin"] is True
    labels = [s["label"] for s in first["switches"]]
    assert labels == ["Switch to Divya Petrova", "Switch to Aisha Bello", "Switch to Priya Rao"]
    to_divya = first["switches"][0]["href"]
    assert to_divya.startswith(f"{SWITCH_PATH}?to=divya.petrova%40example.edu&return_to=%2Fone%2F")

    moved = client.get(to_divya, follow_redirects=False)
    assert moved.status_code == 303 and moved.headers["location"] == "/one/"
    second = client.get("/one/").json()
    assert second["email"] == "divya.petrova@example.edu"
    assert second["super_admin"] is False  # never the super-admin
    assert [s["label"] for s in second["switches"]] == [
        "Switch to Local Operator",
        "Switch to Aisha Bello",
        "Switch to Priya Rao",
    ]

    client.get(second["switches"][2]["href"], follow_redirects=False)
    third = client.get("/one/").json()
    assert third["email"] == "priya.rao@example.edu" and third["super_admin"] is False

    client.get(third["switches"][0]["href"], follow_redirects=False)
    assert client.get("/one/").json()["email"] == "operator@example.edu"


@pytest.mark.usefixtures("local")
def test_an_unknown_address_signs_back_in_as_the_main_account() -> None:
    client = _client()
    client.get(SWITCH_PATH, params={"to": "aisha.bello@example.edu"}, follow_redirects=False)
    assert client.get("/one/").json()["email"] == "aisha.bello@example.edu"
    client.get(SWITCH_PATH, params={"to": "stranger@example.edu"}, follow_redirects=False)
    assert client.get("/one/").json()["email"] == "operator@example.edu"


@pytest.mark.usefixtures("local")
def test_a_legacy_alt_cookie_is_the_first_account() -> None:
    client = _client()
    client.cookies.set(FAKE_AS_COOKIE, "alt")
    assert client.get("/one/").json()["email"] == "divya.petrova@example.edu"


@pytest.mark.usefixtures("local")
@pytest.mark.parametrize("target", ["//evil.example", "https://evil.example/", "/\\evil"])
def test_the_switch_never_returns_off_the_host(target: str) -> None:
    moved = _client().get(
        SWITCH_PATH, params={"to": "alt", "return_to": target}, follow_redirects=False
    )
    assert moved.headers["location"] == "/"


@pytest.mark.usefixtures("local")
def test_no_second_account_means_no_switch(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(identity_settings, "fake_auth_alt_email", "")
    monkeypatch.setattr(identity_settings, "fake_auth_more", "")
    client = _client()
    assert client.get("/one/").json()["switches"] == []
    assert client.get(SWITCH_PATH, follow_redirects=False).status_code == 404


@pytest.mark.usefixtures("local")
def test_outside_local_the_cookie_is_ignored(monkeypatch: pytest.MonkeyPatch) -> None:
    client = _client()
    client.cookies.set(FAKE_AS_COOKIE, "alt")
    assert client.get("/one/").json()["email"] == "divya.petrova@example.edu"
    monkeypatch.setattr(identity_settings, "app_env", "production")
    assert not switch_allowed()
    seen = client.get("/one/").json()
    assert seen["email"] == "operator@example.edu" and seen["switches"] == []
    assert client.get(SWITCH_PATH, follow_redirects=False).status_code == 404


@pytest.mark.usefixtures("local")
def test_fake_auth_off_offers_no_switch(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(identity_settings, "allow_fake_auth", False)
    client = _client()
    client.cookies.set(FAKE_AS_COOKIE, "alt")
    assert client.get(SWITCH_PATH, follow_redirects=False).status_code == 404
    assert client.get("/one/").json()["email"] is None


@pytest.mark.usefixtures("local")
def test_easy_auth_headers_win_over_the_cookie() -> None:
    client = _client()
    client.cookies.set(FAKE_AS_COOKIE, "alt")
    seen = client.get(
        "/one/",
        headers={
            "X-MS-CLIENT-PRINCIPAL-NAME": "ada@example.edu",
            "X-MS-CLIENT-PRINCIPAL-ID": "ada-oid",
            "X-MS-CLIENT-PRINCIPAL-IDP": "aad",
        },
    ).json()
    assert seen["email"] == "ada@example.edu" and seen["switches"] == []


@pytest.mark.usefixtures("local")
def test_the_second_account_is_never_the_super_admin(monkeypatch: pytest.MonkeyPatch) -> None:
    """Codex on #4278: an address on the super-admin list is never a
    switch target, so no application reading super-admin by email grants
    it; the other accounts stay (segment 21G)."""
    from cordware.identity import is_super_admin_email

    monkeypatch.setattr(identity_settings, "super_admin_emails", ["divya.petrova@example.edu"])
    assert is_super_admin_email("divya.petrova@example.edu")
    assert "divya.petrova@example.edu" not in [a.email for a in alternates()]
    client = _client()
    client.cookies.set(FAKE_AS_COOKIE, "divya.petrova@example.edu")
    seen = client.get("/one/").json()
    assert seen["email"] == "operator@example.edu"
    assert "Switch to Divya Petrova" not in [s["label"] for s in seen["switches"]]
    monkeypatch.setattr(identity_settings, "fake_auth_more", "")
    assert not switch_allowed()


@pytest.mark.usefixtures("local")
def test_the_same_address_twice_is_no_switch(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(identity_settings, "fake_auth_alt_email", "Operator@Example.edu")
    monkeypatch.setattr(identity_settings, "fake_auth_more", "OPERATOR@example.edu=Again")
    assert not switch_allowed()


@pytest.mark.usefixtures("local")
def test_each_address_is_listed_once(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        identity_settings,
        "fake_auth_more",
        "priya.rao@example.edu=Priya Rao; Divya.Petrova@example.edu=Again; broken",
    )
    assert [a.email for a in alternates()] == ["divya.petrova@example.edu", "priya.rao@example.edu"]


@pytest.mark.usefixtures("local")
def test_the_landing_page_offers_every_switch() -> None:
    """The landing page's account menu offers *Switch to …* too (author,
    2026-12-17, reversing 2026-12-07; segment 21G)."""
    page = TestClient(create_app(apps=())).get("/").text
    assert page.count("data-switch-identity") == 3
    assert "Switch to Priya Rao" in page


@pytest.mark.usefixtures("local")
def test_the_second_account_has_its_directory_id(monkeypatch: pytest.MonkeyPatch) -> None:
    """Codex on #4278: a blank ID is derived from the address as the local
    directory derives each account's, so both bind one person."""
    import uuid

    from cordware.identity import (
        alternate_identity,
    )

    monkeypatch.setattr(identity_settings, "fake_auth_alt_principal_id", "")
    found = alternate_identity(identity_settings)
    assert found is not None
    assert found.principal_id == str(
        uuid.uuid5(uuid.NAMESPACE_URL, "mailto:divya.petrova@example.edu")
    )
