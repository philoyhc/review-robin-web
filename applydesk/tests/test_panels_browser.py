"""The Panels page in a real Chromium (segment AD1F, rung 4e): one table,
a column per panel. Rows and panels are added, ticked, copied, retired
and removed, each email checked, a CSV in and out; Form and Process link
to a chosen panel. Skips without a Chromium build, as
`test_form_browser.py`'s."""

from __future__ import annotations

import pytest
from playwright.sync_api import Locator, Page, expect

from applydesk import locks
from applydesk.tests import _sample_directory
from applydesk.tests.test_form_browser import ORIGIN
from applydesk.tests.test_form_browser import page as page  # the fixture, re-exported
from cordware.graph import DirectoryUser


@pytest.fixture(autouse=True)
def _form_open(monkeypatch: pytest.MonkeyPatch) -> None:
    """These tests edit the form: its lock (segment AD1K) is opened, as a
    draft exercise's would be; the lock has tests of its own."""
    monkeypatch.setattr(locks, "form_lock", lambda e: locks.OPEN)


@pytest.fixture(autouse=True)
def _directory_is_the_sample_institution(monkeypatch: pytest.MonkeyPatch) -> None:
    """Segment AD2Y: Panels asks the directory; here it is the sample
    institution (`_sample_directory`)."""
    _sample_directory.use(monkeypatch)


PANELS = f"{ORIGIN}/applydesk/operator/exercises/r6tm4kq9wz/panels"
BLIND = f"{ORIGIN}/applydesk/operator/exercises/k7mfr3pq8z/panels"


def _row(page: Page, email: str) -> Locator:
    return page.locator("[data-pn-row]").filter(
        has=page.locator(f'[data-pn="email"][value="{email}"]')
    )


def _manage(page: Page) -> None:
    """Opens Manage panels, where the panels' own controls and the CSV are
    (author, 2026-11-14: as Review Robin's Unlock)."""
    page.locator('[data-pn-act="manage"]').click()


def _settled(page: Page) -> None:
    """Waits for the page's directory asks (segment AD2Y) to come back."""
    page.wait_for_function("() => !window.applydeskPanelsBusy")


def _count(page: Page, key: str) -> str:
    return page.locator(f'th[data-panel="{key}"] [data-pn-count]').inner_text()


def test_ticks_rows_and_their_checks(page: Page) -> None:
    page.goto(PANELS)
    _manage(page)
    people = page.locator("[data-pn-people]")
    assert people.inner_text() == "8"
    zoe = _row(page, "zoe.tan@example.edu")
    # Ruling 22: a row is inert until selected, its ticks too.
    tick = zoe.locator('input[data-pn-panel="panel-b"]')
    assert tick.is_disabled() and not zoe.locator('[data-pn="name"]').is_visible()
    # Unselected, the email is text, as Review Robin's rosters show it.
    assert not zoe.locator("[data-pn-pill]").is_visible()
    assert zoe.locator('[data-pn-view="email"]').inner_text() == "zoe.tan@example.edu"
    zoe.locator('[data-pn-view="name"]').click()  # only its tick selects it, as RRW's
    assert zoe.get_attribute("data-sel") is None
    zoe.locator("[data-pn-select]").check()
    assert zoe.get_attribute("data-sel") == "" and zoe.locator('[data-pn="name"]').is_visible()
    tick.check()
    assert _count(page, "panel-b") == "2 people"
    assert page.locator('li[data-panel="panel-b"] [data-pn-count]').inner_text() == "2 people"
    # Unticked without ✓, the row is put back as it was.
    zoe.locator("[data-pn-select]").uncheck()
    assert tick.is_disabled() and not tick.is_checked()
    assert _count(page, "panel-b") == "1 person"
    assert "changes not saved, so undone" in page.locator("[data-pn-said]").inner_text()
    # ✓ keeps them.
    zoe.locator("[data-pn-select]").check()
    tick.check()
    zoe.locator('[data-pn-act="save"]').click()
    assert zoe.get_attribute("data-sel") is None
    assert tick.is_disabled() and tick.is_checked()
    assert page.locator("[data-pn-said]").inner_text() == "Zoe Tan kept on this page."
    # An email not in the directory, and a repeated one, are named, on the
    # row and in the card; one found is a pill and names a blank row.
    page.locator('[data-pn-act="add"]').click()
    new = page.locator("[data-pn-row]").first
    assert new.get_attribute("data-sel") == ""
    assert new.locator('[data-pn="name"]').evaluate("e => e === document.activeElement")
    new.locator('[data-pn="name"]').fill("Kim Lee")
    entry = new.locator("[data-pn-entry]")
    entry.fill("kim")
    entry.press("Enter")
    _settled(page)
    assert new.locator("[data-pn-why]").inner_text() == "Not found in the directory."
    entry.fill("ZOE.TAN@example.edu")
    entry.press("Enter")
    _settled(page)
    assert new.locator("[data-pn-pill]").inner_text().startswith("zoe.tan@example.edu")
    assert new.locator("[data-pn-why]").inner_text() == "Listed more than once."
    issues = page.locator("[data-pn-issues]").inner_text()
    assert "Kim Lee: listed more than once." in issues
    new.locator('[data-pn-act="unverify"]').click()
    assert entry.input_value() == "zoe.tan@example.edu"
    # Put back to be changed, it is still the person it was.
    assert new.locator("[data-pn-why]").inner_text() == "Listed more than once."
    new.locator('[data-pn="name"]').fill("")
    entry.fill("Daniel Koh")
    entry.press("Enter")
    _settled(page)
    assert new.locator('[data-pn="name"]').input_value() == "Daniel Koh"
    assert not page.locator("[data-pn-issues]").is_visible()
    assert people.inner_text() == "9"
    # Removing the last member of a panel in use is named: the form's
    # *Preferred evaluator* reads the pool.
    for email in ("hana.ito@example.edu", "omar.aziz@example.edu", "ruth.kahn@example.edu"):
        row = _row(page, email)
        row.locator("[data-pn-select]").check()
        row.locator('[data-pn-act="remove"]').click()
    issues = page.locator("[data-pn-issues]").inner_text()
    assert "Evaluator pool is in use with nobody on it." in issues


def test_panels_are_made_copied_and_retired_only_unused(page: Page) -> None:
    page.goto(PANELS)
    _manage(page)
    # A panel in use may not be retired (the form's *Preferred evaluator*
    # reads the pool); one nothing uses may.
    assert page.locator('li[data-panel="pool"] [data-pn-act="retire"]').is_disabled()
    assert page.locator('li[data-panel="panel-a"] [data-pn-act="retire"]').is_enabled()
    name = page.locator("[data-pn-newname]")
    name.fill("panel a")
    page.locator('[data-pn-act="create"]').click()
    _settled(page)
    assert page.locator("[data-pn-newerr]").inner_text() == "A panel is already called panel a."
    name.fill("Panel C")
    name.press("Enter")
    _settled(page)
    heads = page.locator("th[data-panel] [data-pn-name]").all_inner_texts()
    assert heads[-1] == "Panel C" and _count(page, "made-1") == "0 people"
    sara = _row(page, "sara.ng@example.edu")
    assert sara.locator('input[data-pn-panel="made-1"]').is_disabled()
    sara.locator("[data-pn-select]").check()
    sara.locator('input[data-pn-panel="made-1"]').check()
    sara.locator('[data-pn-act="save"]').click()
    # Added from an existing panel, it has its people; unused, it may be retired.
    name.fill("Interview reserve")
    page.locator("[data-pn-from]").select_option("interviewers")
    page.locator('[data-pn-act="create"]').click()
    _settled(page)
    assert (
        page.locator('th[data-panel="made-2"] [data-pn-name]').inner_text() == "Interview reserve"
    )
    assert _count(page, "made-2") == "2 people"
    assert page.locator("[data-pn-said]").inner_text() == (
        "Interview reserve added, with the people of Interviewers."
        " Save keeps it; Cancel takes it back."
    )
    page.locator('li[data-panel="made-2"] [data-pn-act="retire"]').click()
    assert page.locator('th[data-panel="made-2"]').count() == 0
    assert page.locator('input[data-pn-panel="made-2"]').count() == 0
    assert page.locator('[data-pn-from] option[value="made-2"]').count() == 0
    assert page.locator("[data-pn-chips] [data-panel]").count() == 5
    # A person added after a panel was made gets its box.
    page.locator('[data-pn-act="add"]').click()
    assert page.locator("[data-pn-row]").first.locator('input[data-pn-panel="made-1"]').count() == 1


