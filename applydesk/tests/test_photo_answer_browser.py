"""The photo answer's cropper in a real Chromium (segment AD4E rung 4): a
picture chosen shows in the frame, the frame it sends is the picture's
whole width at its ratio, the zoom narrows it, and *Save draft* keeps it.
Without a Chromium build the test skips, saying why;
``RRW_REQUIRE_BROWSER=1`` (set by CI) turns that skip into a failure."""

from __future__ import annotations

import os
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from playwright.sync_api import Error, Page, Route, sync_playwright

from applydesk.tests._host import host_with
from applydesk.tests.test_photo_answer import PHOTO, _held, _picture, _started, _url
from applydesk.tests.test_submissions import open_form as open_form  # the fixture

pytestmark = pytest.mark.usefixtures("applydesk_db")

ORIGIN = "http://applydesk.test"


@pytest.fixture
def page() -> Iterator[Page]:
    client = TestClient(
        host_with(("applydesk",))[0], follow_redirects=False
    )  # the save's 303 as sent

    def serve(route: Route) -> None:
        request = route.request
        headers = {
            k: v
            for k, v in request.headers.items()
            if k.lower() in ("content-type", "sec-fetch-site")
        }
        response = client.request(
            request.method,
            request.url.removeprefix(ORIGIN),
            content=request.post_data_buffer,
            headers=headers,
        )
        route.fulfill(
            status=response.status_code,
            body=response.content,
            headers={"content-type": response.headers.get("content-type", "text/html")},
        )

    with sync_playwright() as playwright:
        try:
            browser = playwright.chromium.launch()
        except Error as exc:
            reason = f"Chromium could not launch: {exc.message.splitlines()[0]}"
            if os.environ.get("RRW_REQUIRE_BROWSER") == "1":
                pytest.fail(f"{reason}, and RRW_REQUIRE_BROWSER=1", pytrace=False)
            pytest.skip(reason)
        tab = browser.new_page(viewport={"width": 1280, "height": 900})
        errors: list[str] = []
        tab.on("pageerror", lambda exc: errors.append(str(exc)))
        tab.context.route(f"{ORIGIN}/**", serve)
        yield tab
        browser.close()
        assert errors == [], f"page errors: {errors}"


def test_a_chosen_picture_is_framed_and_kept(page: Page, open_form: str) -> None:
    _, draft_id, _ = _started(open_form)
    page.goto(ORIGIN + _url(open_form, draft_id))
    field = page.locator(f'[data-ap-q="{PHOTO}"]')
    assert field.locator("[data-ap-tools]").is_hidden()
    field.locator('input[type="file"]').set_input_files(
        {"name": "me.jpg", "mimeType": "image/jpeg", "buffer": _picture()}
    )
    field.locator("[data-ap-win] img").wait_for()
    frame = field.locator("[data-ap-frame]")
    # An 800 x 1000 picture under a 4:5 frame: the whole picture, centered.
    cx, cy, width, angle = (float(v) for v in frame.input_value().split(","))
    assert (round(cx), round(cy), round(width), angle) == (400, 500, 800, 0.0)
    field.locator("[data-ap-zoom]").fill("2")
    assert round(float(frame.input_value().split(",")[2])) == 400
    # The save answers 303; a fulfilled redirect is not followed here, so
    # the reply is awaited rather than the next page.
    with page.expect_response(lambda r: r.request.method == "POST") as posted:
        page.get_by_role("button", name="Save draft").click()
    assert posted.value.status == 303
    held = _held(draft_id)[PHOTO]
    assert (held.file_name, held.width, held.height) == ("me.jpg", 480, 600)


#: The first picture the page makes decodes late: its load is held back
#: 800 ms, so a second picture chosen meanwhile has loaded first.
_SLOW_FIRST = """
(() => {
  const Real = window.Image;
  let made = 0;
  window.Image = function () {
    const img = new Real();
    if (++made === 1) {
      let handler = null;
      Object.defineProperty(img, "onload", { set(f) { handler = f; }, get() { return handler; } });
      img.addEventListener("load", () => setTimeout(() => handler && handler.call(img), 800));
    }
    return img;
  };
})();
"""


