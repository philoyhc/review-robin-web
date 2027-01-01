"""Segment AD1Q, rung 2: the layouts ruling 65 approved from mockups,
measured in a real Chromium. Without a Chromium build the tests skip,
saying why; ``RRW_REQUIRE_BROWSER=1`` (set by CI) turns that skip into a
failure."""

from __future__ import annotations

from playwright.sync_api import FloatRect, Locator, Page, expect

from applydesk.tests.test_form_browser import page as page

ORIGIN = "http://applydesk.test"
EX = f"{ORIGIN}/applydesk/operator/exercises/wa9juxbc2t"


def _box(loc: Locator) -> FloatRect:
    box = loc.bounding_box()
    assert box is not None
    return box


def test_the_review_robin_card_is_two_columns_tiles_and_a_progress_panel(page: Page) -> None:
    page.set_viewport_size({"width": 1300, "height": 900})
    page.goto(f"{EX}/evaluations/g1")
    card = page.locator("#ev-rr")
    # The whole card folds, shut on load (author, 2026-11-20); shut, its
    # line keeps the counts; the head's Review Robin ↓ opens it.
    fold = card.locator("[data-rr-fold]")
    assert fold.get_attribute("open") is None and not card.locator(".rr-files").is_visible()
    assert "evaluators" in card.locator(".rr-fold-s").inner_text()
    page.locator('.ev-head a[href="#ev-rr"]').click()
    assert fold.get_attribute("open") is not None and card.locator(".rr-files").is_visible()
    names, facts = _box(card.locator(".rr-names")), _box(card.locator(".rr-top > .facts"))
    assert facts["x"] > names["x"] + names["width"] - 1  # side by side
    tiles = [_box(t) for t in card.locator(".rr-file").all()]
    assert len(tiles) == 4
    assert round(tiles[0]["y"]) == round(tiles[1]["y"]) and tiles[2]["y"] > tiles[0]["y"]
    assert round(tiles[0]["x"]) == round(tiles[2]["x"])  # 2 x 2
    panel = card.locator(".rr-progress")
    assert _box(panel)["y"] > tiles[3]["y"]
    people = panel.locator("[data-rr-people]")
    acts, table = _box(panel.locator(".rr-acts").first), _box(people)
    assert acts["y"] < table["y"]  # the actions above the table
    # The table shut, its summary in view; opened, its rows show.
    assert not panel.locator("[data-rr-status]").is_visible()
    people.locator("summary").click()
    assert panel.locator("[data-rr-status]").is_visible()
    # A phone: one column each.
    page.set_viewport_size({"width": 390, "height": 900})
    tiles = [_box(t) for t in card.locator(".rr-file").all()]
    assert tiles[1]["y"] > tiles[0]["y"]


def test_a_link_to_the_review_robin_card_opens_it(page: Page) -> None:
    """Evaluations' Review Robin card → lands on #ev-rr: the card opens."""
    page.goto(f"{EX}/evaluations")
    page.locator('tr[data-gate] a[href$="#ev-rr"]').first.click()
    expect(page.locator("#ev-rr [data-rr-fold]")).to_have_attribute("open", "")
    expect(page.locator("#ev-rr .rr-files")).to_be_visible()


def test_a_button_beside_a_field_is_its_height(page: Page) -> None:
    page.goto(f"{EX}/emails")
    row = page.locator(".em-insert-row").first
    sel, btn = _box(row.locator("select")), _box(row.locator("button"))
    assert abs(sel["y"] - btn["y"]) < 1 and abs(sel["height"] - btn["height"]) < 1, (sel, btn)


def test_evaluations_buttons_sit_flush_right(page: Page) -> None:
    page.set_viewport_size({"width": 1300, "height": 900})
    page.goto(f"{EX}/evaluations")
    for row in page.locator("tr[data-gate]").all():
        cell, btn = _box(row.locator("td").last), _box(row.locator("td").last.locator(".btn"))
        assert cell["x"] + cell["width"] - (btn["x"] + btn["width"]) < 16, (cell, btn)


def test_panels_toolbar_is_two_columns(page: Page) -> None:
    page.set_viewport_size({"width": 1300, "height": 900})
    page.goto(f"{EX}/panels")
    chips, search = _box(page.locator(".pn-showcols")), _box(page.locator(".pn-search"))
    add = _box(page.locator('[data-pn-act="add"]'))
    assert search["x"] > chips["x"] + chips["width"]  # Filter right of the chips
    assert add["y"] >= search["y"] + search["height"] - 1  # Add new under Filter
    assert abs((add["x"] + add["width"]) - (search["x"] + search["width"])) < 1  # right edges


