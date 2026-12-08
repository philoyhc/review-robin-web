"""Rung 5b in a real Chromium: Process saved without a gate set up in
Review Robin sends the discard of its empty draft (§6b) and says how it
went. Review Robin's handoff route is stubbed to its contract. Skips
without a Chromium build, as `test_form_browser.py`'s."""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient
from playwright.sync_api import Page, Route, expect

from applydesk.tests._host import host_with
from applydesk.tests.test_form_browser import ORIGIN
from applydesk.tests.test_form_browser import page as page  # the fixture, re-exported
from applydesk.tests.test_rr_discard import LOBBY, _made, _set_up

pytestmark = pytest.mark.usefixtures("applydesk_db")


def _remove_the_review_stage(page: Page, made: str) -> None:
    page.on("dialog", lambda d: d.accept())
    page.goto(f"{ORIGIN}{LOBBY}/{made}/process")
    gate = page.locator('.pc-item[data-item="gate"][data-key="g1"]')
    stage = gate.locator("xpath=ancestor::article[@data-kind='stage']")
    if stage.get_attribute("data-open") is None:
        stage.locator("[data-fc-toggle]").first.click()
    stage.locator('[data-pc="kind"]').select_option("")
    expect(gate).to_have_count(0)


@pytest.mark.parametrize(
    ("status", "answer", "said"),
    [
        (200, {"status": "discarded", "session_code": "x"}, "in Review Robin was discarded."),
        (409, {"error": "session_not_empty"}, "(session_not_empty): delete it in Review Robin."),
    ],
)
def test_saving_without_a_set_up_gate_discards_its_draft(
    page: Page, status: int, answer: dict[str, str], said: str
) -> None:
    client = TestClient(host_with(("applydesk",))[0], follow_redirects=False)
    made = _made(client)
    creating = _set_up(made)
    posted: list[dict[str, object]] = []

    def discard(route: Route) -> None:
        posted.append(json.loads(route.request.post_data or "{}"))
        route.fulfill(status=status, content_type="application/json", body=json.dumps(answer))

    page.context.route(f"{ORIGIN}/reviewrobin/operator/handoffs/{creating}/discard", discard)
    _remove_the_review_stage(page, made)
    with page.expect_event("load"):
        page.locator("[data-fb-save]").click()
    expect(page.locator("[data-fb-said]")).to_contain_text(said)
    assert len(posted) == 1
    assert posted[0]["operation"] == "reviewrobin.discard_draft_session"
