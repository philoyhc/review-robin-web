"""Exercise Home's timeline in a real Chromium (segment AD1I, rung 3):
the Horizontal / Vertical switch, kept per viewer in the browser, and the
starting rule (Vertical on a phone or past four stages). Without a
Chromium build the tests skip, saying why; ``RRW_REQUIRE_BROWSER=1`` (set
by CI) turns that skip into a failure."""

from __future__ import annotations

import pytest
from playwright.sync_api import Dialog, Locator, Page, expect

from applydesk import locks
from applydesk.tests.test_form_browser import page as page


@pytest.fixture(autouse=True)
def _blind_open(monkeypatch: pytest.MonkeyPatch) -> None:
    """These tests edit Details: blind review's lock (segment AD1K) is
    opened here; it has a test of its own (``test_locks_browser.py``)."""
    monkeypatch.setattr(locks, "blind_lock", lambda e: locks.OPEN)


ORIGIN = "http://applydesk.test"
HOME = f"{ORIGIN}/applydesk/operator/exercises/wa9juxbc2t"
# Three stages, so it starts Horizontal; the model holds five since each
# outcome is a stage of its own (segment AD2Z), so it starts Vertical.
THREE = f"{ORIGIN}/applydesk/operator/exercises/k7mfr3pq8z"
CHOSE_H = "localStorage.setItem('applydesk-timeline', 'h')"


def _layout(page: Page) -> str | None:
    return page.locator("[data-timeline]").get_attribute("data-layout")


def test_the_timeline_flips_and_the_choice_is_kept(page: Page) -> None:
    page.goto(THREE)
    switch = page.get_by_role("group", name="Timeline layout")
    assert switch.is_visible() and _layout(page) == "h"
    assert switch.get_by_role("button", name="Horizontal").get_attribute("aria-pressed") == "true"
    # Equal widths: every stage's bar as wide as the next (Decision amended).
    widths = page.locator(".tl-bar").evaluate_all(
        "els => els.map(e => Math.round(e.getBoundingClientRect().width))"
    )
    assert len(set(widths)) == 1, widths  # the last one too (cold read)
    # Today sits inside the stage under way, at its place in that stage.
    bar = page.locator(".tl-now .tl-bar").bounding_box()
    today = page.locator(".tl-now .tl-today").bounding_box()
    assert bar and today and bar["x"] < today["x"] < bar["x"] + bar["width"]
    switch.get_by_role("button", name="Vertical").click()
    assert _layout(page) == "v"
    assert switch.get_by_role("button", name="Vertical").get_attribute("aria-pressed") == "true"
    page.reload()
    assert _layout(page) == "v"  # kept in this browser
    page.get_by_role("button", name="Horizontal").click()
    page.reload()
    assert _layout(page) == "h"


def test_a_phone_is_vertical_whatever_was_chosen(page: Page) -> None:
    page.add_init_script(CHOSE_H)
    page.set_viewport_size({"width": 390, "height": 844})
    page.goto(HOME)
    assert _layout(page) == "v"
    # The vertical spine runs through each stage's dot.
    dot = page.locator(".tl-now .tl-dot").bounding_box()
    bar = page.locator(".tl-now .tl-bar").bounding_box()
    assert dot and bar and abs((dot["x"] + dot["width"] / 2) - (bar["x"] + bar["width"] / 2)) < 3
    assert page.locator(".tl-switch").is_hidden()
    page.set_viewport_size({"width": 1280, "height": 900})
    expect(page.locator("[data-timeline]")).to_have_attribute("data-layout", "h")
    assert page.locator(".tl-switch").is_visible()  # wider, the choice made holds


def test_without_storage_the_starting_rule_holds(page: Page) -> None:
    page.add_init_script(
        "Object.defineProperty(window, 'localStorage', { get() { throw new Error('blocked'); } })"
    )
    page.goto(HOME)
    assert _layout(page) == "v"  # five stages
    page.get_by_role("button", name="Horizontal").click()
    assert _layout(page) == "h"  # still flips on this page


# --- Rung 4: Details unlocked ---
DRAFT_HOME = f"{ORIGIN}/applydesk/operator/exercises/c4xh2ndv6s"