def test_process_opens_the_card_a_link_names(page: Page) -> None:
    """Ruling 65: #gate-<key> (the gate page's Set on Process →) and
    #outcome-<key> (an email's) open a card shut on a plain load, its stage
    with it, and bring it into view; an unknown name opens the page as
    usual. (#form is the first card, open already.)"""
    page.set_viewport_size({"width": 1300, "height": 900})
    page.goto(f"{EX}/process")

    def first(kind: str) -> str:
        keys = page.locator(f'.pc-item[data-item="{kind}"]').evaluate_all(
            "els => els.map(e => e.dataset.key)"
        )
        # A group's second gate: its first is shown on load (rung 7b).
        return keys[1] if kind == "gate" else keys[0]

    for kind in ("gate", "outcome"):
        key = first(kind)
        item = page.locator(f'.pc-item[data-key="{key}"]')
        page.goto(f"{EX}/panels")
        page.goto(f"{EX}/process")
        # A group's gate after its first is shut on a plain load; an item
        # alone in its stage opens (each outcome is, since segment AD2Z).
        if kind == "gate":
            assert item.get_attribute("data-open") is None, kind
        page.goto(f"{EX}/panels")
        page.goto(f"{EX}/process#{kind}-{key}")  # as the gate page's and Emails' links
        expect(item).to_have_attribute("data-open", "")
        expect(item).to_be_in_viewport()
    # A name Process does not know opens the page as usual, nothing opened.
    page.goto(f"{EX}/panels")
    page.goto(f"{EX}/process")
    plain = page.locator(".pc-item[data-open]").count()
    page.goto(f"{EX}/panels")
    page.goto(f"{EX}/process#gate-nosuch")
    expect(page.locator(".pc-item[data-open]")).to_have_count(plain)


def test_no_page_scrolls_sideways_on_a_phone(page: Page) -> None:
    """AD1U Item 2: at 390px a wide table scrolls inside its card; a visually
    hidden header label must not widen the page past it."""
    page.set_viewport_size({"width": 390, "height": 900})
    for path in (
        f"{EX}/panels",
        f"{ORIGIN}/applydesk/admin/exercises",
        f"{EX}/dossiers",
        f"{ORIGIN}/applydesk/operator/exercises",
    ):
        page.goto(path)
        wide = page.evaluate("document.documentElement.scrollWidth")
        assert wide <= 390, (path, wide)


def test_a_gates_button_is_in_view_on_a_phone(page: Page) -> None:
    """Author, 2026-12-31: Evaluations' Gates table put it off the edge."""
    page.set_viewport_size({"width": 390, "height": 900})
    page.goto(f"{EX}/evaluations")
    rows = page.locator("[data-gate]")
    assert rows.count()
    # A long word in a gate's name breaks rather than run over its type.
    rows.first.locator("strong").evaluate("el => el.textContent = 'Recommendations'")
    name = rows.first.locator("td").first
    assert name.evaluate("el => el.scrollWidth <= el.clientWidth")
    for row in rows.all():
        button = row.get_by_role("link", name="Review Robin card →").bounding_box()
        card = page.locator(".ev-gates").bounding_box()
        assert button and card and button["x"] + button["width"] <= card["x"] + card["width"]
    table = page.locator(".table-wrap", has=page.locator(".ev-gates"))
    assert table.evaluate("el => el.scrollWidth <= el.clientWidth")


def test_an_applicants_results_are_ruled_off(page: Page) -> None:
    """Author, 2027-01-01: a line between results and above what follows; a
    double one between applications, and above what follows several."""
    page.goto(f"{ORIGIN}/applydesk/me")
    page.evaluate(
        """() => {
          const app = '<div class="me-app"><p>Application</p><p class="me-result">A</p>'
            + '<p class="me-result">B</p></div>', end = '<p class="end">Closed</p>';
          document.querySelector('main').innerHTML =
            `<section class="card one"><h2>Apply</h2>${app}${end}</section>`
            + `<section class="card two"><h2>Apply</h2>${app}${app}${end}</section>`;
        }"""
    )

    def lines(of: str) -> list[str]:
        return page.locator(of).evaluate_all(
            "els => els.map(e => getComputedStyle(e).borderTopStyle)"
        )

    assert lines(".one .me-result") == ["none", "solid"]
    assert lines(".one .me-app") == ["none"] and lines(".one .end") == ["solid"]
    assert lines(".two .me-app") == ["none", "double"] and lines(".two .end") == ["double"]
