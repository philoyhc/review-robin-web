"""`tools/page_survey.py` in a real Chromium: what it calls a difference between
two versions of a page, what it does not, and which pages it reaches."""

from __future__ import annotations

import sys
from collections.abc import Callable
from pathlib import Path

import pytest
from playwright.sync_api import Browser, Page, Route

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))

import page_survey
from page_survey import EACH_KIND, MEASURE, ORDER, NotReached, compare, differences, kind, survey

LONG = "A long paragraph. " * 10
PAGE = f"""<title>Grants</title><style>.card{{margin:10px 0;padding:8px;color:#111}}
.chips{{display:contents}} .tag::before{{content:"*"}} .off{{visibility:hidden}}</style>
<section class="card"><h2>Grants</h2><p>Closes 2 Jan, 09:46</p></section>
<section class="card"><p>Apply</p><button>Save</button></section>
<p>{LONG}You may apply</p><a href="/apply">Form</a><input value="Ann">
<input type="checkbox"><div class="chips">bare</div>
<select><option selected>One</option><option>Two</option></select>
<div class="chips"><i>Chip</i></div><b class="tag">Tag</b><div class="off">
<u style="visibility:visible">Seen</u></div>"""


def _differ(browser: Browser, *changes: tuple[str, str]) -> dict[str, list[str]]:
    page = browser.new_page()
    page.set_content(PAGE)
    was = page.evaluate(MEASURE, [])
    now = PAGE
    for old, new in changes:
        assert now.count(old) >= 1, old
        now = now.replace(old, new)
    page.set_content(now)
    found = differences(was, page.evaluate(MEASURE, []))
    page.close()
    return found


@pytest.mark.parametrize(
    ("old", "new", "said"),
    [
        ("09:46", "18:07", ""),
        ("<h2>", '<h2 style="position:relative;top:1px">', ""),
        ("margin:10px 0", "margin:14px 0", "px down"),
        ("color:#111", "color:#222", "section: color rgb(17, 17, 17) to rgb(34, 34, 34)"),
        ("<p>Apply</p>", "<p>Apply now</p>", "p “Apply” became “Apply now”"),
        ("You may apply", "You not apply", "paragraph. You may apply” became “"),
        ("<button>", "<button disabled>", "disabled none to yes"),
        ("<button>Save</button>", "", "gone: button “Save”"),
        ("<p>Apply</p><button>Save</button>", "<button>Save</button><p>Apply</p>", ORDER),
        ("<p>Apply</p>", "<p>Apply</p><p hidden>Not shown</p>", ""),
        ('"/apply"', '"/other"', "link /apply to /other"),
        ('"Ann"', '"Bob"', "value Ann to Bob"),
        ("selected>One</option><option>", ">One</option><option selected>", "chosen One to Two"),
        ("<i>", '<i style="color:red">', "i: color"),
        ("<u style=", '<u style="color:red;visibility:visible" data-x=', "u: color"),
        ('content:"*"', 'content:"*";color:red', "b: ::before"),
        ("<h2>", '<h2 style="font-family:serif">', "h2: fontFamily"),
        ("<h2>", '<h2 style="border-left:1px solid red">', "h2: borderLeft none to 1px solid"),
        ('value="Ann"', 'value="Ann" placeholder="Name"', "placeholder none to Name"),
        ('type="checkbox"', 'type="checkbox" checked', "checked none to yes"),
        (">bare", ">bare words", "div “bare” became “bare words”"),
        ("<h2>", '<h2 style="text-transform:uppercase">', "textTransform none to uppercase"),
    ],
)
def test_what_counts_as_a_difference(browser: Browser, old: str, new: str, said: str) -> None:
    found = _differ(browser, (old, new))
    assert (said in "|".join(found)) if said else not found, found


def test_one_difference_does_not_hide_another(browser: Browser) -> None:
    found = _differ(
        browser,
        ("<h2>Grants</h2>", "<h2>Grants open</h2>"),
        ("<p>Apply</p><button>", '<button style="color:red">'),
        ("Save</button>", "Save</button><p>Apply</p>"),
        ("<b class", '<b style="opacity:0.5" class'),
    )
    said = "|".join(found)
    for one in ("h2 “Grants” became “Grants open”", ORDER, "button: color", "b: opacity 1 to 0.5"):
        assert one in said, found


def test_new_words_or_a_new_wrapper_do_not_hide_a_new_style(browser: Browser) -> None:
    found = _differ(browser, ("<button>Save", '<button style="color:red">Send'))
    assert "button “Save” became “Send”" in found
    assert any(what.startswith("button: color") for what in found), found
    found = _differ(browser, ("<h2>Grants</h2>", '<div><h2 style="color:red">Grants</h2></div>'))
    assert "new: div" in found and any(what.startswith("h2: color") for what in found), found


def test_an_inherited_style_is_told_once(browser: Browser) -> None:
    found = _differ(browser, ("<section ", '<section style="color:red" '))
    assert list(found.values()) == [["section", "section"]], found


def test_a_box_that_grew_is_told_though_something_in_it_moved(browser: Browser) -> None:
    found = _differ(
        browser,
        ("<h2>", '<h2 style="position:relative;top:9px">'),
        (".card{", ".card{width:900px;"),
    )
    said = "|".join(found)
    assert "h2: +9px down" in said and "px wide" in said, found


def test_a_change_is_told_where_it_starts_and_not_again_for_its_effects(browser: Browser) -> None:
    found = _differ(browser, ("<h2>", '<h2 style="margin-top:60px">'))
    assert [what for what in found if "px" in what] == list(found) and len(found) == 1, found
    assert "px down" in next(iter(found))


