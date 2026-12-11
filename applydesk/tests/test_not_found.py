"""A page Apply Desk will not show (author, 2026-12-11): a browser gets a
*Not found* page in Apply Desk's chrome, linking back to its lobby; a
script's fetch keeps FastAPI's JSON."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from applydesk.tests._host import host_with

pytestmark = pytest.mark.usefixtures("applydesk_db")

PAGE = {"accept": "text/html,application/xhtml+xml"}


def _client() -> TestClient:
    return TestClient(host_with(("applydesk",))[0])


@pytest.mark.parametrize(
    ("path", "lobby"),
    [
        ("/applydesk/operator/exercises/zzzzzzzzzz", "/applydesk/operator/exercises"),
        ("/applydesk/me/exercises/zzzzzzzzzz", "/applydesk/me"),
    ],
)
def test_a_browser_gets_a_not_found_page(path: str, lobby: str) -> None:
    got = _client().get(path, headers=PAGE)
    assert got.status_code == 404
    assert got.headers["content-type"].startswith("text/html")
    assert "<h1>Not found</h1>" in got.text
    assert f'href="{lobby}"' in got.text


def test_a_fetch_keeps_the_json() -> None:
    got = _client().get("/applydesk/operator/exercises/zzzzzzzzzz")
    assert got.status_code == 404 and got.json() == {"detail": "Not Found"}
