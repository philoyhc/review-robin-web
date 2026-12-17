"""The account menu's fuller set (AD1U Item 6), after Review Robin's:
*Settings* (an operator's), *Admin*, *Guide* and *About* with the version
stamp, each carrying the page it was opened from and none offered on its
own page; and the three pages behind them, each with *Back to …*."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from applydesk.tests._host import host_with
from applydesk.tests.test_evaluator_access import PRIYA, _as

pytestmark = pytest.mark.usefixtures("applydesk_db")


def _operator() -> TestClient:
    return TestClient(host_with(("applydesk",))[0], follow_redirects=False)


def _menu(page: str) -> str:
    return page.split('aria-label="Account"')[1].split("</nav>")[0]


def test_an_operator_s_menu_offers_settings_admin_guide_and_about_in_order() -> None:
    page = _operator().get("/applydesk/operator/exercises").text
    menu = _menu(page)
    order = [menu.index(f"data-{k}-entry") for k in ("settings", "admin", "guide", "about")]
    assert order == sorted(order)
    back = "?return_to=/operator/exercises"
    for path in ("/operator/settings", "/admin/operators", "/guide", "/about"):
        assert f'href="/applydesk{path}{back}"' in menu
    assert "version dev" in menu  # an operator sees the stamp


def test_a_participant_s_menu_has_no_settings_and_no_stamp(monkeypatch: pytest.MonkeyPatch) -> None:
    client = _as(monkeypatch, PRIYA)
    menu = _menu(client.get("/applydesk/me").text)
    assert "data-settings-entry" not in menu and "data-admin-entry" not in menu
    assert "data-guide-entry" in menu and "data-about-entry" in menu
    assert "version" not in menu
    assert client.get("/applydesk/operator/settings").status_code == 404


def test_each_page_goes_back_where_it_was_opened_and_hides_its_own_item(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("APP_VERSION", "2026-12-16 15:20 UTC 32c9440")
    monkeypatch.setenv("APPLYDESK_VERSION", "2026-12-17 09:00 UTC abc1234")  # its own wins
    client = _operator()
    about = client.get("/applydesk/about?return_to=/operator/exercises/wa9juxbc2t/process")
    assert about.status_code == 200
    assert 'href="/applydesk/operator/exercises/wa9juxbc2t/process" data-account-back' in about.text
    assert "Back to the exercise" in about.text
    assert "version 2026-12-17 09:00 UTC abc1234" in about.text
    assert "data-about-entry" not in _menu(about.text)
    for path, own in (("/guide", "guide"), ("/operator/settings", "settings")):
        page = client.get(f"/applydesk{path}?return_to=/admin/system").text
        assert "Back to Admin" in page and "Placeholder." in page
        assert f"data-{own}-entry" not in _menu(page)


@pytest.mark.parametrize(
    "asked", ["https://evil.example/", "/me/../../.auth/logout", "/operator/exercises?x=1", ""]
)
def test_a_return_to_off_apply_desk_s_pages_goes_to_the_lobby(asked: str) -> None:
    page = _operator().get("/applydesk/about", params={"return_to": asked}).text
    assert 'href="/applydesk/operator/exercises" data-account-back' in page
    assert "Back to Operator Lobby" in page


def test_the_menu_s_own_pages_go_back_to_one_another() -> None:
    """Codex on #4483: About opened from Guide goes back to Guide, and so on."""
    client = _operator()
    for came, label in (
        ("/guide", "Back to Guide"),
        ("/operator/settings", "Back to Settings"),
        ("/about", "Back to About"),
    ):
        page = client.get(
            "/applydesk/guide" if came == "/about" else "/applydesk/about",
            params={"return_to": came},
        ).text
        assert f'href="/applydesk{came}" data-account-back' in page and label in page


def test_the_archive_reads_back_to_the_operator_lobby() -> None:
    """The cold read: the exercise pattern matched ``archived`` first."""
    page = _operator().get("/applydesk/about?return_to=/operator/exercises/archived").text
    assert 'href="/applydesk/operator/exercises/archived" data-account-back' in page
    assert "Back to Operator Lobby" in page