def test_a_panel_nothing_uses_retires(page: Page) -> None:
    """Retire waits for Save (author, 2026-11-14): the column stays, struck,
    until Save retires it, and Cancel keeps it."""
    page.goto(BLIND)
    _manage(page)
    heads = page.locator("th[data-panel] [data-pn-name]")
    retire = page.locator('li[data-panel="interviewers"] [data-pn-act="retire"]')
    save = page.locator('[data-pn-act="save-names"]')
    retire.click()
    assert heads.all_inner_texts() == ["Panel A", "Interviewers"]
    assert "pn-retiring" in (
        page.locator('th[data-panel="interviewers"]').get_attribute("class") or ""
    )
    assert page.locator('li[data-panel="interviewers"] [data-pn-unsaved]').inner_text() == (
        "Retired: not saved yet"
    )
    assert retire.is_disabled() and save.is_enabled()
    said = page.locator("[data-pn-said]")
    assert said.inner_text() == "Interviewers to be retired. Save retires it; Cancel keeps it."
    page.locator('[data-pn-act="cancel-names"]').click()
    assert heads.all_inner_texts() == ["Panel A", "Interviewers"]
    assert "pn-retiring" not in (
        page.locator('th[data-panel="interviewers"]').get_attribute("class") or ""
    )
    assert retire.is_enabled() and save.is_disabled()
    assert page.locator("[data-pn-unsaved]").count() == 0
    # Close, confirmed, keeps it too.
    retire.click()
    page.once("dialog", lambda d: d.accept())
    page.locator('[data-pn-act="close"]').click()
    assert heads.all_inner_texts() == ["Panel A", "Interviewers"]
    _manage(page)
    assert retire.is_enabled()
    # Saved, it goes first, so another panel may take its name in the same Save.
    retire.click()
    page.locator('li[data-panel="panel-a"] [data-pn-rename]').fill("Interviewers")
    save.click()
    assert heads.all_inner_texts() == ["Interviewers"]
    assert said.inner_text() == "Interviewers retired. Panel A is now Interviewers."
    assert page.locator('[data-pn-show][data-panel="interviewers"]').count() == 0
    assert page.locator("col.pn-w-panel").count() == 1


def test_the_filter_matches_a_panel_s_name(page: Page) -> None:
    page.goto(PANELS)
    search = page.locator("[data-pn-search]")
    search.fill("interviewers")
    shown = page.locator("[data-pn-row]:visible")
    assert shown.count() == 2
    for i in range(2):
        assert shown.nth(i).locator('input[data-pn-panel="interviewers"]').is_checked()


def test_show_columns_hides_and_shows_a_panel(page: Page) -> None:
    """As Review Robin's rosters (author, 2026-11-14): a chip per panel."""
    page.goto(PANELS)
    chip = page.locator('[data-pn-show][data-panel="panel-b"]')
    assert chip.get_attribute("aria-pressed") == "true"
    head = page.locator('th[data-panel="panel-b"]')
    cell = page.locator("[data-pn-row]").first.locator('input[data-pn-panel="panel-b"]')
    n = page.locator("col.pn-w-panel").count()
    chip.click()
    assert chip.get_attribute("aria-pressed") == "false"
    assert not head.is_visible() and not cell.is_visible()
    assert page.locator("col.pn-w-panel").count() == n - 1
    # A row added while it is hidden has its cell hidden too.
    page.locator('[data-pn-act="add"]').click()
    assert (
        not page.locator("[data-pn-row]")
        .first.locator('input[data-pn-panel="panel-b"]')
        .is_visible()
    )
    page.locator("[data-pn-row]").first.locator("[data-pn-select]").uncheck()
    # A panel added later gets a chip, and its name follows a rename.
    _manage(page)
    page.locator("[data-pn-newname]").fill("Panel C")
    page.locator('[data-pn-act="create"]').click()
    _settled(page)
    made = page.locator('[data-pn-show][data-panel="made-1"]')
    assert made.inner_text() == "Panel C"
    page.locator('li[data-panel="made-1"] [data-pn-rename]').fill("Panel D")
    page.locator('[data-pn-act="save-names"]').click()
    assert made.inner_text() == "Panel D"
    chip.click()
    assert head.is_visible() and cell.is_visible()
    assert page.locator("col.pn-w-panel").count() == n + 1


def test_a_csv_goes_out_and_comes_in(page: Page) -> None:
    page.goto(PANELS)
    csv = page.evaluate("window.applydeskPanelsCsv()")
    lines = csv.split("\r\n")
    assert lines[0] == "Name,Email,Note,Panel A,Panel B,Evaluator pool,Interviewers"
    assert lines[1] == "Zoe Tan,zoe.tan@example.edu,,x,,,"
    assert lines[4] == "Dr Hana Ito,hana.ito@example.edu,Life Sciences,,,x,"
    page.evaluate(
        """window.applydeskPanelsImport(
          "email,NAME,Panel B,Board\\r\\n" +
          "daniel.koh@example.edu,Dan Koh,yes,x\\r\\n" +
          "zoe.tan@example.edu,Zoe again,,\\r\\n" +
          "kim.lee@example.edu,Kim Lee,,\\r\\n" +
          "not-an-email,Nobody,,\\r\\n")"""
    )
    _settled(page)
    # Segment AD2Y: asked of the directory first; one not found is added,
    # unverified, as Review Robin's rosters keep it.
    expect(page.locator("[data-pn-said]")).to_have_text(
        "2 people added. Already listed, not added: zoe.tan@example.edu. "
        "Not an email, not added: not-an-email. "
        "Not found in the directory, added unverified: kim.lee@example.edu. "
        "No panel called: Board."
    )
    kim = page.locator("[data-pn-row]").last
    assert kim.locator(".pn-email-cell").get_attribute("data-verified") is None
    # Kept unverified, the row may be opened and kept again unchanged; only
    # a new or changed address must be found.
    kim.locator("[data-pn-select]").check()
    # Opened, its address is in the editor to check or correct (Codex on #4288).
    assert kim.locator("[data-pn-entry]").input_value() == "kim.lee@example.edu"
    kim.locator('[data-pn-act="save"]').click()
    assert page.locator("[data-pn-said]").inner_text() == "Kim Lee: nothing changed."
    dan = page.locator("[data-pn-row]").nth(-2)  # added by the script, unselected
    assert dan.get_attribute("data-sel") is None
    assert dan.locator('[data-pn-view="name"]').inner_text() == "Dan Koh"
    assert dan.locator('input[data-pn-panel="panel-b"]').is_checked()
    assert _count(page, "panel-b") == "2 people"