def test_details_unlock_edit_and_lock(page: Page) -> None:
    page.goto(HOME)
    card = page.locator("[data-details]")
    assert not card.locator("[data-dt-form]").is_visible()
    card.get_by_role("button", name="Unlock").click()
    assert card.get_attribute("data-unlocked") is not None
    assert not card.get_by_role("button", name="Unlock").is_visible()  # its place taken by Lock
    assert card.locator('[data-dt="name"]').evaluate("e => e === document.activeElement")
    # A published exercise's code is fixed (G2); who may apply is the
    # Form's (ruling 84), not on Details.
    assert card.get_by_label("Exercise code").is_disabled()
    assert card.get_by_label("Who may apply").count() == 0
    card.get_by_label("Description").fill("Look after a house of residents.")
    card.get_by_label("Help contact").fill("")
    card.get_by_label("Timezone").select_option("Europe/London")
    card.get_by_role("checkbox", name="Blind review").check()
    assert card.locator("[data-unsaved]").is_visible()
    card.get_by_role("button", name="Lock", exact=True).click()
    # Saved to the database (segment AD2B rung 3).
    expect(card.locator("[data-dt-said]")).to_have_text("Saved.")
    assert card.get_attribute("data-unlocked") is None
    view = card.locator("[data-dt-view]")
    assert view.locator('[data-dt-show="description"]').inner_text() == (
        "Look after a house of residents."
    )
    # Emptied, the help contact is the operator settings' default again.
    assert view.locator('[data-dt-show="contact"]').inner_text() == (
        "applydesk-help@example.edu · the default"
    )
    assert view.locator('[data-dt-show="timezone"]').inner_text() == "Europe/London"
    assert view.locator('[data-dt-show="blind"]').inner_text() == "On"
    assert not card.locator("[data-unsaved]").is_visible()  # saved
    assert card.get_by_role("button", name="Unlock").evaluate("e => e === document.activeElement")
    # Discard puts back what was last saved, not what was loaded.
    card.get_by_role("button", name="Unlock").click()
    card.get_by_label("Description").fill("Something else.")
    card.get_by_role("button", name="Discard changes").click()
    assert view.locator('[data-dt-show="description"]').inner_text() == (
        "Look after a house of residents."
    )
    # A reload shows what was saved.
    page.reload()
    assert page.locator('[data-dt-show="description"]').inner_text() == (
        "Look after a house of residents."
    )


def test_esc_discards_and_says_so_only_when_something_changed(page: Page) -> None:
    """AD-104: Esc is Discard changes; nothing changed, nothing is said."""
    page.goto(HOME)
    card = page.locator("[data-details]")
    said = card.locator("[data-dt-said]")
    card.get_by_role("button", name="Unlock").click()
    card.get_by_role("button", name="Discard changes").click()
    assert said.inner_text() == ""
    card.get_by_role("button", name="Unlock").click()
    card.get_by_label("Description").fill("Something else.")
    card.get_by_label("Description").press("Escape")
    assert card.get_attribute("data-unlocked") is None
    assert said.inner_text() == "Changes discarded."
    assert "Something else." not in card.locator('[data-dt-show="description"]').inner_text()


def test_details_lock_and_unlock_sit_at_the_card_s_foot_on_the_right(page: Page) -> None:
    def placed(card: Locator, name: str) -> float:
        box = card.bounding_box()
        b = card.get_by_role("button", name=name, exact=True).bounding_box()
        assert box and b
        assert box["x"] + box["width"] - (b["x"] + b["width"]) < 40  # on the right
        assert box["y"] + box["height"] - (b["y"] + b["height"]) < 40  # at the foot
        return b["y"] if name == "Unlock" else b["x"]

    page.goto(HOME)
    card = page.locator("[data-details]")
    unlock = placed(card, "Unlock")
    head = card.locator(".cardhead").bounding_box()
    assert head and unlock > head["y"] + head["height"]  # no longer in the head
    card.get_by_role("button", name="Unlock").click()
    lock = placed(card, "Lock")
    discard = card.get_by_role("button", name="Discard changes").bounding_box()
    assert discard and discard["x"] < lock  # Discard changes, then Lock
    # Stretched to a taller timeline's height, Unlock still at the foot.
    page.reload()
    page.evaluate(
        "() => { const t = document.querySelector('[data-timeline]');"
        " t.style.minHeight = (document.querySelector('[data-details]').offsetHeight + 120) + 'px';"
        " document.querySelector('.hm-grid').classList.add('is-equal-height'); }"
    )
    placed(card, "Unlock")


