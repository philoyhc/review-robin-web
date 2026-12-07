"""The index's cards (segment U7 rungs 3 and 4): six tools in the approved
mock-up's order, four across, the Calibrator's Open inert, rendered from
`utilityapps/tools.py` for the super-admin and none for anyone else."""

from __future__ import annotations

import re

import pytest
from fastapi.testclient import TestClient

from cordware.settings import identity_settings
from utilityapps.tests._host import host_with

ORDER = [
    "Email Address Checker",
    "Calibrator",
    "Mail proof of concept",
    "Photo proof of concept",
    "Interop proof of concept",
    "Telegram egress probe",
]


def _index() -> str:
    return TestClient(host_with(("utilities",))[0]).get("/utilities/").text


def test_six_cards_in_the_mock_ups_order() -> None:
    assert re.findall(r"<h2>([^<]+)</h2>", _index()) == ORDER


def test_each_built_tool_opens_its_page() -> None:
    hrefs = re.findall(r'<a class="open" href="([^"]+)"', _index())
    assert hrefs == [
        "/utilities/email-check/",
        "/utilities/mail-poc/",
        "/utilities/photo-poc/",
        "/utilities/interop-poc/",
        "/utilities/diagnostics/telegram-egress",
    ]


def test_the_calibrator_is_coming_and_its_open_is_inert() -> None:
    text = _index()
    card = text[text.index("<h2>Calibrator</h2>") :]
    card = card[: card.index("</li>")]
    assert '<span class="kind coming">Coming</span>' in card
    assert '<span class="open" aria-disabled="true">Open</span>' in card
    assert "href=" not in card


def test_the_index_is_wide_and_four_across() -> None:
    text = _index()
    assert '<main class="wide">' in text
    assert "grid-template-columns: repeat(4, minmax(0, 1fr))" in text


def test_the_cards_render_from_the_tool_list() -> None:
    from utilityapps.tools import TOOLS

    assert [t.name for t in TOOLS] == ORDER
    assert [t.name for t in TOOLS if t.coming] == ["Calibrator"]


def test_someone_without_access_sees_the_bar_and_no_tools(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(identity_settings, "fake_auth_super_admin", False)
    page = TestClient(host_with(("utilities",))[0]).get("/utilities/")
    assert page.status_code == 200
    assert '<header class="topbar">' in page.text
    assert "No tools have been given to you yet." in page.text
    assert 'class="tool"' not in page.text
    assert 'class="open"' not in page.text


def test_nobody_signed_in_gets_a_401(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(identity_settings, "allow_fake_auth", False)
    assert TestClient(host_with(("utilities",))[0]).get("/utilities/").status_code == 401