def test_form_and_process_link_to_the_chosen_panel(page: Page) -> None:
    page.goto(f"{ORIGIN}/applydesk/operator/exercises/r6tm4kq9wz/form")
    card = page.locator(
        ".fc", has=page.locator('[data-sum="label"]:text-is("Preferred evaluator")')
    )
    card.locator("[data-fc-toggle]").click()
    link = card.locator("[data-pick-edit]")
    assert link.is_visible() and link.inner_text() == "Edit on Panels →"
    assert (link.get_attribute("href") or "").endswith("/r6tm4kq9wz/panels#panel-pool")
    card.locator('[data-f="pool"]').select_option("institution")
    assert not link.is_visible()
    card.locator('[data-f="pool"]').select_option("panel-b")
    assert (link.get_attribute("href") or "").endswith("#panel-panel-b")
    page.goto(f"{ORIGIN}/applydesk/operator/exercises/c4xh2ndv6s/process")
    gate = page.locator('.pc-item[data-item="gate"]')
    page.locator("#pc-cards > .pc").nth(1).locator("[data-fc-toggle]").first.click()
    assert not gate.locator("[data-pick-edit]").is_visible()  # no panel yet


# --- 4d-4e cold read ---
def test_a_form_type_change_hides_the_edit_link(page: Page) -> None:
    page.goto(f"{ORIGIN}/applydesk/operator/exercises/r6tm4kq9wz/form")
    card = page.locator(
        ".fc", has=page.locator('[data-sum="label"]:text-is("Preferred evaluator")')
    )
    card.locator("[data-fc-toggle]").click()
    link = card.locator("[data-pick-edit]")
    assert link.is_visible()
    card.locator('[data-f="type"]').select_option("string")
    card.locator('[data-f="type"]').select_option("people")
    assert not link.is_visible()


def test_a_panel_made_in_place_has_no_edit_link_yet(page: Page) -> None:
    page.goto(f"{ORIGIN}/applydesk/operator/exercises/c4xh2ndv6s/process")
    page.locator("#pc-cards > .pc").nth(1).locator("[data-fc-toggle]").first.click()
    gate = page.locator('.pc-item[data-item="gate"]')
    gate.locator('details[data-gsec="evaluators"] > summary').click()  # shut on load (ruling 28)
    gate.locator('[data-ps-act="add"]').click()
    link = gate.locator("[data-pick-edit]")
    gate.locator("[data-pc-panel]").select_option("__new")
    gate.locator('[data-np="name"]').fill("Interview panel")
    gate.locator('[data-np="members"]').fill("daniel.koh@example.edu")
    gate.get_by_role("button", name="+Panel").click()
    assert not link.is_visible()  # made here: not on Panels until saving


def test_csv_guards_formulas_and_refuses_an_open_quote(page: Page) -> None:
    page.goto(PANELS)
    page.locator('[data-pn-act="add"]').click()
    row = page.locator("[data-pn-row]").first
    row.locator('[data-pn="name"]').fill("=SUM(A1)")
    row.locator("[data-pn-entry]").fill("mei.chen@example.edu")
    row.locator("[data-pn-entry]").press("Enter")
    _settled(page)
    assert "'=SUM(A1),mei.chen@example.edu," in page.evaluate("window.applydeskPanelsCsv()")
    page.evaluate(
        """window.applydeskPanelsImport('email,name\\r\\nob@x.edu,O"Brien\\r\\nk@x.edu,K\\r\\n')"""
    )
    said = page.locator("[data-pn-said]").inner_text()
    assert said == "A quote mark is not closed, so the file cannot be read: nothing imported."


def test_focus_stays_on_the_page_after_retire_and_the_last_remove(page: Page) -> None:
    page.goto(BLIND)
    page.on("dialog", lambda d: d.accept())  # × on an opened gate's member asks (AD-07)
    _manage(page)
    page.locator('li[data-panel="interviewers"] [data-pn-act="retire"]').click()
    assert page.evaluate("document.activeElement.matches('[data-pn-newname]')")
    for _ in range(3):
        first = page.locator("[data-pn-row]").first
        first.locator("[data-pn-select]").check()
        first.locator('[data-pn-act="remove"]').click()
    assert page.evaluate("document.activeElement.dataset.pnAct") == "add"
    # The roster emptied, its panels kept: the empty state says so (AD-79).
    assert page.locator("[data-pn-empty] h2").inner_text() == "No one on a panel yet"


def test_a_panel_may_not_take_a_csv_column_s_name(page: Page) -> None:
    """Codex on #3882: a panel called Email would read the Email column
    as its own on import."""
    page.goto(PANELS)
    _manage(page)
    page.locator("[data-pn-newname]").fill("email")
    page.locator('[data-pn-act="create"]').click()
    _settled(page)
    err = page.locator("[data-pn-newerr]").inner_text()
    assert err == "email names a CSV column: choose another name."
    # Nor may one made in place, on Form.
    page.goto(f"{ORIGIN}/applydesk/operator/exercises/r6tm4kq9wz/form")
    card = page.locator(
        ".fc", has=page.locator('[data-sum="label"]:text-is("Preferred evaluator")')
    )
    card.locator("[data-fc-toggle]").click()
    card.locator('[data-f="pool"]').select_option("__new")
    box = card.locator("[data-newpanel]")
    box.locator('[data-np="name"]').fill("Note")
    box.locator('[data-np="members"]').fill("daniel.koh@example.edu")
    box.get_by_role("button", name="+Panel").click()
    assert box.locator("[data-np-err]").inner_text() == (
        "Note names a column of the Panels CSV: choose another name."
    )


def test_a_guarded_csv_reads_back_the_same(page: Page) -> None:
    """Codex on #3882: a panel named -External exports as '-External;
    the import undoes the guard, so its memberships come back."""
    page.goto(PANELS)
    _manage(page)
    page.locator("[data-pn-newname]").fill("-External")
    page.locator('[data-pn-act="create"]').click()
    _settled(page)
    zoe = _row(page, "zoe.tan@example.edu")
    zoe.locator("[data-pn-select]").check()
    zoe.locator('input[data-pn-panel="made-1"]').check()
    zoe.locator('[data-pn="note"]').fill("=chair")
    csv = page.evaluate("window.applydeskPanelsCsv()")
    assert "'-External" in csv and "'=chair" in csv
    zoe.locator('[data-pn-act="remove"]').click()
    page.evaluate("(t) => window.applydeskPanelsImport(t)", csv)
    _settled(page)
    expect(page.locator("[data-pn-said]")).to_contain_text("1 person added.")
    back = page.locator("[data-pn-row]").last
    assert back.locator('input[data-pn-panel="made-1"]').is_checked()
    assert back.locator('[data-pn-view="note"]').inner_text() == "=chair"


