"""The Dossier fields sub-card in a real Chromium (segment AD4G rung 4): a
field added, its type's own boxes shown, saved with Process and drawn
again with its key. Without a Chromium build the test skips, saying why;
``RRW_REQUIRE_BROWSER=1`` (set by CI) turns that skip into a failure."""

from __future__ import annotations

from playwright.sync_api import Page
from sqlalchemy import select, update

from applydesk import db, dossier_fields, local_seed
from applydesk.models import Exercise
from applydesk.models import Stage as StageRow
from applydesk.tests.test_form_browser import ORIGIN
from applydesk.tests.test_form_browser import page as page  # the fixture, re-exported


def _draft_create_dossiers() -> str:
    made = next(m for m in local_seed.seed_local() if m.name == local_seed.CREATE_DOSSIERS)
    session = db.new_session()
    try:
        ex = session.scalars(select(Exercise).where(Exercise.public_id == made.public_id)).one()
        session.execute(
            update(StageRow)
            .where(StageRow.exercise_id == ex.id, StageRow.kind == "candidates")
            .values(status="draft")
        )
        session.commit()
    finally:
        session.close()
    return made.public_id


def test_a_field_is_added_and_saved_with_process(page: Page) -> None:
    public_id = _draft_create_dossiers()
    page.goto(f"{ORIGIN}/applydesk/operator/exercises/{public_id}/process")
    card = page.locator("#pc-cards > .pc").first
    if card.get_attribute("data-open") is None:
        card.locator("[data-fc-toggle]").click()
    sub = card.locator('[data-gsec="dfields"]')
    sub.locator("> summary").click()
    sub.locator('[data-df-act="add"]').click()
    row = sub.locator("[data-df]").last
    row.locator('[data-df-q="label"]').fill("Department")
    row.locator('[data-df-q="type"]').select_option("list")
    assert row.locator('[data-df-g="list"]').is_visible()
    assert row.locator('[data-df-g="number"]').is_hidden()
    row.locator('[data-df-q="options"]').fill("Physics, Chemistry")
    row.locator('[data-df-q="required"]').check()
    assert row.locator("[data-df-sum]").text_content() == "List · Required"
    assert sub.locator("[data-gsec-sum]").text_content() == "Department"
    assert page.locator("[data-unsaved]").is_visible()
    with page.expect_navigation():
        page.locator("[data-fb-save]").click()
    assert [(f.key, f.label, f.type) for f in dossier_fields.of(public_id)] == [
        ("d1", "Department", "list")
    ]
    assert page.locator('#pc-cards [data-df="d1"]').count() == 1


def test_reverting_create_dossiers_opens_its_fields(page: Page) -> None:
    """Codex on #4336: the fields follow their stage on the page, fixed
    while it is published and open once it is reverted to draft; the save
    that reverts it may change them."""
    from applydesk.tests.test_process_browser import _revert

    public_id = _draft_create_dossiers()
    session = db.new_session()
    try:
        ex = session.scalars(select(Exercise).where(Exercise.public_id == public_id)).one()
        dossier_fields.save(session, ex, [dossier_fields.Field("", "Department")], None)
        session.execute(
            update(StageRow)
            .where(StageRow.exercise_id == ex.id, StageRow.kind == "candidates")
            .values(status="published")
        )
        session.commit()
    finally:
        session.close()
    page.goto(f"{ORIGIN}/applydesk/operator/exercises/{public_id}/process")
    card = page.locator("#pc-cards > .pc").first
    add = card.locator('[data-df-act="add"]')
    fixed = card.locator("[data-df-ed]").first
    assert add.is_disabled() and fixed.evaluate("e => e.disabled")
    _revert(card)
    assert add.is_enabled() and not fixed.evaluate("e => e.disabled")
    sub = card.locator('[data-gsec="dfields"]')
    if sub.get_attribute("open") is None:
        sub.locator("> summary").click()
    sub.locator('[data-df="d1"] [data-df-q="label"]').fill("School")
    # A field added after the revert is open too (Codex on #4336).
    add.click()
    added = sub.locator("[data-df]").last
    assert not added.locator("[data-df-ed]").evaluate("e => e.disabled")
    added.locator('[data-df-q="label"]').fill("Year")
    with page.expect_navigation():
        page.locator("[data-fb-save]").click()
    assert [f.label for f in dossier_fields.of(public_id)] == ["School", "Year"]


def test_the_rule_editor_offers_a_field_made_choose_one(page: Page) -> None:
    """Codex on #4338: a field made choose-one on the page is offered to a
    rule's form-answer condition at once, without a save and reload."""
    from applydesk.tests.test_new_exercise import _client, _create, _post_process, _stage
    from applydesk.tests.test_process_browser import _item

    client = _client()
    made = _create(client)
    area = {
        "key": "",
        "label": "Area",
        "type": "list",
        "options": "Ions, Optics",
        "exclusive": False,
    }
    outcome = {
        "key": "o1",
        "label": "Ionic",
        "due": "",
        "values": ["Yes", "No"],
        "weights": {},
        "rule": None,
        "applicants_email": False,
        "evaluators_email": False,
    }
    sent = {
        "stages": [_stage("People", candidates=True), _stage("Award", outcome=outcome)],
        "dossier_fields": [area],
    }
    assert _post_process(client, made, sent).status_code == 200
    page.goto(f"{ORIGIN}/applydesk/operator/exercises/{made}/process")
    card = page.locator("#pc-cards > .pc").first
    if card.get_attribute("data-open") is None:
        card.locator("[data-fc-toggle]").click()
    sub = card.locator('[data-gsec="dfields"]')
    sub.locator("> summary").click()
    sub.locator('[data-df="d1"] [data-df-q="exclusive"]').check()
    o1 = _item(page, "o1")
    o1.locator('[data-pc-act="rule"]').click()
    if not o1.locator(".pc-cond").count():
        o1.locator('[data-rule-part="add"]').first.click()
    o1.locator(".pc-cond select").first.select_option("form")
    question = o1.locator('.pc-cond select[aria-label^="Question"]')
    assert "d1" in question.evaluate("e => [...e.options].map(o => o.value)")
    answer = o1.locator('.pc-cond select[aria-label^="Answer"]')
    assert answer.evaluate("e => [...e.options].map(o => o.value)") == ["Ions", "Optics"]