def test_a_picture_chosen_over_one_still_loading_keeps_its_frame(
    page: Page, open_form: str
) -> None:
    """Codex on cordware#246: a picture still decoding when another is
    chosen does not draw over it, so the frame sent is the second one's."""
    _, draft_id, _ = _started(open_form)
    page.add_init_script(_SLOW_FIRST)
    page.goto(ORIGIN + _url(open_form, draft_id))
    field = page.locator(f'[data-ap-q="{PHOTO}"]')
    upload = field.locator('input[type="file"]')
    upload.set_input_files({"name": "a.jpg", "mimeType": "image/jpeg", "buffer": _picture()})
    upload.set_input_files(
        {"name": "b.jpg", "mimeType": "image/jpeg", "buffer": _picture((1000, 800))}
    )
    field.locator("[data-ap-win] img").wait_for()
    page.wait_for_timeout(1500)  # past the first picture's late load
    cx, cy, _, _ = (float(v) for v in field.locator("[data-ap-frame]").input_value().split(","))
    assert (round(cx), round(cy)) == (500, 400)  # the 1000 x 800 picture's center


def test_the_cross_removes_a_kept_photo_at_save_and_undo_takes_it_back(
    page: Page, open_form: str
) -> None:
    """The author's browser check, 2026-12-12: the kept photo's thumbnail
    opens it full size, and an optional question's "×" marks it for removal
    at *Save draft*, with *Undo* until then (the checkbox it replaces sat on
    a line of its own)."""
    _, draft_id, _ = _started(open_form)
    url = ORIGIN + _url(open_form, draft_id)
    page.goto(url)
    field = page.locator(f'[data-ap-q="{PHOTO}"]')
    field.locator('input[type="file"]').set_input_files(
        {"name": "me.jpg", "mimeType": "image/jpeg", "buffer": _picture()}
    )
    field.locator("[data-ap-win] img").wait_for()
    with page.expect_response(lambda r: r.request.method == "POST"):
        page.get_by_role("button", name="Save draft").click()
    page.goto(url)
    field = page.locator(f'[data-ap-q="{PHOTO}"]')
    held, gone = field.locator("[data-ap-held]"), field.locator("[data-ap-gone]")
    link = held.locator(".ap-photo-thumb a")
    assert link.get_attribute("target") == "_blank" and link.get_attribute("href")
    assert gone.is_hidden()
    field.get_by_role("button", name="Remove this photo").click()
    assert held.is_hidden() and gone.is_visible()
    gone.get_by_role("button", name="Undo").click()
    assert held.is_visible() and gone.is_hidden()
    field.get_by_role("button", name="Remove this photo").click()
    with page.expect_response(lambda r: r.request.method == "POST") as posted:
        page.get_by_role("button", name="Save draft").click()
    assert posted.value.status == 303
    assert PHOTO not in _held(draft_id)


def test_a_refused_replacement_leaves_a_pending_removal_standing(
    page: Page, open_form: str
) -> None:
    """Codex on #4470: after "×", a file the field refuses (a GIF) must not
    cancel the removal; the save still removes the kept photo. One it
    accepts does cancel it."""
    _, draft_id, _ = _started(open_form)
    url = ORIGIN + _url(open_form, draft_id)
    page.goto(url)
    field = page.locator(f'[data-ap-q="{PHOTO}"]')
    chooser = field.locator('input[type="file"]')
    chooser.set_input_files({"name": "me.jpg", "mimeType": "image/jpeg", "buffer": _picture()})
    field.locator("[data-ap-win] img").wait_for()
    with page.expect_response(lambda r: r.request.method == "POST"):
        page.get_by_role("button", name="Save draft").click()
    page.goto(url)
    field = page.locator(f'[data-ap-q="{PHOTO}"]')
    chooser = field.locator('input[type="file"]')
    gone = field.locator("[data-ap-gone]")
    field.get_by_role("button", name="Remove this photo").click()
    chooser.set_input_files({"name": "no.gif", "mimeType": "image/gif", "buffer": b"GIF89a"})
    assert gone.is_visible()
    assert field.locator("[data-ap-remove-val]").input_value() == "1"
    chooser.set_input_files({"name": "new.jpg", "mimeType": "image/jpeg", "buffer": _picture()})
    field.locator("[data-ap-win] img").wait_for()
    assert gone.is_hidden()
    assert field.locator("[data-ap-remove-val]").input_value() == ""