def test_select_all_turns_every_row_live_and_back(page: Page) -> None:
    """Ruling 22: several rows may be selected at once; unselected, every
    box is inert again and shows what it holds."""
    page.goto(PANELS)
    every = page.locator("[data-pn-select-all]")
    every.check()
    ticks = page.locator("input[data-pn-panel]")
    assert all(not ticks.nth(i).is_disabled() for i in range(ticks.count()))
    zoe = _row(page, "zoe.tan@example.edu")
    zoe.locator('[data-pn="note"]').fill("Chair")
    zoe.locator('[data-pn="note"]').press("Enter")  # Enter is the row's ✓
    _settled(page)
    assert zoe.get_attribute("data-sel") is None
    assert every.evaluate("e => e.indeterminate")
    every.check()  # a click on a part-ticked box selects every row
    assert zoe.get_attribute("data-sel") == ""
    every.uncheck()
    assert all(ticks.nth(i).is_disabled() for i in range(ticks.count()))
    assert zoe.locator('[data-pn-view="note"]').inner_text() == "Chair"


def test_an_email_put_back_and_left_keeps_its_pill(page: Page) -> None:
    """Cold read on rung 6a: x then unselecting, with nothing typed, must
    not leave a directory email marked not found."""
    page.goto(PANELS)
    zoe = _row(page, "zoe.tan@example.edu")
    zoe.locator("[data-pn-select]").check()
    zoe.locator('[data-pn-act="unverify"]').click()
    assert zoe.locator("[data-pn-why]").inner_text() == ""
    zoe.locator("[data-pn-select]").uncheck()
    zoe.locator("[data-pn-select]").check()
    assert zoe.locator("[data-pn-pill]").is_visible()  # still verified
    assert zoe.locator("[data-pn-why]").inner_text() == ""


def test_removing_rows_keeps_focus_and_the_header_tick(page: Page) -> None:
    page.goto(BLIND)
    page.on("dialog", lambda d: d.accept())  # × on an opened gate's member asks (AD-07)
    rows = page.locator("[data-pn-row]")
    rows.nth(0).locator("[data-pn-select]").check()
    rows.nth(1).locator("[data-pn-select]").check()
    every = page.locator("[data-pn-select-all]")
    assert every.evaluate("e => e.indeterminate")
    rows.nth(0).locator('[data-pn-act="remove"]').click()
    assert page.evaluate("document.activeElement.matches('[data-pn-select]')")
    rows.nth(0).locator('[data-pn-act="remove"]').click()
    assert not every.evaluate("e => e.indeterminate || e.checked")


def test_the_page_reads_as_review_robin_s_roster(page: Page) -> None:
    """Author, 2026-11-14: no side card; a roster card of pills with
    Manage panels, a toolbar, the x column kept on every row, and no x on
    the pill."""
    page.goto(PANELS)
    manage = page.locator("[data-pn-manage]")
    assert not manage.is_visible()
    toggle = page.locator('[data-pn-act="manage"]')
    toggle.click()
    assert manage.is_visible() and toggle.get_attribute("aria-expanded") == "true"
    assert not toggle.is_visible()  # open, the card's own Cancel, Save and Close
    page.locator('[data-pn-act="close"]').click()
    assert not manage.is_visible() and toggle.is_visible()
    assert toggle.get_attribute("aria-expanded") == "false"
    # No side card: the table card is the page's width.
    assert page.locator(".fb-side, .pn-ctl").count() == 0
    # Every row keeps its last cell; only a selected one shows its x.
    rows = page.locator("[data-pn-row]")
    assert rows.locator("td.pn-x").count() == rows.count()
    zoe = _row(page, "zoe.tan@example.edu")
    assert not zoe.locator('[data-pn-act="remove"]').is_visible()
    zoe.locator("[data-pn-select]").check()
    assert zoe.locator('[data-pn-act="remove"]').is_visible()
    assert zoe.locator("[data-pn-pill]").inner_text() == "zoe.tan@example.edu"  # no x
    # The roster card's pill follows the ticks.
    chip = page.locator('[data-pn-chips] [data-panel="panel-b"]')
    assert chip.text_content() == "Panel B\u00a0(1)"
    zoe.locator('input[data-pn-panel="panel-b"]').check()
    assert chip.text_content() == "Panel B\u00a0(2)"
    # Search keeps the rows that match, and the one being edited.
    page.locator("[data-pn-search]").fill("engineering")
    shown = [r for r in range(rows.count()) if rows.nth(r).is_visible()]
    assert len(shown) == 2  # Dr Omar Aziz, and Zoe Tan, selected
    page.locator("[data-pn-search]").fill("")
    # Sorting by name, then back.
    page.locator('[data-pn-sort="name"]').click()
    names = rows.locator('[data-pn="name"]').evaluate_all("es => es.map(e => e.value)")
    assert names == sorted(names, key=str.lower)
    page.locator('[data-pn-sort="name"]').click()
    names = rows.locator('[data-pn="name"]').evaluate_all("es => es.map(e => e.value)")
    assert names == sorted(names, key=str.lower, reverse=True)
    name_th = page.locator("th", has=page.locator('[data-pn-sort="name"]'))
    assert name_th.get_attribute("aria-sort") == "descending"
    assert page.locator('[data-pn-sort="name"] span').inner_text() == "1↓"  # RRW's badge
    # Another column starts ascending; the first goes back to ↕.
    page.locator('[data-pn-sort="note"]').click()
    assert name_th.get_attribute("aria-sort") is None
    assert page.locator('[data-pn-sort="name"] span').inner_text() == "↕"
    assert page.locator('[data-pn-sort="note"] span').inner_text() == "1↑"


def test_search_select_all_and_remove_keep_to_the_rows_in_view(page: Page) -> None:
    """Cold read on rung 6b: select-all took hidden rows; a remove under a
    search focused a hidden one."""
    page.goto(PANELS)
    search = page.locator("[data-pn-search]")
    search.fill("dr ")
    rows = page.locator("[data-pn-row]")
    shown = [i for i in range(rows.count()) if rows.nth(i).is_visible()]
    assert len(shown) == 4  # Hana Ito, Omar Aziz, Ruth Kahn, Sara Ng
    page.locator("[data-pn-select-all]").check()
    assert page.locator("[data-pn-row][data-sel]").count() == 4
    zoe = _row(page, "zoe.tan@example.edu")
    assert not zoe.is_visible() and zoe.get_attribute("data-sel") is None
    for _ in range(4):
        page.locator("[data-pn-row][data-sel]").first.locator('[data-pn-act="remove"]').click()
        focus = page.evaluate(
            "document.activeElement.matches('[data-pn-select], [data-pn-act=add]')"
        )
        assert focus
    assert page.locator("[data-pn-nomatch]").is_visible()
    search.fill("")
    assert not page.locator("[data-pn-nomatch]").is_visible()
    # An unticked row that no longer matches leaves the view.
    search.fill("zoe tan")
    zoe.locator("[data-pn-select]").check()
    zoe.locator('[data-pn="name"]').fill("Zara Tan")
    zoe.locator('[data-pn-act="save"]').click()
    assert not zoe.is_visible()


