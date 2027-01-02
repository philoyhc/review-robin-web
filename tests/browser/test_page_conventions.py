"""`tools/page_conventions.py` against the faults it is for, in a real Chromium:
each page once as it was before its fix (#4560), where the rule must speak, and
once as fixed, where it must not."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
from playwright.sync_api import Browser

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))

from page_conventions import broken, sideways  # noqa: E402

CLOSE = """<form><label><input type="checkbox" required> Close it with these outstanding</label>
<button class="btn btn-alert"{off}>Close exercise</button></form>"""
DELETE = """<form><label><input type="checkbox" name="confirm"> <strong>Yes, delete</strong></label>
<button class="btn btn-alert">Archive</button>
<button class="btn btn-destructive"{off}>Delete</button></form>"""
KEYED = """<input type="checkbox" data-delete-confirm="k">
<input type="checkbox" data-delete-confirm="k">
<button class="btn destructive" data-delete-btn="k"{off}>Delete all</button>"""
TABLE_LOCK = """<div><button class="btn btn-secondary">Unlock</button>
<button class="btn btn-alert"{off}>Return to draft</button>
<button class="btn btn-destructive" data-outside-lock>Remove ticked</button></div>
<section class="card"><button class="btn btn-alert">Another card's</button></section>"""
CARD_LOCK = """<section class="card"><a class="btn">Unlock</a>
<button class="btn alert"{off}>Revert</button></section>
<button class="btn alert">Outside the card</button>"""


@pytest.mark.parametrize(
    ("fault", "said"),
    [
        (CLOSE, "Close exercise is live before its tick, Close it with these outstanding"),
        (DELETE, "Delete is live before its tick, Yes, delete"),
        (KEYED, "Delete all is live before its tick, k"),
        (TABLE_LOCK, "Return to draft is live before Unlock"),
        (CARD_LOCK, "Revert is live before Unlock"),
    ],
)
def test_a_button_live_too_early_is_said_and_the_fixed_one_is_not(
    browser: Browser, fault: str, said: str
) -> None:
    page = browser.new_page()
    page.set_content(fault.replace("{off}", ""))
    assert broken(page) == [said]
    for off in (" disabled", ' aria-disabled="true"', ' style="visibility:hidden"', " hidden"):
        page.set_content(fault.replace("{off}", off))
        assert broken(page) == [], off
    page.close()


def test_any_ticked_box_opens_its_button_and_an_unlocked_table_its_own(browser: Browser) -> None:
    page = browser.new_page()
    for fault in (CLOSE, DELETE, KEYED):
        page.set_content(fault.replace("{off}", ""))
        page.get_by_role("checkbox").first.check()
        assert broken(page) == []
    page.set_content(TABLE_LOCK.replace("{off}", "").replace("Unlock", "Lock"))
    assert broken(page) == []
    page.close()


def test_a_page_too_wide_is_said_at_each_width_and_put_back(browser: Browser) -> None:
    page = browser.new_page(viewport={"width": 1100, "height": 700})
    page.set_content('<body style="margin:0"><div style="width:900px">wide</div>')
    assert sideways(page) == ["scrolls sideways by 200px at 700px wide"]
    assert page.viewport_size == {"width": 1100, "height": 700}
    page.set_content('<div style="overflow-x:auto"><div style="width:2000px">in a box</div></div>')
    assert sideways(page) == []
    page.close()
