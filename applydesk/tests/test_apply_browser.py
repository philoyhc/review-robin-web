"""The applicant's form in a real Chromium (the author's check, segment
AD4C, 2026-11-29): Select people picked from its suggestions becomes a
pill that posts its address; Clear takes a choose-one back; a long
answer's box grows with its text and has no resize handle."""

from __future__ import annotations

from playwright.sync_api import Page, expect
from sqlalchemy import select

from applydesk import db, local_seed, submissions
from applydesk.models import Application
from applydesk.tests.test_process_browser import ORIGIN
from applydesk.tests.test_process_browser import page as page  # the fixture, re-exported


def _open_form() -> str:
    return next(m for m in local_seed.seed_local() if m.name == local_seed.OPEN_FORM).public_id


def _row(app_id: str) -> Application:
    session = db.new_session()
    try:
        return session.scalars(select(Application).where(Application.public_id == app_id)).one()
    finally:
        session.close()


def test_people_pills_clear_and_a_growing_box(page: Page) -> None:
    exercise = _open_form()
    page.goto(f"{ORIGIN}/applydesk/me/exercises/{exercise}")
    with page.expect_navigation():
        page.locator("[data-ap-start] button").click()
    # The harness follows the redirect itself: the form names the draft.
    action = page.locator("[data-ap-form]").get_attribute("action")
    assert action is not None
    app_id = action.rsplit("/", 1)[-1]
    # A choose-one ticked, then cleared.
    area = page.locator("[data-ap-q] fieldset").first
    area.locator("input[type=radio]").first.check()
    expect(page.locator("[data-ap-none]")).to_have_count(0)  # swapped for Clear
    area.locator("[data-ap-clear]").click()
    expect(area.locator("input[type=radio]:checked")).to_have_count(0)
    # The summary box grows with its text, and cannot be resized.
    box = page.locator("textarea[data-ap-grow]").first
    assert box.evaluate("b => getComputedStyle(b).resize") == "none"
    before = box.bounding_box()
    box.fill("A line.\n" * 12)
    after = box.bounding_box()
    assert before is not None and after is not None and after["height"] > before["height"]
    # A mentor picked from the panel's members becomes a pill.
    session = db.new_session()
    try:
        row = session.scalars(select(Application).where(Application.public_id == app_id)).one()
        pool = next(c.pool for c in submissions.cards(session, row) if c.label == "Mentor")
    finally:
        session.close()
    members = submissions.pool_members(exercise, pool)
    assert members
    name, email = members[0]
    tokens = page.locator("[data-ap-tokens]")
    tokens.locator(".token-input").fill(email)
    expect(tokens.locator(".token")).to_have_count(1)
    expect(tokens.locator(".token")).to_contain_text(name)
    with page.expect_navigation():
        page.locator('button[value="save"]').click()
    expect(page.locator("[data-ap-said]")).to_have_text("Draft saved.")
    answers = _row(app_id).answers or {}
    assert email in [v for vs in answers.values() if isinstance(vs, list) for v in vs]
    # Reopened, the saved mentor is a pill again; without script it would be
    # the box's editable text (Codex on #4302).
    expect(page.locator("[data-ap-tokens] .token")).to_have_count(1)
    expect(page.locator("[data-ap-tokens] .token-input")).to_have_value("")
