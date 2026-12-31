"""*Return to draft* on Dossiers in a real Chromium (segment AD4D rung 5):
a row's button asks, through its prompt, and returns the application,
which the page then shows as a draft. Without a Chromium build the test
skips, saying why; ``RRW_REQUIRE_BROWSER=1`` (set by CI) turns that skip
into a failure."""

from __future__ import annotations

from playwright.sync_api import Dialog, Page, expect
from sqlalchemy import select

from applydesk import db
from applydesk.models import Application
from applydesk.tests.test_form_browser import ORIGIN
from applydesk.tests.test_form_browser import page as page  # the fixture, re-exported
from applydesk.tests.test_return_to_draft import _submitted
from applydesk.tests.test_submissions import _applicant
from applydesk.tests.test_submissions import open_form as open_form  # the fixture
from applydesk.tests.test_version_warnings import Sent
from applydesk.tests.test_version_warnings import sent as sent  # the fixture
from applydesk.tests.test_version_warnings import session as session  # its session


def test_a_row_returns_its_application_to_draft(page: Page, open_form: str) -> None:
    session = db.new_session()
    try:
        app = _submitted(session, open_form, _applicant(session))
        name = app.public_id
    finally:
        session.close()
    page.goto(f"{ORIGIN}/applydesk/operator/exercises/{open_form}/dossiers")
    row = page.locator(f'tr[data-ap-app="{name}"]')
    asked: list[str] = []

    def answer(dialog: Dialog) -> None:
        asked.append(dialog.message)
        dialog.accept("Title to fix")

    page.on("dialog", answer)
    one = row.locator("[data-ap-redraft-one]")
    several = page.locator("[data-ap-redraft]")
    # Off until Unlock, as the table's other controls (author, 2026-12-31).
    expect(one).to_be_disabled()
    expect(several).to_be_disabled()
    page.locator("[data-ap-lock]").click()
    expect(one).to_be_enabled()
    expect(several).to_be_disabled()  # until a row is ticked
    row.locator("[data-ap-tick]").check()
    expect(several).to_be_enabled()
    # Changes not yet locked would go with the page, so it waits for them.
    row.locator("[data-ap-adm]").first.click()
    one.click()
    expect(page.locator("[data-ap-said]")).to_contain_text("or discard them, before returning")
    assert asked == []
    page.locator("[data-ap-undo]").click()
    with page.expect_navigation():
        one.click()
    assert "Return this application to draft?" in asked[0]
    assert page.locator(f'tr[data-ap-app="{name}"]').get_attribute("data-status") == "Draft"
    session = db.new_session()
    try:
        back = session.scalars(select(Application).where(Application.public_id == name)).one()
        assert back.state == "draft"
    finally:
        session.close()


def test_the_prompt_warns_of_a_gate_already_sent(page: Page, open_form: str, sent: Sent) -> None:
    """Segment AD3 rung 3 (R4)."""
    page.goto(f"{ORIGIN}/applydesk/operator/exercises/{open_form}/dossiers")
    asked: list[str] = []

    def refuse(dialog: Dialog) -> None:
        asked.append(dialog.message)
        dialog.dismiss()

    page.on("dialog", refuse)
    page.locator("[data-ap-lock]").click()
    page.locator(f'tr[data-ap-app="{sent.app.public_id}"] [data-ap-redraft-one]').click()
    assert "Warning: it is at Readers' rating, which has already been sent" in asked[0]
    page.locator("tr[data-row]:visible [data-ap-tick]").evaluate_all(
        "ticks => ticks.forEach(t => { if (!t.checked) t.click(); })"
    )
    page.locator("[data-ap-redraft]").click()
    assert "1 of them is at a gate that has already been sent" in asked[1]
