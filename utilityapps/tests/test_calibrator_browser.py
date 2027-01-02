"""The Calibrator in a real Chromium (segment U6 rungs 5 and 6): the sample loads,
an arrow on a target recalculates and the New column follows, a typed
weight and the smoothing slider recalculate, the box and the slider stay
in step, search and the filter narrow the table, and the chart draws its
three lines; a typed tweak is outlined, kept across a setting change,
exported, and reset. Served through a ``TestClient`` behind a routed origin, as
the Admin page's browser test is. Without a Chromium build the test skips,
saying why; ``RRW_REQUIRE_BROWSER=1`` (set by CI) turns that skip into a
failure."""

from __future__ import annotations

import io
import os
import re
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from playwright.sync_api import Error, Page, Route, expect, sync_playwright

from utilityapps.tests._host import host_with

ORIGIN = "http://utilities.test"
PAGE = f"{ORIGIN}/utilities/calibrator/?sample=1"


@pytest.fixture
def client(utility_db: None) -> TestClient:
    return TestClient(host_with(("utilities",))[0])


@pytest.fixture
def page(client: TestClient) -> Iterator[Page]:
    def serve(route: Route) -> None:
        request = route.request
        response = client.request(
            request.method,
            request.url.removeprefix(ORIGIN),
            content=request.post_data_buffer,
            headers=request.headers,
        )
        route.fulfill(
            status=response.status_code, body=response.content, headers=dict(response.headers)
        )

    with sync_playwright() as playwright:
        try:
            browser = playwright.chromium.launch()
        except Error as exc:
            reason = f"Chromium could not launch: {exc.message.splitlines()[0]}"
            if os.environ.get("RRW_REQUIRE_BROWSER") == "1":
                pytest.fail(f"{reason}, and RRW_REQUIRE_BROWSER=1", pytrace=False)
            pytest.skip(reason)
        tab = browser.new_page(accept_downloads=True, viewport={"width": 1200, "height": 900})
        errors: list[str] = []
        tab.on("pageerror", lambda exc: errors.append(str(exc)))
        tab.route(f"{ORIGIN}/**", serve)
        yield tab
        browser.close()
        assert errors == [], f"page errors: {errors}"


def _state(page: Page, key: str) -> object:
    return page.evaluate(f"window.calibratorState().{key}")


def test_load_recalculate_and_narrow(page: Page) -> None:
    page.goto(PAGE)
    expect(page.locator("#cal-file-h")).to_have_text("sample_cohort.xlsx")
    expect(page.locator("#cal-rows tr")).to_have_count(60)
    expect(page.locator("#cal-showing")).to_have_text("Showing 60 of 60")
    expect(page.locator("#cal-chart path")).to_have_count(3)
    new_mean = page.locator('[data-figure="mean"] [data-new]')
    expect(new_mean).to_have_text("75.0")

    # An arrow raises the target; the recalculation moves New with it.
    page.get_by_role("button", name="Raise Mean by 1").click()
    expect(page.locator("#cal-mean")).to_have_value("76")
    expect(new_mean).to_have_text("76.0")

    # A typed weight recalculates too, and its share is redrawn.
    weight = page.locator('[data-weight="0"]')
    weight.fill("40")
    page.wait_for_function("window.calibratorState().result.figures.mean[2] !== null")
    expect(page.locator("#cal-weights")).to_contain_text(
        "Total 130%: each component counts as its share of the total"
    )
    page.wait_for_function("window.calibratorState().weights[0] === 40")

    # The smoothing box and slider stay in step, both ways.
    page.locator("#cal-slider").fill("0.2")
    expect(page.locator("#cal-smoothing")).to_have_value("0.20")
    page.locator("#cal-smoothing").fill("0.8")
    expect(page.locator("#cal-slider")).to_have_value("0.8")
    page.wait_for_function("window.calibratorState().settings.smoothing === 0.8")

    # An invalid setting is named beside its box, and the table stays put.
    page.locator("#cal-lower").fill("99")
    expect(page.locator("#cal-lower-err")).not_to_be_empty()
    page.locator("#cal-lower").fill("50")
    expect(page.locator("#cal-lower-err")).to_be_empty()

    # Search and the filter narrow the table.
    page.locator("#cal-search").fill("S1011")
    expect(page.locator("#cal-rows tr:visible")).to_have_count(1)
    expect(page.locator("#cal-showing")).to_have_text("Showing 1 of 60")
    page.locator("#cal-search").fill("")
    page.locator("#cal-filter").select_option("tweaked")
    expect(page.locator("#cal-showing")).to_have_text("Showing 0 of 60")
    assert _state(page, "tweaks") == {}