def test_details_refuse_what_cannot_hold(page: Page) -> None:
    page.goto(DRAFT_HOME)
    card = page.locator("[data-details]")
    card.get_by_role("button", name="Unlock").click()
    why = card.locator("[data-dt-why]")
    card.locator('[data-dt="name"]').fill("  ")
    card.get_by_role("button", name="Lock", exact=True).click()
    expect(why).to_have_text("A name is needed.")
    assert card.locator('[data-dt="name"]').get_attribute("aria-invalid") == "true"
    assert card.locator('[data-dt="name"]').evaluate("e => e === document.activeElement")
    card.locator('[data-dt="name"]').fill("Summer Internship Scheme 2027")
    # A draft's code may change, but never to another exercise's, any case.
    card.get_by_label("Exercise code").fill("ra-2027")
    card.get_by_role("button", name="Lock", exact=True).click()
    expect(why).to_have_text(
        "ra-2027 is already Recruitment and Selection of Residential Assistants's code."
    )
    card.get_by_label("Exercise code").fill("SIS-2028")
    card.get_by_label("Help contact").fill("not an address")
    card.get_by_role("button", name="Lock", exact=True).click()
    expect(why).to_have_text("A help contact is an email address.")
    card.get_by_label("Help contact").fill("interns@example.edu")
    card.get_by_role("button", name="Lock", exact=True).click()
    expect(card.locator("[data-dt-said]")).to_have_text("Saved.")
    assert card.locator('[data-dt-show="code"]').inner_text() == "SIS-2028"
    assert card.locator('[data-dt-show="contact"]').inner_text() == "interns@example.edu"
    assert card.locator("[aria-invalid]").count() == 0


def test_leaving_with_changes_asks_first(page: Page) -> None:
    page.goto(HOME)
    card = page.locator("[data-details]")
    card.get_by_role("button", name="Unlock").click()
    card.locator('[data-dt="name"]').fill("Recruitment of RAs")
    asked: list[str] = []

    def answer(d: Dialog) -> None:
        asked.append(d.type)
        d.accept()

    page.once("dialog", answer)
    page.reload()
    assert asked == ["beforeunload"]


def test_enter_on_blind_review_does_not_lock(page: Page) -> None:
    page.goto(HOME)
    card = page.locator("[data-details]")
    card.get_by_role("button", name="Unlock").click()
    card.get_by_role("checkbox", name="Blind review").focus()
    page.keyboard.press("Enter")
    assert card.get_attribute("data-unlocked") is not None


# --- Rung 5a: cards side by side share a height only when theirs are close ---


def test_cards_share_a_height_only_when_theirs_are_close(page: Page) -> None:
    """The timeline and the side column (Details, then Operators: segment
    AD2A) share a height only when theirs are within a fifth of the
    taller; otherwise each keeps its own."""
    columns = ".hm-grid > .card, .hm-grid > .hm-side"
    seen: set[bool] = set()
    for exercise in ("wa9juxbc2t", "r6tm4kq9wz", "c4xh2ndv6s"):
        page.goto(f"{ORIGIN}/applydesk/operator/exercises/{exercise}")
        grid = page.locator(".hm-grid")
        equal = "is-equal-height" in (grid.get_attribute("class") or "")
        grid.evaluate("g => g.classList.remove('is-equal-height')")  # their own heights
        heights = page.locator(columns).evaluate_all(
            "els => els.map(e => e.getBoundingClientRect().height)"
        )
        assert len(heights) == 2, heights
        hi, lo = max(heights), min(heights)
        assert equal == (hi - lo <= hi / 5), (exercise, heights, equal)
        seen.add(equal)
        if equal:
            grid.evaluate("g => g.classList.add('is-equal-height')")
            shared = page.locator(columns).evaluate_all(
                "els => els.map(e => Math.round(e.getBoundingClientRect().height))"
            )
            assert len(set(shared)) == 1, shared
    assert seen == {True, False}, seen  # both sides of the rule shown
    # Stacked on a phone, each keeps its own height.
    page.set_viewport_size({"width": 390, "height": 844})
    page.reload()
    assert "is-equal-height" not in (page.locator(".hm-grid").get_attribute("class") or "")


def test_the_operator_part_lines_up_across_stages(page: Page) -> None:
    page.add_init_script(CHOSE_H)
    page.goto(HOME)
    tops = page.locator(".tl-op").evaluate_all(
        "els => els.map(e => Math.round(e.getBoundingClientRect().top))"
    )
    assert len(tops) == 5 and len(set(tops)) == 1, tops
    # The participants' part spaced as on the applicant's page (cold read).
    bar = page.locator(".tl-now .tl-bar").bounding_box()
    dot = page.locator(".tl-now .tl-dot").bounding_box()
    page.goto(f"{ORIGIN}/applydesk/me/exercises/wa9juxbc2t")
    bar2 = page.locator(".tl-now .tl-bar").bounding_box()
    dot2 = page.locator(".tl-now .tl-dot").bounding_box()
    assert bar and dot and bar2 and dot2
    assert round(dot["y"] - bar["y"]) == round(dot2["y"] - bar2["y"])


# --- Segment AD1S: one Operator only across the Horizontal columns ---


