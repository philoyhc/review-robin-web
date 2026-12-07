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
        "/utilities/calibrator/",
        "/utilities/mail-poc/",
        "/utilities/photo-poc/",
        "/utilities/interop-poc/",
        "/utilities/diagnostics/telegram-egress",
    ]


def test_the_calibrator_is_marked_coming_while_it_is_built() -> None:
    """Segment U6 rung 4: the Calibrator opens (its scaffold), its chip
    still says Coming until the segment closes."""
    text = _index()
    card = text[text.index("<h2>Calibrator</h2>") :]
    card = card[: card.index("</li>")]
    assert '<span class="kind coming">Coming</span>' in card
    assert 'href="/utilities/calibrator/"' in card


def test_the_index_is_wide_and_four_across() -> None:
    text = _index()
    assert '<main class="wide">' in text
    assert "grid-template-columns: repeat(4, minmax(0, 1fr))" in text


def test_the_cards_render_from_the_tool_list() -> None:
    from utilityapps.tools import TOOLS

    assert [t.name for t in TOOLS] == ORDER
    assert [t.name for t in TOOLS if t.kind == "Coming"] == ["Calibrator"]


def test_someone_not_listed_gets_a_403(utility_db: None, monkeypatch: pytest.MonkeyPatch) -> None:
    """The author's Q2: the index is for those with access."""
    monkeypatch.setattr(identity_settings, "fake_auth_super_admin", False)
    page = TestClient(host_with(("utilities",))[0]).get("/utilities/")
    assert page.status_code == 403
    assert '<header class="topbar">' in page.text
    assert 'class="tool"' not in page.text


def test_nobody_signed_in_gets_a_401(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(identity_settings, "allow_fake_auth", False)
    assert TestClient(host_with(("utilities",))[0]).get("/utilities/").status_code == 401