def test_tweak_reset_and_export(page: Page) -> None:
    page.goto(PAGE)
    reset = page.locator("#cal-reset")
    expect(reset).to_be_disabled()
    cell = page.locator('[data-cell="0:2"]')
    engine = cell.inner_text()
    value = "99" if engine != "99" else "98"
    # Typing into a selected cell starts the tweak with that digit.
    cell.focus()
    page.keyboard.type(value)
    page.keyboard.press("Enter")
    expect(cell).to_have_class(re.compile(r"\bcal-tweaked\b"))
    expect(cell).to_have_text(value)
    expect(reset).to_have_text("Reset tweaks (1)")
    expect(page.locator("#cal-rows tr").first).to_contain_text(
        f"Tweaked Exam; the engine's mark is {engine}"
    )
    page.locator("#cal-filter").select_option("tweaked")
    expect(page.locator("#cal-showing")).to_have_text("Showing 1 of 60")
    page.locator("#cal-filter").select_option("all")

    # A bad value is named and the box stays; Escape drops it.
    other = page.locator('[data-cell="1:0"]')
    other.click()
    box = other.locator("input")
    box.fill("101")
    box.press("Enter")
    expect(page.locator("#cal-error")).to_have_text("A mark is a whole number from 0 to 100.")
    box.press("Escape")
    expect(other.locator("input")).to_have_count(0)
    expect(reset).to_have_text("Reset tweaks (1)")

    # A setting change keeps the tweak; the export carries it.
    page.get_by_role("button", name="Raise Mean by 1").click()
    expect(page.locator('[data-figure="mean"] [data-new]')).not_to_have_text("75.0")
    expect(cell).to_have_text(value)
    with page.expect_download() as caught:
        page.locator("#cal-export-xlsx").click()
    download = caught.value
    assert download.suggested_filename == "sample_cohort_calibrated.xlsx"
    book = load_workbook(io.BytesIO(download.path().read_bytes()))
    first = [c.value for c in book["Calibrated"][3]]
    assert first[0] == "S1000" and first[6] == int(value)  # Exam-N

    # Reset asks first; Cancel keeps the tweak, Reset clears it.
    reset.click()
    expect(page.locator("#cal-reset-box")).to_contain_text(
        "Reset 1 tweak? The engine's marks come back."
    )
    page.locator("#cal-reset-box").get_by_role("button", name="Cancel").click()
    expect(reset).to_have_text("Reset tweaks (1)")
    reset.click()
    page.keyboard.press("Escape")  # Escape cancels too
    expect(reset).to_have_text("Reset tweaks (1)")
    expect(page.locator("#cal-reset-yes")).to_have_count(0)
    reset.click()
    page.locator("#cal-reset-yes").click()
    expect(reset).to_have_text("Reset tweaks (0)")
    expect(page.locator("#cal-said")).to_have_text("1 tweak reset.")
    assert page.evaluate("document.activeElement !== document.body")
    expect(cell).not_to_have_class(re.compile(r"\bcal-tweaked\b"))
    # The engine's mark has moved with the mean: the cell shows it again.
    page.wait_for_function("window.calibratorState().result.rows[0].final[2] !== " + value)
    now = page.evaluate("window.calibratorState().result.rows[0].engine[2]")
    expect(cell).to_have_text(str(now))


def test_keyboard_and_a_box_with_no_usable_value(page: Page) -> None:
    page.goto(PAGE)
    # One tab stop in the table; arrows move it, typing tweaks.
    expect(page.locator('#cal-rows td[tabindex="0"]')).to_have_count(1)
    first = page.locator('[data-cell="0:0"]')
    first.focus()
    page.keyboard.press("ArrowRight")
    expect(page.locator('[data-cell="0:1"]')).to_be_focused()
    page.keyboard.press("ArrowDown")
    expect(page.locator('[data-cell="1:1"]')).to_be_focused()
    expect(page.locator('#cal-rows td[tabindex="0"]')).to_have_count(1)
    page.keyboard.type("5")
    page.keyboard.press("Enter")
    cell = page.locator('[data-cell="1:1"]')
    expect(cell).to_have_text("5")  # at once, before the reply
    expect(cell).to_be_focused()
    expect(page.locator("#cal-reset")).to_have_text("Reset tweaks (1)")
    # Delete clears the tweak and keeps focus on the cell.
    page.keyboard.press("Delete")
    expect(page.locator("#cal-reset")).to_have_text("Reset tweaks (0)")
    expect(cell).to_be_focused()

    # A weight that is no number holds the export, and says why.
    weight = page.locator('[data-weight="1"]')
    weight.fill("")
    expect(page.locator("#cal-export-xlsx")).to_be_disabled()
    expect(page.locator("#cal-held")).to_contain_text("Essay: a weight is a number above zero.")
    weight.fill("30")
    expect(page.locator("#cal-export-xlsx")).to_be_enabled()
    expect(page.locator("#cal-held")).to_be_empty()