def test_horizontal_says_operator_only_once_and_its_rows_align(page: Page) -> None:
    page.add_init_script(CHOSE_H)
    page.goto(HOME)
    assert _layout(page) == "h"
    labels = page.locator(".tl-op-k")
    assert labels.count() == 5  # each stage keeps one, read aloud
    widths = labels.evaluate_all("els => els.map(e => e.getBoundingClientRect().width)")
    assert [w > 1 for w in widths] == [True, False, False, False, False], widths
    # Each column's first operator row starts on one shared line.
    tops = page.locator(".tl-op-rows").evaluate_all(
        "els => els.map(e => Math.round(e.firstElementChild.getBoundingClientRect().top))"
    )
    assert len(tops) == 5 and len(set(tops)) == 1, tops
    # The label sits above that line, and the stage under way says Now.
    label = labels.nth(0).bounding_box()
    assert label and label["y"] + label["height"] <= tops[0]
    assert page.locator(".tl-now .tl-today").text_content() == "Now · until 2 Dec"


def test_close_exercise_waits_for_its_tick(page: Page) -> None:
    """With anything outstanding, *Close exercise* is off until the box is
    ticked, as Review Robin's delete-confirm."""
    page.goto(HOME)
    card = page.locator("[data-closing]")
    go = card.get_by_role("button", name="Close exercise")
    tick = card.get_by_role("checkbox", name="Close it with these outstanding")
    expect(go).to_be_disabled()
    tick.check()
    expect(go).to_be_enabled()
    tick.uncheck()
    expect(go).to_be_disabled()
    # The list stands clear of a line that follows it.
    listed = card.locator("[data-closing-outstanding]")
    assert listed.evaluate("u => getComputedStyle(u).marginBottom") == "8px"


@pytest.mark.parametrize("stage", ["first", "last"])
def test_the_horizontal_marker_stays_within_the_bars(page: Page, stage: str) -> None:
    """Early in the first stage its *Now · until …* ran over the card's left
    border, and late in the last it would over the right."""
    page.set_viewport_size({"width": 1280, "height": 900})
    page.add_init_script(CHOSE_H)
    # Today is put in that stage before the page's script places it.
    page.add_init_script(
        """new MutationObserver((_, seen) => {
          const list = document.querySelector('.tl-stages');
          const now = list && list.querySelector('.tl-now');
          if (!now || !document.querySelector('.tl-stages ~ *')) return;
          seen.disconnect();
          if ('WHERE' === 'first') { now.dataset.tlP = '1'; list.prepend(now); }
          else { now.dataset.tlP = '99'; list.append(now); }
        }).observe(document, { childList: true, subtree: true });""".replace("WHERE", stage)
    )
    page.goto(HOME)
    bars = page.locator(".tl-stages").bounding_box()
    label = page.locator(".tl-now .tl-today span").bounding_box()
    assert bars and label
    assert bars["x"] - 1 <= label["x"]
    assert label["x"] + label["width"] <= bars["x"] + bars["width"] + 1


@pytest.mark.parametrize("width", [390, 1280])
@pytest.mark.parametrize("place", [0, 10, 25, 50, 100])
@pytest.mark.parametrize(
    "dates", ["1–30 Sep 2026", "12 Jan – 14 Feb 2026", "15 Dec 2026 – 14 Feb 2027"]
)
def test_the_vertical_marker_is_clear_of_the_dates(
    page: Page, width: int, place: int, dates: str
) -> None:
    """Author, 2026-12-31: on a stage's last day *Now · until …* printed over
    the next stage's date, and on its first, over its own."""
    page.set_viewport_size({"width": width, "height": 900})
    page.add_init_script("localStorage.setItem('applydesk-timeline', 'v')")
    page.goto(HOME)
    page.locator(".tl-now .tl-today").wait_for()
    page.locator(".tl-now .tl-when").first.evaluate("(el, d) => { el.textContent = d; }", dates)
    page.locator("[data-tl-p]").first.evaluate(
        """(el, p) => {
          el.style.setProperty('--p', p + '%');
          el.style.setProperty('--pn', p / 100);
        }""",
        place,
    )
    overlaps = page.evaluate(
        """() => {
          const a = document.querySelector('.tl-now .tl-today span').getBoundingClientRect();
          return [...document.querySelectorAll('.tl-when')].filter((w) => {
            const r = document.createRange(); r.selectNodeContents(w);
            return [...r.getClientRects()].some((b) =>
              a.left < b.right && b.left < a.right && a.top < b.bottom - 1 && b.top < a.bottom - 1);
          }).map((w) => w.textContent);
        }"""
    )
    assert overlaps == []
