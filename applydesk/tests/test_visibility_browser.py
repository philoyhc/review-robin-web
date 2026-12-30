"""Segment AD2V rung 4: the Visibility page in a real Chromium. A tick
marks the page unsaved and clears the item's *Seen by no one* flag; an
outcome view on *Continue* turns its cells off; a ceiling turns off the
cells it bars; *Save* keeps the grid. Skips without a Chromium build, as
`test_form_browser.py`'s."""

from __future__ import annotations

import pytest
from playwright.sync_api import Page, expect

from applydesk import local_seed, visibility, visibility_grid
from applydesk.tests.test_form_browser import ORIGIN
from applydesk.tests.test_form_browser import page as page  # the fixture, re-exported
from cordware.settings import identity_settings

pytestmark = pytest.mark.usefixtures("applydesk_db")

EX = "wa9juxbc2t"
URL = f"{ORIGIN}/applydesk/operator/exercises/{EX}/visibility"


def test_ticks_modes_and_save(page: Page) -> None:
    grid = visibility_grid.grid(EX)
    views = visibility.of(EX)
    outcome = next(v for v in grid.views if v.outcome and v.audience == visibility.CANDIDATES)
    unseen = next(
        it
        for g in grid.groups
        for it in g.items
        if visibility_grid.unseen(views, it, grid.views) and visibility_grid.applies(it, outcome)
    )
    page.goto(URL)
    row = page.locator(f'tr[data-vis-item="{unseen.key}"]')
    cell = row.locator(f'[data-vis-cell][data-view="{outcome.key}"]')
    # Continue (the default) names nothing of its own: the cell is off.
    expect(cell).to_be_disabled()
    page.locator(f'[data-vis-mode="{outcome.key}"]').select_option("add")
    expect(cell).to_be_enabled()
    expect(row.locator("[data-vis-unseen]")).to_be_visible()
    cell.check()
    expect(row.locator("[data-vis-unseen]")).to_be_hidden()
    expect(page.locator("[data-unsaved]")).to_be_visible()
    page.get_by_role("button", name="Save").click()
    expect(page.locator("[data-fb-said]")).to_have_text("Saved.")
    expect(page.locator("[data-unsaved]")).to_be_hidden()
    saved = visibility.of(EX)
    assert unseen.key in saved.view(outcome.key) and saved.mode(outcome.key) == "add"


def test_a_ceiling_turns_off_the_cells_it_bars(page: Page) -> None:
    grid = visibility_grid.grid(EX)
    gate = next(v for v in grid.views if not v.outcome)
    q = next(it for it in grid.groups[0].items if it.ceilinged)
    page.goto(URL)
    row = page.locator(f'tr[data-vis-item="{q.key}"]')
    cell = row.locator(f'[data-vis-cell][data-view="{gate.key}"]')
    expect(cell).to_be_enabled()
    row.locator("[data-vis-ceiling]").select_option("evaluators")
    expect(cell).to_be_disabled()
    expect(cell).not_to_be_checked()


def test_a_field_showing_a_kept_back_answer_warns(page: Page) -> None:
    """A question kept from evaluators, its field shown to them (author,
    2026-12-30): the field's row says so, and the page still saves."""
    made = local_seed.later_form(local_seed._client(), local_seed.owner(), identity_settings)
    items = {
        (g.title, it.label): it.key
        for g in visibility_grid.grid(made.public_id).groups
        for it in g.items
    }
    question, field = items["Form", "Residence"], items["Dossier fields", "Residence"]
    page.goto(f"{ORIGIN}/applydesk/operator/exercises/{made.public_id}/visibility")
    chip = page.locator(f'tr[data-vis-item="{field}"] [data-vis-past="{question}"]')
    page.locator(f'tr[data-vis-item="{field}"] [data-vis-cell]:enabled').first.check()
    expect(chip).to_be_hidden()
    ceiling = page.locator(f'[data-vis-ceiling="{question}"]')
    ceiling.select_option("evaluators")
    expect(chip).to_have_text("Shows the answer to Residence, set Never to evaluators")
    expect(chip).to_be_visible()
    expect(chip).to_have_css("white-space", "normal")  # a long title wraps
    page.get_by_role("button", name="Save").click()
    expect(page.locator("[data-fb-said]")).to_have_text("Saved.")
    page.reload()
    expect(chip).to_be_visible()
    ceiling.select_option("candidates")
    expect(chip).to_be_hidden()