def test_a_row_is_kept_by_its_tick_mark_and_put_back_by_its_untick(page: Page) -> None:
    """Author, 2026-11-14: ✓ keeps a row's changes; unticked without it,
    the row is as it was, and a new row never saved is not added."""
    page.goto(PANELS)
    rows = page.locator("[data-pn-row]")
    hana = rows.nth(3)  # by place: the locator by email would lose it as it changes
    assert hana.locator('[data-pn-view="name"]').inner_text() == "Dr Hana Ito"
    hana.locator("[data-pn-select]").check()
    hana.locator('[data-pn="note"]').fill("Biology")
    hana.locator('[data-pn-act="unverify"]').click()
    hana.locator("[data-pn-entry]").fill("mei.chen@example.edu")
    hana.locator("[data-pn-entry]").press("Enter")
    _settled(page)
    hana.locator("[data-pn-select]").uncheck()
    assert hana.locator('[data-pn-view="note"]').inner_text() == "Life Sciences"
    assert hana.locator('[data-pn-view="email"]').inner_text() == "hana.ito@example.edu"
    assert hana.locator('[data-pn="email"]').input_value() == "hana.ito@example.edu"
    hana.locator("[data-pn-select]").check()
    assert hana.locator("[data-pn-pill]").inner_text() == "hana.ito@example.edu"
    # A row with a problem is not saved.
    page.locator('[data-pn-act="add"]').click()
    new = rows.first
    new.locator('[data-pn-act="save"]').click()
    assert new.get_attribute("data-sel") == ""
    assert page.locator("[data-pn-said]").inner_text() == (
        "This row is not saved: an email is needed."
    )
    # Unticked unsaved, it goes.
    n = rows.count()
    new.locator("[data-pn-select]").uncheck()
    assert rows.count() == n - 1
    assert page.locator("[data-pn-said]").inner_text() == "New row not saved, so not added."


def test_panels_are_renamed_where_listed_and_their_emails_copied(page: Page) -> None:
    page.goto(PANELS)
    _manage(page)
    box = page.locator('li[data-panel="panel-a"] [data-pn-rename]')
    box.fill("Panel B")
    box.press("Enter")
    _settled(page)
    assert box.input_value() == "Panel A"
    assert page.locator("[data-pn-said]").inner_text() == (
        "A panel is already called Panel B. Panel A keeps its name."
    )
    box.fill("Peer panel")
    box.press("Enter")
    _settled(page)
    assert page.locator('th[data-panel="panel-a"] [data-pn-name]').inner_text() == "Peer panel"
    # text_content: the chip is uppercase, as every display chip (AD-76).
    assert page.locator('[data-pn-chips] [data-panel="panel-a"] [data-pn-name]').text_content() == (
        "Peer panel"
    )
    assert (
        page.locator('[data-pn-from] option[value="panel-a"]').inner_text()
        == "Copy from Peer panel"
    )
    assert page.evaluate("window.applydeskPanelEmails('interviewers')") == (
        "ivan.petrov@example.edu, sara.ng@example.edu"
    )


def test_selecting_a_row_moves_no_column(page: Page) -> None:
    """Author, 2026-11-14: fixed widths, so nothing jumps."""
    page.goto(PANELS)
    xs = "[...document.querySelectorAll('[data-pn-head] th')].map(t => t.getBoundingClientRect().x)"
    before = page.evaluate(xs)
    page.locator("[data-pn-select-all]").check()
    assert page.evaluate(xs) == before


def test_an_open_row_keeps_what_changes_around_it(page: Page) -> None:
    """Cold read on rung 6c: a panel added from another while a row is
    open, a pill clicked and left, and select-all unticking several."""
    page.goto(PANELS)
    _manage(page)
    ivan = _row(page, "ivan.petrov@example.edu")  # on Interviewers
    ivan.locator("[data-pn-select]").check()
    page.locator("[data-pn-newname]").fill("Reserve")
    page.locator("[data-pn-from]").select_option("interviewers")
    page.locator('[data-pn-act="create"]').click()
    _settled(page)
    ivan.locator('[data-pn-act="unverify"]').click()  # clicked, left as it was
    ivan.locator("[data-pn-select]").uncheck()
    assert ivan.locator('input[data-pn-panel="made-1"]').is_checked()
    assert page.locator("[data-pn-said]").inner_text() == (
        "Reserve added, with the people of Interviewers. Save keeps it; Cancel takes it back."
    )  # nothing undone, so nothing said
    assert ivan.locator('[data-pn-view="email"]').inner_text() == "ivan.petrov@example.edu"
    # Select-all unticked over two changed rows says both.
    page.locator("[data-pn-select-all]").check()
    _row(page, "zoe.tan@example.edu").locator('[data-pn="note"]').fill("x")
    _row(page, "ana.lim@example.edu").locator('[data-pn="note"]').fill("y")
    page.locator("[data-pn-select-all]").uncheck()
    assert page.locator("[data-pn-said]").inner_text() == (
        "Zoe Tan: changes not saved, so undone. Ana Lim: changes not saved, so undone."
    )
    # Copied emails leave out a row with none.
    page.locator('[data-pn-act="add"]').click()
    page.locator("[data-pn-row]").first.locator('input[data-pn-panel="interviewers"]').check()
    assert page.evaluate("window.applydeskPanelEmails('interviewers')") == (
        "ivan.petrov@example.edu, sara.ng@example.edu"
    )


def test_a_new_row_unsaved_is_on_no_panel_a_copy_takes(page: Page) -> None:
    """Codex on #3890: a panel added from another copied a new row's
    unsaved tick."""
    page.goto(PANELS)
    _manage(page)
    page.locator('[data-pn-act="add"]').click()
    new = page.locator("[data-pn-row]").first
    new.locator('input[data-pn-panel="interviewers"]').check()
    page.locator("[data-pn-newname]").fill("Reserve")
    page.locator("[data-pn-from]").select_option("interviewers")
    page.locator('[data-pn-act="create"]').click()
    _settled(page)
    assert not new.locator('input[data-pn-panel="made-1"]').is_checked()
    assert _count(page, "made-1") == "2 people"


def test_add_new_opens_its_row_at_the_top(page: Page) -> None:
    """Author, 2026-11-14: by the button; an imported row joins the end."""
    page.goto(PANELS)
    page.locator('[data-pn-act="add"]').click()
    first = page.locator("[data-pn-row]").first
    assert first.get_attribute("data-fresh") == "1"
    assert first.locator('[data-pn="name"]').evaluate("e => e === document.activeElement")


def test_names_are_kept_by_save_and_undone_by_cancel(page: Page) -> None:
    """Author, 2026-11-14: in Manage panels, Save keeps typed names and
    Cancel undoes them, neither closing the card; Close asks first."""
    page.goto(PANELS)
    _manage(page)
    save, cancel = (
        page.locator('[data-pn-act="save-names"]'),
        page.locator('[data-pn-act="cancel-names"]'),
    )
    box = page.locator('li[data-panel="panel-b"] [data-pn-rename]')
    head = page.locator('th[data-panel="panel-b"] [data-pn-name]')
    assert save.is_disabled()
    box.fill("Faculty panel")
    assert save.is_enabled() and head.inner_text() == "Panel B"
    cancel.click()
    assert box.input_value() == "Panel B" and save.is_disabled()
    assert page.locator("[data-pn-manage]").is_visible()
    box.fill("Faculty panel")
    page.locator("[data-pn-newname]").focus()  # leaving the box keeps the typing
    assert box.input_value() == "Faculty panel"
    save.click()
    assert head.inner_text() == "Faculty panel" and save.is_disabled()
    assert page.locator("[data-pn-said]").inner_text() == "Panel B is now Faculty panel."
    assert page.locator("[data-pn-manage]").is_visible()
    # Close with a name typed and not saved asks; declined, nothing closes.
    box.fill("Other")
    page.once("dialog", lambda d: d.dismiss())
    page.locator('[data-pn-act="close"]').click()
    assert page.locator("[data-pn-manage]").is_visible() and box.input_value() == "Other"
    page.once("dialog", lambda d: d.accept())
    page.locator('[data-pn-act="close"]').click()
    assert (
        not page.locator("[data-pn-manage]").is_visible() and box.input_value() == "Faculty panel"
    )


