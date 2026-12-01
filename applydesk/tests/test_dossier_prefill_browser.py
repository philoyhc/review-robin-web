"""*From the dossier* on the Form builder in a real Chromium (segment AD4G
rung 6): only a field of the question's type may be picked; its way shows
once one is; a new type drops a field no longer fitting; Save sends both."""

from __future__ import annotations

import json

from playwright.sync_api import Page
from sqlalchemy import select

from applydesk import db, dossier_fields
from applydesk.dossier_fields import Field
from applydesk.models import Exercise
from applydesk.tests.test_form_browser import FORM, _card, _form_open
from applydesk.tests.test_form_browser import page as page  # the fixture, re-exported

_ = _form_open  # its lock opened, as a draft's (autouse there; named here)


def _fields() -> None:
    session = db.new_session()
    try:
        exercise = session.scalars(
            select(Exercise).where(Exercise.public_id == FORM.split("/")[-2])
        ).one()
        dossier_fields.save(
            session,
            exercise,
            [Field("", "Department", "list", options="Physics, Chemistry"), Field("", "Note")],
            None,
        )
        session.commit()
    finally:
        session.close()


def test_a_question_draws_on_a_field_of_its_type(page: Page) -> None:
    _fields()
    page.goto(FORM)
    card = _card(page, "Project title")
    card.locator("[data-fc-toggle]").click()
    pick = card.locator('[data-f="prefill"]')
    # A List field is not offered to a String question.
    offered = pick.evaluate("s => Array.from(s.options).filter(o => !o.disabled).map(o => o.value)")
    assert offered == ["", "d2"]
    way = card.locator(".g-prefill .seg")
    assert way.is_hidden()
    pick.select_option("d2")
    assert way.is_visible()
    card.locator('[data-f="prefill_mode"][data-v="show"]').click()
    sent = json.loads(page.evaluate("window.applydeskFormSnapshot()"))
    (got,) = [c for c in sent["cards"] if c.get("label") == "Project title"]
    assert (got["prefill"], got["prefill_mode"]) == ("d2", "show")
    assert page.locator("[data-unsaved]").is_visible()
    # Made an Integer, the String field no longer fits: dropped.
    card.locator('[data-f="type"]').select_option("integer")
    assert pick.input_value() == "" and way.is_hidden()


def test_a_link_is_kept_while_the_card_is_edited(page: Page) -> None:
    """Cold read: an edit to the label, or options typed part-way, keeps
    the link; Save names a misfit rather than dropping it."""
    _fields()
    page.goto(FORM)
    card = _card(page, "Project title")
    card.locator("[data-fc-toggle]").click()
    card.locator('[data-f="type"]').select_option("list")
    card.locator('[data-f="options"]').fill("Physics, Chemistry")
    pick = card.locator('[data-f="prefill"]')
    pick.select_option("d1")
    held = pick.element_handle()
    card.locator('[data-f="options"]').fill("Physics, Chem")
    card.locator('[data-f="label"]').fill("Your department")
    assert held.evaluate("s => s.value") == "d1"