def _serve(route: Route, home: str) -> None:
    path = route.request.url.removeprefix("http://app")
    if path == "/":
        route.fulfill(content_type="text/html", body=home)
    elif path.startswith(("/x/", "/tabs")):
        route.fulfill(content_type="text/html", body=f"<title>One {path[3:]}</title><p>{path}</p>")
    elif path == "/gone":
        route.fulfill(status=404, content_type="text/html", body="no")
    else:
        raise AssertionError(f"{path} was asked for")


Look = Callable[[str], page_survey.Survey]


@pytest.fixture
def look(browser: Browser, tmp_path: Path) -> Look:
    """Surveys a site whose home page has these links."""

    def _look(body: str) -> page_survey.Survey:
        context = browser.new_context()
        context.route("**/*", lambda route: _serve(route, f"<title>Home</title>{body}"))
        page: Page = context.new_page()
        try:
            return survey(page, "http://app", ["/"], tmp_path)
        finally:
            context.close()

    return _look


def _links(*addresses: str) -> str:
    return "".join(f'<a href="{one}">{one[-5:]}</a> ' for one in addresses)


def test_pages_are_measured_and_what_is_left_is_said(look: Look) -> None:
    assert kind("/a/9k2mfr3pq8/edit?y=2&x=1#y") == "/a/*/edit?x&y"
    many = [f"/x/{letter}1" for letter in "abcde"]
    found = look(_links(*many, "/gone", "/out/switch", "http://other/"))
    asked = look(_links("/tabs?tab=a", "/tabs?tab=b", "/tabs?tab=a&return_to=/x"))
    assert [name.split(" ")[0] for name in asked.pages] == ["/", "/tabs?tab"]
    assert asked.left == ["/tabs?tab: 1 more of this kind"]
    assert len(found.pages) == 1 + EACH_KIND
    assert found.left == [
        "/gone: it answered 404",
        f"/x/*: {5 - EACH_KIND} more of this kind",
        "/out/switch: a file, or another person",
    ]
    assert all(file.is_file() for one in found.pages.values() for file in one.pictures.values())


def test_a_survey_that_cannot_start_is_not_a_clean_one(browser: Browser, tmp_path: Path) -> None:
    context = browser.new_context()
    context.route("**/*", lambda route: _serve(route, ""))
    with pytest.raises(NotReached, match="/gone answered 404"):
        survey(context.new_page(), "http://app", ["/gone"], tmp_path)
    context.close()


def test_a_list_in_another_order_leads_to_the_same_pages(look: Look) -> None:
    rows = [
        f'<a href="/x/{i}{n}">{n}</a>' for i, n in enumerate(["Ash", "Box", "Elm", "Fir", "Yew"])
    ]
    found = [look("".join(order)) for order in (rows, rows[::-1])]
    reached = [{one.address for one in each.pages.values()} for each in found]
    assert reached[0] == reached[1] == {"/", "/x/0Ash", "/x/1Box", "/x/2Elm"}


def test_ids_that_differ_between_two_runs_are_not_a_difference(look: Look) -> None:
    body = '<a href="/x/{0}">{0}</a><p>Dossier {0}</p><code>{1}</code><p>{1}</p>'
    was = look(body.format("abcdefghjk", "mnpqrstuvw"))
    now = look(body.format("wwwwwwwwww", "jjjjjjjjjj"))
    assert compare(was, now) == (["/ (Home)", "/x/* (One 0000000000)"], [], [])


def test_a_change_at_the_narrow_width_alone_is_found(look: Look) -> None:
    style = "<style>@media (max-width:800px){p{color:%s}}</style><p>Words</p>"
    _, found, _ = compare(look(style % "red"), look(style % "blue"))
    assert [str(one) for one in found] == ["At 700px, p: color rgb(255, 0, 0) to rgb(0, 0, 255)"]


def test_a_change_at_the_wide_width_alone_is_found(look: Look) -> None:
    style = "<style>@media (min-width:800px){p{color:%s}}</style><p>Words</p>"
    same, (one,), _ = compare(look(style % "red"), look(style % "blue"))
    assert one.width == 1280 and not same


def test_what_only_the_narrow_width_adds_is_told_at_that_width(look: Look) -> None:
    body = (
        "<style>p{color:%s}@media (max-width:800px){i{color:%s}}</style><p>One</p><p><i>Two</i></p>"
    )
    was, now = look(body % ("red", "red")), look(body % ("red", "blue"))
    _, (one,), _ = compare(was, now)
    assert one.width == 700 and one.pages == {"/ (Home)": ["i “Two”"]}


def test_the_survey_stops_at_its_limit_and_says_so(
    look: Look, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(page_survey, "MOST", 2)
    found = look(_links("/x/a1", "/x/b1", "/x/c1"))
    assert len(found.pages) == 2 and found.left == ["2 links, past 2 pages"]


def test_the_same_change_on_many_pages_is_told_once_with_each_element(look: Look) -> None:
    was, now = (look("<p>Home</p>" + _links("/x/a1", "/x/b1")) for _ in range(2))
    for at, one in enumerate(now.pages.values()):
        for shape in one.shapes.values():
            next(part for part in shape if part["name"] == "p")["style"]["color"] = "red"
        assert at < 3
    _, (one,), _ = compare(was, now)
    assert one.pages["/ (Home)"] == ["p “Home”"] and len(one.pages) == 3
    del was.pages["/ (Home)"]
    assert compare(was, now)[2] == ["only now: / (Home)"]