def test_the_frames_cross_cancels_a_new_photo_and_keeps_the_old(page: Page, open_form: str) -> None:
    """The author's recheck, 2026-12-15: a new photo chosen over a kept one
    has a "×" on its frame, shown (not on hover); pressed, the frame empties
    and *Save draft* keeps the photo kept before."""
    _, draft_id, _ = _started(open_form)
    url = ORIGIN + _url(open_form, draft_id)
    page.goto(url)
    field = page.locator(f'[data-ap-q="{PHOTO}"]')
    field.locator('input[type="file"]').set_input_files(
        {"name": "first.jpg", "mimeType": "image/jpeg", "buffer": _picture()}
    )
    field.locator("[data-ap-win] img").wait_for()
    with page.expect_response(lambda r: r.request.method == "POST"):
        page.get_by_role("button", name="Save draft").click()
    page.goto(url)
    field = page.locator(f'[data-ap-q="{PHOTO}"]')
    field.locator('input[type="file"]').set_input_files(
        {"name": "second.jpg", "mimeType": "image/jpeg", "buffer": _picture()}
    )
    field.locator("[data-ap-win] img").wait_for()
    cancel = field.get_by_role("button", name="Cancel this photo")
    assert cancel.is_visible()
    cancel.click()
    assert field.locator("[data-ap-tools]").is_hidden()
    assert field.locator('input[type="file"]').evaluate("e => e.files.length") == 0
    with page.expect_response(lambda r: r.request.method == "POST"):
        page.get_by_role("button", name="Save draft").click()
    assert _held(draft_id)[PHOTO].file_name == "first.jpg"


def test_cancelling_a_new_photo_puts_back_a_pending_removal(page: Page, open_form: str) -> None:
    """The cold read: "×" on the kept photo, then a new one chosen, then
    the frame's cancel. The removal asked for first stands again, with its
    *Undo*, and *Save draft* removes the kept photo."""
    _, draft_id, _ = _started(open_form)
    url = ORIGIN + _url(open_form, draft_id)
    page.goto(url)
    field = page.locator(f'[data-ap-q="{PHOTO}"]')
    field.locator('input[type="file"]').set_input_files(
        {"name": "me.jpg", "mimeType": "image/jpeg", "buffer": _picture()}
    )
    field.locator("[data-ap-win] img").wait_for()
    with page.expect_response(lambda r: r.request.method == "POST"):
        page.get_by_role("button", name="Save draft").click()
    page.goto(url)
    field = page.locator(f'[data-ap-q="{PHOTO}"]')
    gone = field.locator("[data-ap-gone]")
    field.get_by_role("button", name="Remove this photo").click()
    field.locator('input[type="file"]').set_input_files(
        {"name": "new.jpg", "mimeType": "image/jpeg", "buffer": _picture()}
    )
    field.locator("[data-ap-win] img").wait_for()
    assert gone.is_hidden()
    field.get_by_role("button", name="Cancel this photo").click()
    assert gone.is_visible()
    assert field.locator("[data-ap-remove-val]").input_value() == "1"
    with page.expect_response(lambda r: r.request.method == "POST"):
        page.get_by_role("button", name="Save draft").click()
    assert PHOTO not in _held(draft_id)