def test_a_blank_panel_takes_its_members_as_pills(page: Page) -> None:
    """Author, 2026-11-14: Add new panel's Members, as Form's Select
    people box; someone with no row is added, someone with one ticked."""
    page.goto(PANELS)
    _manage(page)
    members = page.locator("[data-pn-members]")
    members.press_sequentially("Daniel Koh, zoe.tan@example.edu, nobody,")
    _settled(page)
    assert page.locator("[data-pn-tokens] .token").count() == 2
    assert page.locator("[data-pn-newerr]").inner_text() == "Not found in the directory: nobody."
    page.locator("[data-pn-newname]").fill("Reserve")
    page.locator('[data-pn-act="create"]').click()
    _settled(page)
    assert page.locator('th[data-panel="made-1"]').count() == 0  # refused: nobody is left over
    members.fill("")
    page.locator('[data-pn-act="create"]').click()
    _settled(page)
    assert page.locator("[data-pn-said]").inner_text() == (
        "Reserve added, with 2 people. Save keeps it; Cancel takes it back."
    )
    assert _row(page, "zoe.tan@example.edu").locator('input[data-pn-panel="made-1"]').is_checked()
    dan = page.locator("[data-pn-row]").last
    assert dan.locator('[data-pn-view="name"]').inner_text() == "Daniel Koh"
    assert dan.locator('input[data-pn-panel="made-1"]').is_checked()
    assert page.locator("[data-pn-tokens] .token").count() == 0
    # Copying a panel's people needs no Members.
    page.locator("[data-pn-from]").select_option("interviewers")
    assert not page.locator("[data-pn-members-wrap]").is_visible()


def test_a_verified_email_is_a_pill_and_a_message_moves_no_box(page: Page) -> None:
    """Author, 2026-11-14: a directory match is a pill even unselected;
    a selected row keeps a line for its message."""
    page.goto(PANELS)
    zoe = page.locator("[data-pn-row]").first  # by place: her email changes below
    pill = zoe.locator('[data-pn-view="email"]')
    assert pill.inner_text() == "zoe.tan@example.edu"
    assert pill.evaluate("e => getComputedStyle(e).borderRadius") == "9999px"
    # From no message to one: the next row stays where it was.
    zoe.locator("[data-pn-select]").check()
    # Measured from Zoe's own row: the problems list above the table grows too.
    gap = "e => e.nextElementSibling.getBoundingClientRect().top - e.getBoundingClientRect().top"
    before = zoe.evaluate(gap)
    zoe.locator('[data-pn-act="unverify"]').click()
    zoe.locator("[data-pn-entry]").fill("nobody")
    zoe.locator("[data-pn-entry]").press("Enter")
    _settled(page)
    assert zoe.locator("[data-pn-why]").inner_text() == "Not found in the directory."
    assert zoe.evaluate(gap) == before


def test_names_saved_together_may_swap(page: Page) -> None:
    """Cold read on rung 7e: names are judged as they would all stand."""
    page.goto(PANELS)
    _manage(page)
    a = page.locator('li[data-panel="panel-a"] [data-pn-rename]')
    b = page.locator('li[data-panel="panel-b"] [data-pn-rename]')
    a.fill("Panel B")
    b.fill("Panel A")
    page.locator('[data-pn-act="save-names"]').click()
    assert page.locator('th[data-panel="panel-a"] [data-pn-name]').inner_text() == "Panel B"
    assert page.locator('th[data-panel="panel-b"] [data-pn-name]').inner_text() == "Panel A"
    a.fill("Same")
    b.fill("same")
    page.locator('[data-pn-act="save-names"]').click()
    assert page.locator("[data-pn-said]").inner_text() == (
        "Two panels would be called Same. Panel B keeps its name. "
        "Two panels would be called same. Panel A keeps its name."
    )


def test_a_refused_rename_keeps_its_name_from_being_taken(page: Page) -> None:
    """Codex on #3896: Panel A to Panel B, Panel B to Email (refused) left
    two panels called Panel B."""
    page.goto(PANELS)
    _manage(page)
    page.locator('li[data-panel="panel-a"] [data-pn-rename]').fill("Panel B")
    page.locator('li[data-panel="panel-b"] [data-pn-rename]').fill("Email")
    page.locator('[data-pn-act="save-names"]').click()
    heads = page.locator("th[data-panel] [data-pn-name]").all_inner_texts()
    assert heads.count("Panel B") == 1 and "Panel A" in heads
    assert page.locator("[data-pn-said]").inner_text() == (
        "A panel is already called Panel B. Panel A keeps its name. "
        "Email names a CSV column: choose another name. Panel B keeps its name."
    )


def test_a_saved_row_is_matched_by_its_new_email(page: Page) -> None:
    """Codex on #3896: a row saved with a new email kept its old snapshot,
    and Members matched by the old email."""
    page.goto(PANELS)
    zoe = page.locator("[data-pn-row]").first  # by place: her email changes
    zoe.locator("[data-pn-select]").check()
    zoe.locator('[data-pn-act="unverify"]').click()
    zoe.locator("[data-pn-entry]").fill("daniel.koh@example.edu")
    zoe.locator("[data-pn-entry]").press("Enter")
    _settled(page)
    zoe.locator('[data-pn-act="save"]').click()
    _manage(page)
    page.locator("[data-pn-members]").fill("zoe.tan@example.edu")
    page.locator("[data-pn-newname]").fill("Reserve")
    page.locator('[data-pn-act="create"]').click()
    _settled(page)
    assert not zoe.locator('input[data-pn-panel="made-1"]').is_checked()
    added = page.locator("[data-pn-row]").last
    assert added.locator('[data-pn="email"]').input_value() == "zoe.tan@example.edu"
    assert added.locator('input[data-pn-panel="made-1"]').is_checked()


def test_a_panel_added_waits_for_save(page: Page) -> None:
    """Author, 2026-11-14: Add panel is outlined, Save the one primary; a
    panel added is taken back by Cancel, rows it brought too, and kept by
    Save."""
    page.goto(PANELS)
    _manage(page)
    add = page.locator('[data-pn-act="create"]')
    assert "btn-secondary" in (add.get_attribute("class") or "")
    save, cancel = (
        page.locator('[data-pn-act="save-names"]'),
        page.locator('[data-pn-act="cancel-names"]'),
    )
    rows = page.locator("[data-pn-row]")
    n = rows.count()
    page.locator("[data-pn-newname]").fill("Reserve")
    page.locator("[data-pn-members]").fill("Daniel Koh, zoe.tan@example.edu")
    add.click()
    _settled(page)
    assert save.is_enabled() and rows.count() == n + 1
    assert (
        page.locator('li[data-panel="made-1"] [data-pn-unsaved]').inner_text()
        == "Added: not saved yet"
    )
    cancel.click()
    assert page.locator('th[data-panel="made-1"]').count() == 0 and rows.count() == n
    assert (
        save.is_disabled()
        and page.locator("[data-pn-said]").inner_text() == "Changes not saved, so undone."
    )
    page.locator("[data-pn-newname]").fill("Reserve")
    add.click()
    _settled(page)
    save.click()
    assert page.locator('th[data-panel="made-2"] [data-pn-name]').inner_text() == "Reserve"
    assert page.locator('li[data-panel="made-2"] [data-pn-unsaved]').count() == 0
    assert page.locator("[data-pn-said]").inner_text() == "Reserve kept."
    # Close with one pending asks; accepted, it is taken back.
    page.locator("[data-pn-newname]").fill("Spare")
    add.click()
    _settled(page)
    page.once("dialog", lambda d: d.accept())
    page.locator('[data-pn-act="close"]').click()
    assert page.locator('th[data-panel="made-3"]').count() == 0


