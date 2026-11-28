"""*Recheck the directory* in a real Chromium (segment AD2Y rung 5): on
Invitees it binds a pending person the directory finds, their address
becoming a pill; on Panels it asks after a save and says what it found."""

from __future__ import annotations

from playwright.sync_api import Page, expect

from applydesk import db, invitees, people
from applydesk.tests.test_process_browser import ORIGIN
from applydesk.tests.test_process_browser import page as page  # the fixture, re-exported

MODEL = "wa9juxbc2t"
FOUND = "arun.kumar@example.edu"  # in the fake directory


def test_recheck_on_invitees_makes_a_found_address_a_pill(page: Page) -> None:
    session = db.new_session()
    try:
        person = people.pending(session, FOUND, None)
        invitees.add(session, MODEL, person, "csv", None)
        session.commit()
    finally:
        session.close()
    page.goto(f"{ORIGIN}/applydesk/operator/exercises/{MODEL}/invitees")
    addr = page.locator(".pl-addr", has_text=FOUND)
    assert addr.get_attribute("data-verified") is None
    page.locator("[data-cand-recheck]").click()
    expect(page.locator("[data-cand-said]")).to_contain_text("Rechecked. Directory: 1 found")
    expect(page.locator(".pl-addr[data-verified]", has_text=FOUND)).to_be_visible()


def test_recheck_on_panels_waits_for_a_save_then_says_what_it_found(page: Page) -> None:
    page.goto(f"{ORIGIN}/applydesk/operator/exercises/{MODEL}/panels")
    zoe = page.locator("[data-pn-row]").first
    zoe.locator("[data-pn-select]").check()
    zoe.locator('[data-pn="note"]').fill("Chair")
    zoe.locator('[data-pn-act="save"]').click()
    page.locator("[data-pn-recheck]").click()
    assert page.locator("[data-pn-said]").inner_text() == "Save first, then recheck."
    page.goto(f"{ORIGIN}/applydesk/operator/exercises/{MODEL}/panels")  # changes dropped
    with page.expect_navigation():
        page.locator("[data-pn-recheck]").click()
    expect(page.locator("[data-pn-said]")).to_have_text("Everyone here is already verified.")
