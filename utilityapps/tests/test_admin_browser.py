"""The Admin page in a real Chromium (segment U8 rung 4): a directory
pick and a pasted address become pills, *Add user* lists them and keeps
the one the directory does not know, a ticked box survives a reload, and
*Delete* asks in the row first. Served through a ``TestClient`` behind a
routed origin, as the mail proof of concept's browser test is. Without a
Chromium build the test skips, saying why; ``RRW_REQUIRE_BROWSER=1`` (set
by CI) turns that skip into a failure."""

from __future__ import annotations

import os
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from playwright.sync_api import Error, Page, Route, expect, sync_playwright

from utilityapps.tests._host import host_with

ORIGIN = "http://utilities.test"
PAGE = f"{ORIGIN}/utilities/admin"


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
        tab = browser.new_page(viewport={"width": 1200, "height": 900})
        errors: list[str] = []
        tab.on("pageerror", lambda exc: errors.append(str(exc)))
        tab.route(f"{ORIGIN}/**", serve)
        yield tab
        browser.close()
        assert errors == [], f"page errors: {errors}"


def test_add_tick_reload_and_delete(page: Page) -> None:
    page.goto(PAGE)
    add = page.locator("#add-go")
    expect(add).to_be_disabled()
    box = page.locator("#add-who")
    box.press_sequentially("jan")
    expect(page.locator("#add-list [role=option]")).to_have_text(
        ["Jane Tan <jane.tan@example.edu>"]
    )
    box.press("Enter")
    box.press_sequentially("arun.kumar@example.edu, nobody@example.edu,")
    # The pick is a pill (directory-confirmed); typed addresses are plain
    # entries until Add user finds them (author, 2026-12-07).
    expect(page.locator("#add-box .pill")).to_have_text(["Jane Tan <jane.tan@example.edu> ×"])
    expect(page.locator("#add-box .entry")).to_have_count(2)
    expect(add).to_be_enabled()
    add.click()
    expect(page.locator("#add-said")).to_have_text(
        "2 people added. nobody@example.edu: not found in the directory."
    )
    expect(page.locator("#add-box .pill")).to_have_count(0)
    expect(page.locator("#add-box .entry")).to_have_text(["nobody@example.edu ×"])  # refused, kept
    expect(page.locator("[data-user-count]")).to_have_text("2 users")
    expect(page.locator("#users-rows .u-name")).to_have_text(["Arun Kumar", "Jane Tan"])
    # The confirmed address sits under the name as a pill.
    expect(page.locator("#users-rows .email-pill")).to_have_text(
        ["arun.kumar@example.edu", "jane.tan@example.edu"]
    )

    jane = page.locator("#users-rows tr", has_text="Jane Tan")
    jane.locator('input[data-grant="email_check"]').check()
    expect(page.locator("#users-said")).to_have_text("Saved.")
    page.reload()
    jane = page.locator("#users-rows tr", has_text="Jane Tan")
    expect(jane.locator('input[data-grant="email_check"]')).to_be_checked()
    expect(jane.locator('input[data-grant="photo_poc"]')).not_to_be_checked()

    jane.locator("[data-delete]").click()
    expect(jane).to_contain_text("Delete Jane Tan?")
    # Delete stays last, Cancel to its left.
    expect(jane.locator(".u-del button")).to_have_text(["Cancel", "Delete"])
    jane.locator("[data-delete-no]").click()
    expect(jane.locator("[data-delete]")).to_be_visible()
    jane.locator("[data-delete]").click()
    jane.locator("[data-delete-yes]").click()
    expect(page.locator("#users-rows .u-name")).to_have_text(["Arun Kumar"])
    expect(page.locator("[data-user-count]")).to_have_text("1 user")


def test_a_pick_confirms_an_address_already_typed(page: Page) -> None:
    """office@example.edu is two accounts': typed, it is refused and stays;
    picking one of them from the search confirms that entry, which then
    adds (Codex on #4420)."""
    page.goto(PAGE)
    box = page.locator("#add-who")
    box.press_sequentially("office@example.edu,")
    page.locator("#add-go").click()
    expect(page.locator("#add-said")).to_contain_text("more than one account")
    expect(page.locator("#add-box .entry")).to_have_count(1)
    box.press_sequentially("office d")
    expect(page.locator("#add-list [role=option]")).to_have_text(
        ["Office Desk <office.desk@example.edu>"]
    )
    box.fill("")
    box.press_sequentially("wei")
    expect(page.locator("#add-list [role=option]")).to_have_text(
        ["Wei Ling Lim <office@example.edu>"]
    )
    box.press("Enter")
    expect(page.locator("#add-box .entry")).to_have_count(0)
    expect(page.locator("#add-box .pill")).to_have_text(["Wei Ling Lim <office@example.edu> ×"])
    page.locator("#add-go").click()
    expect(page.locator("#add-said")).to_have_text("1 person added.")
    expect(page.locator("#users-rows .u-name")).to_have_text(["Wei Ling Lim"])


def test_add_waits_for_a_save_in_flight(page: Page) -> None:
    """Add user never redraws the table over a save still on its way
    (Codex on #4420): with a tick's request held, Add says to wait."""
    page.goto(PAGE)
    box = page.locator("#add-who")
    box.press_sequentially("arun.kumar@example.edu,")
    page.locator("#add-go").click()
    expect(page.locator("#users-rows .u-name")).to_have_text(["Arun Kumar"])
    held: list[Route] = []
    page.route("**/grants/**", lambda route: held.append(route))
    page.locator('#users-rows input[data-grant="email_check"]').check()
    for _ in range(100):  # the tick's request reaches the route
        if held:
            break
        page.wait_for_timeout(20)
    assert len(held) == 1
    box.press_sequentially("jane.tan@example.edu,")
    page.locator("#add-go").click()
    expect(page.locator("#add-said")).to_have_text(
        "Wait for the table's changes to save, then add."
    )
    page.unroute("**/grants/**")
    held[0].fallback()
    expect(page.locator("#users-said")).to_have_text("Saved.")
    page.locator("#add-go").click()
    expect(page.locator("#add-said")).to_have_text("1 person added.")
    expect(page.locator("#users-rows .u-name")).to_have_text(["Arun Kumar", "Jane Tan"])
    arun = page.locator("#users-rows tr", has_text="Arun Kumar")
    expect(arun.locator('input[data-grant="email_check"]')).to_be_checked()


def test_one_addition_at_a_time(page: Page) -> None:
    """While an addition is in flight, editing the box keeps Add off, so a
    second one cannot race it (Codex on #4420)."""
    page.goto(PAGE)
    held: list[Route] = []
    page.route("**/admin/users", lambda route: held.append(route))
    box = page.locator("#add-who")
    box.press_sequentially("arun.kumar@example.edu,")
    page.locator("#add-go").click()
    for _ in range(100):
        if held:
            break
        page.wait_for_timeout(20)
    assert len(held) == 1
    box.press_sequentially("jane.tan@example.edu,")
    expect(page.locator("#add-go")).to_be_disabled()
    page.unroute("**/admin/users")
    held[0].fallback()
    expect(page.locator("#add-said")).to_have_text("1 person added.")
    expect(page.locator("#add-go")).to_be_enabled()
    page.locator("#add-go").click()
    expect(page.locator("#users-rows .u-name")).to_have_text(["Arun Kumar", "Jane Tan"])