def test_rows_a_panel_brought_follow_it(page: Page) -> None:
    """Cold read on rung 7f: Save keeps the rows a panel brought, Close
    (confirmed) and Retire take them back with it, and a row kept with its
    own ✓ stays."""
    page.goto(PANELS)
    page.on("dialog", lambda d: d.accept())  # × on an opened gate's member asks (AD-07)
    _manage(page)
    rows = page.locator("[data-pn-row]")
    n = rows.count()
    add = page.locator('[data-pn-act="create"]')
    # Save keeps them.
    page.locator("[data-pn-newname]").fill("Kept")
    page.locator("[data-pn-members]").fill("Daniel Koh")
    add.click()
    _settled(page)
    page.locator('[data-pn-act="save-names"]').click()
    assert rows.count() == n + 1
    # Retire, unsaved: taken back with its row.
    page.locator("[data-pn-newname]").fill("Gone")
    page.locator("[data-pn-members]").fill("Priya Raman")
    add.click()
    _settled(page)
    assert rows.count() == n + 2
    page.locator('li[data-panel="made-2"] [data-pn-act="retire"]').click()
    assert rows.count() == n + 1
    assert page.locator("[data-pn-said]").inner_text() == "Gone taken back: it was not saved."
    assert page.locator('[data-pn-act="save-names"]').is_disabled()
    # A row kept with its own ✓ stays when its panel is taken back.
    page.locator("[data-pn-newname]").fill("Spare")
    page.locator("[data-pn-members]").fill("mei.chen@example.edu")
    add.click()
    _settled(page)
    mei = rows.last
    mei.locator("[data-pn-select]").check()
    mei.locator('[data-pn="note"]').fill("Visiting")
    mei.locator('[data-pn-act="save"]').click()
    page.once("dialog", lambda d: d.accept())
    page.locator('[data-pn-act="close"]').click()
    assert rows.count() == n + 2
    assert page.locator("[data-pn-said]").inner_text() == "Changes not saved, so undone."
    assert (
        page.evaluate(
            "() => { const e = new Event('beforeunload', {cancelable: true});"
            " window.dispatchEvent(e); return e.defaultPrevented; }"
        )
        is True  # Mei's row, kept with ✓, is on this page only (AD-07)
    )


def test_panel_chips_are_display_chips_and_their_row_buttons_short(page: Page) -> None:
    """AD-76: the roster's panel chips are uppercase, as every display chip
    (U3). AD-81: a panel's Copy emails and Retire are short buttons, not a
    context restyling of .btn; a table row takes the muted hover (AD-77)."""
    page.goto(BLIND)
    chip = page.locator("[data-pn-chips] [data-panel]").first
    assert chip.evaluate("e => getComputedStyle(e).textTransform") == "uppercase"
    _manage(page)
    # A panel made here carries the same classes as one drawn by the server.
    page.locator("[data-pn-newname]").fill("Reserve")
    page.locator('[data-pn-act="create"]').click()
    _settled(page)
    for li in (page.locator(".pn-list li").first, page.locator('li[data-panel="made-1"]')):
        for act in ("emails", "retire"):
            button = li.locator(f'[data-pn-act="{act}"]')
            assert "btn-short" in (button.get_attribute("class") or "").split()
    # Its note is the one unsaved marker (AD-70).
    note = page.locator('li[data-panel="made-1"] [data-pn-unsaved]')
    assert "fb-unsaved" in (note.get_attribute("class") or "").split()
    row = page.locator("[data-pn-row]").first
    td = row.locator("td").nth(1)
    before = td.evaluate("e => getComputedStyle(e.parentElement).backgroundColor")
    row.hover()
    after = td.evaluate("e => getComputedStyle(e.parentElement).backgroundColor")
    assert before != after


def test_the_sort_cycles_and_cascades_as_the_gate_page_s(page: Page) -> None:
    """AD-83 (segment AD1R): a third click clears the sort, putting the rows
    back; shift-click adds a column to the cascade, then turns it down,
    then drops it, the badges `1↑` `2↓` as Review Robin's."""
    page.goto(PANELS)
    rows = page.locator("[data-pn-row]")

    def emails() -> list[str]:
        return rows.locator('[data-pn="email"]').evaluate_all("es => es.map(e => e.value)")

    def badges() -> list[str]:
        return [
            page.locator(f'[data-pn-sort="{f}"] span').inner_text()
            for f in ("name", "email", "note")
        ]

    before = emails()
    name = page.locator('[data-pn-sort="name"]')
    name.click()
    name.click()
    name.click()  # none → asc → desc → none
    assert badges() == ["↕", "↕", "↕"] and emails() == before
    assert page.locator("th", has=name).get_attribute("aria-sort") is None
    page.locator('[data-pn-sort="note"]').click()
    name.click(modifiers=["Shift"])
    assert badges() == ["2↑", "↕", "1↑"]
    notes = rows.locator('[data-pn="note"]').evaluate_all("es => es.map(e => e.value)")
    assert notes == sorted(notes, key=str.lower)
    name.click(modifiers=["Shift"])
    assert badges() == ["2↓", "↕", "1↑"]
    name.click(modifiers=["Shift"])
    assert badges() == ["↕", "↕", "1↑"]
    # A plain click on the sole sorted column carries on its cycle; on
    # another, it sorts by that one alone.
    page.locator('[data-pn-sort="email"]').click()
    assert badges() == ["↕", "1↑", "↕"]
    assert emails() == sorted(before, key=str.lower)


def test_an_empty_roster_is_one_block_until_a_row_comes(page: Page) -> None:
    """AD-79: no header-only table; the empty state stands in its place
    until Add new makes a row, and comes back when the last one goes."""
    page.goto(f"{ORIGIN}/applydesk/operator/exercises/n5wg8tjr3e/panels")
    blank, table = page.locator("[data-pn-empty]"), page.locator("[data-pn-wrap]")
    assert blank.is_visible() and not table.is_visible()
    assert blank.locator("h2").inner_text() == "No panels yet"
    page.locator('[data-pn-act="add"]').click()
    assert table.is_visible() and not blank.is_visible()
    # The new row's Name takes focus, once the table is in view (AD1R read).
    assert page.evaluate("document.activeElement.dataset.pn") == "name"
    page.locator('[data-pn-row] [data-pn-act="remove"]').click()
    assert blank.is_visible() and not table.is_visible()


