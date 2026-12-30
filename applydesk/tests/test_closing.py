"""Home's *Close exercise* card and the Lobby's archive preview (segment
AD3, rung 4): what each says, and that nothing on them can be sent yet."""

from __future__ import annotations

import re

import pytest
from fastapi.testclient import TestClient

from applydesk import closing, locks, sample_data
from applydesk.tests._host import host_with

PUBLISHED = "wa9juxbc2t"


def _get(path: str = "") -> str:
    reply = TestClient(host_with(("applydesk",))[0]).get(f"/applydesk/operator/exercises{path}")
    assert reply.status_code == 200
    return reply.text


def _section(body: str) -> str:
    found = re.search(r'<section class="card" id="closing".*?</section>', body, re.S)
    assert found
    return found.group(0)


def _live(html: str) -> list[str]:
    """The controls that are not disabled."""
    return [t for t in re.findall(r"<(?:button|input|textarea)[^>]*>", html) if "disabled" not in t]


def test_the_card_names_what_is_outstanding() -> None:
    e = sample_data.exercise(PUBLISHED)
    assert e
    card = closing.of(e, locks.stage_rows(e))
    assert card and card.outstanding
    html = _section(_get(f"/{PUBLISHED}"))
    assert all(w.replace("'", "&#39;") in html for w in card.outstanding)
    assert not _live(html) and "<form" not in html


def test_a_completed_exercise_has_nothing_outstanding(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(locks, "stage_status", lambda e, st, now=None: "Completed")
    html = _section(_get(f"/{PUBLISHED}"))
    assert "Every stage is completed." in html and "Still outstanding" not in html


def test_a_draft_has_no_card(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(locks, "is_draft", lambda e: True)
    assert 'id="closing"' not in _get(f"/{PUBLISHED}")


def test_the_archive_preview_is_inert() -> None:
    body = _get()
    found = re.search(r"<details[^>]*data-lb-archive-preview.*?</details>", body, re.S)
    assert found and not _live(found.group(0))
