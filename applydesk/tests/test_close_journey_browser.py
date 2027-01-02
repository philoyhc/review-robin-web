"""From AD3's checklist, kept as a test (segment 24B): an applicant submits, the
operator closes the exercise, and the applicant can then read but not change
it, until it is reopened. In a real Chromium, each person through the account menu."""

from __future__ import annotations

from playwright.sync_api import Page, expect

from applydesk import local_seed
from applydesk.tests import _pages
from applydesk.tests.test_process_browser import ORIGIN
from applydesk.tests.test_process_browser import page as page  # the fixture, re-exported


def test_an_applicant_submits_and_reads_on_after_the_exercise_closes(page: Page) -> None:
    local_seed.seed_local()
    home = _pages.open_exercise(page, ORIGIN, local_seed.OPEN_FORM)
    mine = _pages.my_page(home)

    _pages.switch_to(page, "Priya Rao")
    page.goto(mine)
    page.get_by_role("button", name="Start an application").click()
    _pages.answer(page, "Project title").locator("input").first.fill("A reading room")
    _pages.answer(page, "Area").get_by_text("Community", exact=True).click()
    page.get_by_role("button", name="Submit", exact=True).click()
    expect(page.get_by_text("Submitted.")).to_be_visible()
    application = page.url.split("?")[0]
    withdraw = page.locator("[data-ap-withdraw] summary")
    expect(withdraw).to_be_visible()

    _pages.switch_to(page, "Local Operator")
    page.goto(home)
    _pages.close_exercise(page, "Kept from the checklist")
    _pages.open_tab(page, "Dossiers")
    expect(_pages.dossier(page, "Priya Rao")).to_have_count(1)
    expect(page.get_by_text("Exercise closed").first).to_be_visible()

    _pages.switch_to(page, "Priya Rao")
    page.goto(application)
    expect(page.get_by_text("A reading room")).to_be_visible()
    expect(page.get_by_text("your application can no longer be withdrawn")).to_be_visible()
    expect(withdraw).to_have_count(0)

    _pages.switch_to(page, "Local Operator")
    page.goto(home)
    with page.expect_navigation():
        page.get_by_role("button", name="Reopen exercise").click()
    _pages.switch_to(page, "Priya Rao")
    page.goto(application)
    expect(withdraw).to_be_visible()