def test_the_slider_repairs_a_smoothing_box_with_no_usable_value(page: Page) -> None:
    page.goto(PAGE)
    page.locator("#cal-smoothing").fill("x")
    expect(page.locator("#cal-export-xlsx")).to_be_disabled()
    page.locator("#cal-slider").fill("0.3")
    expect(page.locator("#cal-smoothing")).to_have_value("0.30")
    expect(page.locator("#cal-smoothing-err")).to_be_empty()
    expect(page.locator("#cal-export-xlsx")).to_be_enabled()


def test_a_click_on_another_cell_commits_and_opens_it_in_one_go(page: Page) -> None:
    page.goto(PAGE)
    first = page.locator('[data-cell="0:0"]')
    first.click()
    first.locator("input").fill("1")
    second = page.locator('[data-cell="2:1"]')
    second.click()  # one click: the first box commits, the second opens
    expect(second.locator("input")).to_have_count(1)
    expect(second.locator("input")).to_be_focused()
    expect(page.locator("#cal-reset")).to_have_text("Reset tweaks (1)")
    second.locator("input").press("Escape")
    expect(page.locator('[data-cell="0:0"]')).to_have_text("1")


def test_the_column_headers_read_bottom_to_top(page: Page) -> None:
    page.goto(PAGE)
    turned = page.locator("#cal-head th.cal-turn")
    expect(turned).to_have_count(8)  # three marks and Overall, twice
    mode = turned.first.locator(".cal-sort").evaluate("b => getComputedStyle(b).writingMode")
    assert mode == "vertical-rl"
    assert turned.first.locator(".cal-sort").get_attribute("title") == "Quiz"


def test_an_open_reset_question_keeps_its_count_true(page: Page) -> None:
    page.goto(PAGE)
    for cell, value in (("0:0", "1"), ("1:0", "2")):
        page.locator(f'[data-cell="{cell}"]').focus()
        page.keyboard.type(value)
        page.keyboard.press("Enter")
    page.locator("#cal-reset").click()
    ask = page.locator("#cal-reset-ask")
    expect(ask).to_have_text("Reset 2 tweaks? The engine's marks come back.")
    page.locator('[data-cell="2:0"]').focus()
    page.keyboard.type("3")
    page.keyboard.press("Enter")
    expect(ask).to_have_text("Reset 3 tweaks? The engine's marks come back.")
    for cell in ("0:0", "1:0", "2:0"):
        page.locator(f'[data-cell="{cell}"]').focus()
        page.keyboard.press("Delete")
    expect(ask).to_have_count(0)  # nothing left to reset: the question closes


def test_a_reset_that_cannot_recalculate_keeps_the_last_good_figures(page: Page) -> None:
    page.goto(PAGE)
    cell = page.locator('[data-cell="0:0"]')
    cell.focus()
    page.keyboard.type("1")
    page.keyboard.press("Enter")
    expect(cell).to_have_text("1")
    overall = page.locator("#cal-rows tr").first.locator("td.cal-new").last
    expect(overall).not_to_have_text("")
    shown = overall.inner_text()
    page.locator("#cal-lower").fill("99")  # lower above upper: every reply is a 422
    expect(page.locator("#cal-lower-err")).not_to_be_empty()
    page.locator("#cal-reset").click()
    page.locator("#cal-reset-yes").click()
    page.wait_for_timeout(600)
    expect(cell).to_have_text("1")  # the marks and their overall agree
    expect(overall).to_have_text(shown)


