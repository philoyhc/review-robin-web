"""The mail proof of concept's addressee box in a real Chromium (segment
U5, rung 5): directory matches as one types, a pick and a typed address
becoming pills, a pasted list, the limit of ten, and *Schedule* queuing
what the box holds. Requests go through a ``TestClient`` behind a routed
origin, as the photo proof of concept's browser test does. Without a
Chromium build the test skips, saying why; ``RRW_REQUIRE_BROWSER=1`` (set
by CI) turns that skip into a failure."""

from __future__ import annotations

import os
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from playwright.sync_api import Error, Page, Route, expect, sync_playwright
from sqlalchemy import select

from utilityapps import db
from utilityapps.models import MailPocSend
from utilityapps.tests._host import host_with

ORIGIN = "http://utilities.test"
PAGE = f"{ORIGIN}/utilities/mail-poc/"


@pytest.fixture
def client(utility_db: None) -> TestClient:
    return TestClient(host_with(("utilities",))[0])


@pytest.fixture
def page(client: TestClient) -> Iterator[Page]:
    def serve(route: Route) -> None:
        request = route.request
        response = client.request(
            request.method,
            request.url.removeprefix(ORIGIN),
            content=request.post_data_buffer,
            headers=request.headers,
        )
        route.fulfill(
            status=response.status_code, body=response.content, headers=dict(response.headers)
        )

    with sync_playwright() as playwright:
        try:
            browser = playwright.chromium.launch()
        except Error as exc:
            reason = f"Chromium could not launch: {exc.message.splitlines()[0]}"
            if os.environ.get("RRW_REQUIRE_BROWSER") == "1":
                pytest.fail(f"{reason}, and RRW_REQUIRE_BROWSER=1", pytrace=False)
            pytest.skip(reason)
        tab = browser.new_page(viewport={"width": 1000, "height": 900})
        errors: list[str] = []
        tab.on("pageerror", lambda exc: errors.append(str(exc)))
        tab.route(f"{ORIGIN}/**", serve)
        yield tab
        browser.close()
        assert errors == [], f"page errors: {errors}"


def _pills(page: Page) -> list[str]:
    return page.locator("#mail-to .pill").evaluate_all(
        "pills => pills.map(p => p.getAttribute('data-address'))"
    )


def test_a_pick_and_a_typed_address_become_pills_and_are_queued(page: Page) -> None:
    page.goto(PAGE)
    box = page.locator("#mail-to-input")
    box.press_sequentially("jan")
    option = page.locator("#mail-to-list [role=option]")
    expect(option).to_have_text(["Jane Tan <jane.tan@example.edu>"])
    box.press("Enter")
    assert _pills(page) == ["jane.tan@example.edu"]
    expect(page.locator("#mail-to .pill").first).to_contain_text("Jane Tan <jane.tan@example.edu>")
    box.press_sequentially("someone@nus.edu.sg,")
    assert _pills(page) == ["jane.tan@example.edu", "someone@nus.edu.sg"]
    page.locator("#mail-to .pill-x").first.click()
    assert _pills(page) == ["someone@nus.edu.sg"]

    page.fill("#mail-subject", "Hello")
    page.fill("#mail-body", "Body")
    page.click("#mail-schedule")
    expect(page.locator("#mail-said")).to_have_text("Queued 1 send.")
    session = db.new_session()
    try:
        (row,) = session.scalars(select(MailPocSend)).all()
    finally:
        session.close()
    assert row.to_addresses == "someone@nus.edu.sg"


def test_typing_over_shown_matches_drops_them(page: Page) -> None:
    """Enter during the pause after an edit takes the typed address, not a
    match shown for the earlier text (Codex on #4371)."""
    page.goto(PAGE)
    box = page.locator("#mail-to-input")
    box.press_sequentially("jan")
    expect(page.locator("#mail-to-list [role=option]")).to_have_count(1)
    box.fill("arun.kumar@example.edu")
    expect(page.locator("#mail-to-list")).to_be_hidden()
    box.press("Enter")
    assert _pills(page) == ["arun.kumar@example.edu"]


def test_a_pasted_list_and_the_limit_of_ten(page: Page) -> None:
    page.goto(PAGE)
    box = page.locator("#mail-to-input")
    box.fill(", ".join(f"p{i}@example.edu" for i in range(11)))
    box.dispatch_event("paste")
    expect(page.locator("#mail-to .pill")).to_have_count(10)
    expect(page.locator("#mail-said")).to_have_text("At most 10 addressees.")
    assert box.input_value() == "p10@example.edu"


def test_a_typed_non_address_stays_in_the_box(page: Page) -> None:
    page.goto(PAGE)
    box = page.locator("#mail-to-input")
    box.fill("not an address")
    box.press("Enter")
    assert _pills(page) == []
    expect(page.locator("#mail-said")).to_have_text("“not an address” is not an email address.")


def test_schedule_queues_nothing_while_a_rejected_entry_is_in_the_box(page: Page) -> None:
    page.goto(PAGE)
    box = page.locator("#mail-to-input")
    box.press_sequentially("ada@example.edu,")
    box.fill("alice@example")
    page.fill("#mail-subject", "Hello")
    page.fill("#mail-body", "Body")
    page.click("#mail-schedule")
    expect(page.locator("#mail-said")).to_have_text("“alice@example” is not an email address.")
    assert box.input_value() == "alice@example"
    session = db.new_session()
    try:
        assert session.scalars(select(MailPocSend)).all() == []
    finally:
        session.close()


def test_enter_on_a_typed_address_cancels_the_pending_search(page: Page) -> None:
    page.goto(PAGE)
    box = page.locator("#mail-to-input")
    box.press_sequentially("jane.tan@example.edu")
    box.press("Enter")
    page.wait_for_timeout(600)  # past the search's pause and its answer
    expect(page.locator("#mail-to-list")).to_be_hidden()
    assert _pills(page) == ["jane.tan@example.edu"]


def test_the_token_and_scope_checks_show_their_answers(page: Page) -> None:
    page.goto(PAGE)
    page.click("#mail-token")
    expect(page.locator("#mail-token-said")).to_have_text("The token allows Mail.Send.")
    expect(page.locator('[data-claim="credential"]')).to_have_text("Fake (local)")
    expect(page.locator('[data-claim="roles"]')).to_have_text("Mail.Send")
    page.click("#mail-scope")
    expect(page.locator("#mail-scope-said")).to_contain_text("Refused, as it should be")