def test_an_accounts_upn_and_mail_in_one_csv_make_one_row(
    page: Page, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Codex on #4288: a UPN the directory resolves to its mail meets that
    mail, so the file adds one row, on both rows' panels."""
    from applydesk import directory
    from cordware.graph import DirectoryUser, FakeDirectory

    zed = DirectoryUser("z-1", "Zed Upn", "zed.mail@example.edu", "zed.upn@example.edu")
    users = (*_sample_users(), zed)
    monkeypatch.setattr(directory, "for_request", lambda request: FakeDirectory(users))
    page.goto(PANELS)
    before = page.locator("[data-pn-row]").count()
    page.evaluate(
        """window.applydeskPanelsImport(
          "email,name,Panel A,Panel B\\r\\n" +
          "zed.mail@example.edu,Zed,x,\\r\\n" +
          "zed.upn@example.edu,Zed,,x\\r\\n")"""
    )
    _settled(page)
    expect(page.locator("[data-pn-said]")).to_contain_text("1 person added.")
    assert page.locator("[data-pn-row]").count() == before + 1
    zed_row = _row(page, "zed.mail@example.edu")
    assert zed_row.locator('input[data-pn-panel="panel-a"]').is_checked()
    assert zed_row.locator('input[data-pn-panel="panel-b"]').is_checked()


def _sample_users() -> tuple[DirectoryUser, ...]:
    import uuid

    return tuple(
        DirectoryUser(str(uuid.uuid5(uuid.NAMESPACE_URL, f"mailto:{e.lower()}")), n, e, e)
        for n, e in _sample_directory.people()
    )


def test_a_lookup_answered_after_the_row_is_undone_is_dropped(page: Page) -> None:
    """Codex on #4288: an edit undone before the directory answers keeps
    the row as it was."""
    from playwright.sync_api import Route

    held: list[Route] = []
    page.route("**/panels/lookup", lambda route: held.append(route))
    page.goto(PANELS)
    zoe = _row(page, "zoe.tan@example.edu")
    zoe.locator("[data-pn-select]").check()
    zoe.locator('[data-pn-act="unverify"]').click()
    entry = zoe.locator("[data-pn-entry]")
    entry.fill("daniel.koh@example.edu")
    entry.press("Enter")
    page.wait_for_function("() => window.applydeskPanelsBusy > 0")
    zoe.locator("[data-pn-select]").uncheck()  # undone before the answer
    for route in held:
        route.fallback()
    _settled(page)
    assert zoe.locator('[data-pn="email"]').input_value() == "zoe.tan@example.edu"


def test_a_tick_mark_waits_for_the_lookup_of_an_edited_email(page: Page) -> None:
    """Codex on #4288: ✓ right after an email is changed keeps the new
    address once the directory answers, not the old one."""
    from playwright.sync_api import Route

    held: list[Route] = []
    page.route("**/panels/lookup", lambda route: held.append(route))
    page.goto(PANELS)
    zoe = _row(page, "zoe.tan@example.edu")
    zoe.locator("[data-pn-select]").check()
    zoe.locator('[data-pn-act="unverify"]').click()
    zoe.locator("[data-pn-entry]").fill("daniel.koh@example.edu")
    zoe.locator('[data-pn-act="save"]').click()  # the edit's change fires first
    page.wait_for_function("() => window.applydeskPanelsBusy > 0")
    assert zoe.get_attribute("data-sel") == ""  # still open, waiting
    for route in held:
        route.fallback()
    _settled(page)
    expect(page.locator("[data-pn-row][data-sel]")).to_have_count(0)
    assert page.locator('[data-pn="email"][value="daniel.koh@example.edu"]').count() >= 1


def test_two_quick_clicks_on_panel_make_one_panel(page: Page) -> None:
    """Codex on #4288: a second +Panel while the Members are looked up
    makes no second panel of the same name."""
    from playwright.sync_api import Route

    held: list[Route] = []
    page.route("**/panels/lookup", lambda route: held.append(route))
    page.goto(PANELS)
    _manage(page)
    before = page.locator("th[data-panel]").count()
    page.locator("[data-pn-newname]").fill("Twice")
    page.locator("[data-pn-members]").fill("zoe.tan@example.edu")
    add = page.locator('[data-pn-act="create"]')
    add.click()
    add.click()
    page.wait_for_function("() => window.applydeskPanelsBusy > 0")
    for route in held:
        route.fallback()
    _settled(page)
    assert page.locator("th[data-panel]").count() == before + 1


def test_members_changed_while_looked_up_keep_the_change(page: Page) -> None:
    """Codex on #4288: an entry replaced before the directory answers is
    not overwritten by the answer for the old one."""
    from playwright.sync_api import Route

    held: list[Route] = []
    page.route("**/panels/lookup", lambda route: held.append(route))
    page.goto(PANELS)
    _manage(page)
    members = page.locator("[data-pn-members]")
    members.fill("zoe.tan@example.edu")
    members.press("Enter")
    page.wait_for_function("() => window.applydeskPanelsBusy > 0")
    members.fill("daniel.koh@example.edu")
    for route in held:
        route.fallback()
    _settled(page)
    assert page.locator("[data-pn-tokens] .token").count() == 0
    assert members.input_value() == "daniel.koh@example.edu"


def test_close_calls_off_a_panel_waiting_on_its_members(page: Page) -> None:
    """Codex on #4288: Close while +Panel's Members are looked up makes no
    panel when the answer comes."""
    from playwright.sync_api import Route

    held: list[Route] = []
    page.route("**/panels/lookup", lambda route: held.append(route))
    page.goto(PANELS)
    _manage(page)
    before = page.locator("th[data-panel]").count()
    page.locator("[data-pn-newname]").fill("Late")
    page.locator("[data-pn-members]").fill("zoe.tan@example.edu")
    page.locator('[data-pn-act="create"]').click()
    page.wait_for_function("() => window.applydeskPanelsBusy > 0")
    page.locator('[data-pn-act="close"]').click()
    for route in held:
        route.fallback()
    _settled(page)
    assert page.locator("th[data-panel]").count() == before


def test_a_directory_that_cannot_be_asked_is_said(page: Page) -> None:
    """FB2: a typed name or address read as not found when the directory
    had not been asked."""
    page.route(
        "**/panels/search*",
        lambda route: route.fulfill(json={"people": [], "directory_failed": True}),
    )
    unasked = "Directory: 0 found, 1 not checked (the directory was busy)."
    page.route(
        "**/panels/lookup",
        lambda route: route.fulfill(json={"found": {}, "said": unasked, "not_checked": 1}),
    )
    page.goto(PANELS)
    zoe = page.locator("[data-pn-row][data-sel]")
    _row(page, "zoe.tan@example.edu").locator("[data-pn-select]").check()
    zoe.locator('[data-pn-act="unverify"]').click()
    entry = zoe.locator("[data-pn-entry]")
    entry.fill("new.person@example.edu")
    entry.press("Enter")
    said, why = page.locator("[data-pn-said]"), zoe.locator("[data-pn-why]")
    expect(said).to_have_text(unasked)
    expect(why).to_have_text("Not checked in the directory.")
    page.wait_for_timeout(400)  # past the typeahead's wait: it says nothing over it
    expect(said).to_have_text(unasked)
    # ✓ refuses a new address, and keeps the row's own, checked or not.
    zoe.locator('[data-pn-act="save"]').click()
    expect(said).to_contain_text("is not saved: not checked in the directory")
    zoe.evaluate("r => { r.pnSnap.email = 'new.person@example.edu'; }")
    zoe.locator('[data-pn-act="save"]').click()
    expect(said).to_have_text("Zoe Tan: nothing changed.")
    _row(page, "new.person@example.edu").locator("[data-pn-select]").check()
    entry.fill("Daniel Koh")
    entry.press("Enter")
    expect(said).to_have_text("The directory could not be searched: try again.")
    _manage(page)
    members = page.locator("[data-pn-members]")
    members.fill("Dan")  # the typeahead, by its own box
    expect(page.locator("[data-pn-newerr]")).to_have_text(
        "The directory could not be searched: try again."
    )