def test_weights_read_as_percentages(page: Page) -> None:
    page.goto(PAGE)
    weights = page.locator("#cal-weights")
    expect(weights).to_contain_text("Total 100%")
    assert weights.inner_text().count("%") == 4  # one after each box, one in the total
    expect(page.locator("#cal-head th[colspan]").first).to_have_text("Current")


def _calcs(page: Page) -> list[str]:
    sent: list[str] = []
    page.on("request", lambda r: sent.append(r.url) if r.url.endswith("/calculate") else None)
    return sent


def test_the_chart_follows_the_slider_while_it_moves(page: Page) -> None:
    page.goto(PAGE)
    sent = _calcs(page)
    path = page.locator("#cal-chart path.cal-line-new")
    before = path.get_attribute("d")
    box = page.locator("#cal-slider").bounding_box()
    assert box is not None
    y = box["y"] + box["height"] / 2
    page.mouse.move(box["x"] + box["width"] * 0.5, y)
    page.mouse.down()
    for step in range(1, 11):  # drag left over about a second, still held
        page.mouse.move(box["x"] + box["width"] * (0.5 - step * 0.04), y)
        page.wait_for_timeout(100)
    assert len(sent) >= 3, sent  # recalculated as it moved, not once at the end
    expect(path).not_to_have_attribute("d", before or "")  # redrawn before release
    page.mouse.up()
    expect(page.locator("#cal-smoothing")).not_to_have_value("0.50")


def test_a_held_arrow_steps_and_recalculates_as_it_goes(page: Page) -> None:
    page.goto(PAGE)
    sent = _calcs(page)
    raise_mean = page.get_by_role("button", name="Raise Mean by 1")
    raise_mean.hover()
    page.mouse.down()
    page.wait_for_timeout(1000)
    assert len(sent) >= 2, sent  # live while held
    page.mouse.up()
    value = float(page.locator("#cal-mean").input_value())
    assert value >= 78, value  # stepped many times, not once
    # The last change is always sent: the shown result is for the final target.
    page.wait_for_function(f"window.calibratorState().result.figures.mean[1] === {value}")


def _stop_the_clock(page: Page) -> None:
    """The page's timers then move only by ``page.clock.run_for``. On a busy
    machine a real wait of 450 ms overran the next repeat, 40 ms on."""
    page.clock.install()
    page.goto(PAGE)
    page.clock.pause_at(page.evaluate("Date.now()") / 1000 + 60)


@pytest.mark.parametrize(("press_ms", "expected"), [(50, "76"), (450, "76")])
def test_a_press_steps_once_however_long_short_of_a_hold(
    page: Page, press_ms: int, expected: str
) -> None:
    """A quick click steps once; so does a slow one that only just becomes a
    hold (its first step comes at 400 ms), and the release adds nothing."""
    _stop_the_clock(page)
    page.get_by_role("button", name="Raise Mean by 1").hover()
    page.mouse.down()
    page.clock.run_for(press_ms)
    page.mouse.up()
    page.clock.run_for(500)  # past the 400 ms of a hold the release did not cancel
    expect(page.locator("#cal-mean")).to_have_value(expected)


def test_a_hold_ended_off_the_button_leaves_the_keyboard_working(page: Page) -> None:
    page.goto(PAGE)
    raise_mean = page.get_by_role("button", name="Raise Mean by 1")
    raise_mean.hover()
    page.mouse.down()
    page.wait_for_timeout(600)
    page.mouse.move(5, 5)  # off the button, then release: no click lands on it
    page.mouse.up()
    held = float(page.locator("#cal-mean").input_value())
    raise_mean.focus()
    page.keyboard.press("Enter")
    expect(page.locator("#cal-mean")).to_have_value(str(int(held + 1)))


def test_a_hold_that_leaves_and_comes_back_adds_no_step_on_release(page: Page) -> None:
    """A touch release fires pointerleave before its click; leaving and coming
    back with a mouse does the same. That click still belongs to the hold."""
    _stop_the_clock(page)
    raise_mean = page.get_by_role("button", name="Raise Mean by 1")
    box = raise_mean.bounding_box()
    assert box is not None
    cx, cy = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    page.mouse.move(cx, cy)
    page.mouse.down()
    page.clock.run_for(450)  # one step, at 400 ms
    page.mouse.move(5, 5)  # leave: the repeat stops
    page.clock.run_for(300)
    page.mouse.move(cx, cy)  # come back, then release on the button
    page.mouse.up()
    page.clock.run_for(300)
    expect(page.locator("#cal-mean")).to_have_value("76")
