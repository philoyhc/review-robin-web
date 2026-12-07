"""The index's cards (segment U7 rung 3, the scaffold): six tools in the
approved mock-up's order, four across, the Calibrator's Open inert."""

from __future__ import annotations

import re

from fastapi.testclient import TestClient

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
    assert 'aria-disabled="true"' in card
    assert "href=" not in card


def test_the_index_is_wide_and_four_across() -> None:
    text = _index()
    assert '<main class="wide">' in text
    assert "grid-template-columns: repeat(4, minmax(0, 1fr))" in text
