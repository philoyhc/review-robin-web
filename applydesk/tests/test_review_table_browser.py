"""The evaluator's table of dossiers in a real Chromium: its headers sort,
its search and filter narrow it, and a phone shows it without scrolling
sideways. Without a Chromium build the tests skip, saying why."""

from __future__ import annotations

import pytest
from playwright.sync_api import Page, expect

from applydesk import gate, routes_me
from applydesk.tests.test_evaluator_access import _identity
from applydesk.tests.test_form_browser import page as page
from applydesk.tests.test_review_table import EX, _found, _release

URL = f"http://applydesk.test/applydesk/me/exercises/{EX}"


@pytest.fixture(autouse=True)
def _reviewed(monkeypatch: pytest.MonkeyPatch, page: Page) -> None:
    """Every dossier of Gate 1, opened again by Shortlisting."""
    who = _identity("divya.petrova@example.edu")
    monkeypatch.setattr(gate, "current_identity", lambda request: who)
    monkeypatch.setattr(routes_me, "current_identity", lambda request: who)
    monkeypatch.setattr(routes_me.evaluators, "listed", lambda e, i: ((), _found("g1")))
    _release(monkeypatch, "o1")
    page.goto(URL)


def _column(page: Page, n: int) -> list[str]:
    texts = page.locator(f"[data-rv-row]:visible td:nth-child({n})").all_inner_texts()
    return [t.strip().lower() for t in texts]


def test_each_header_sorts_then_reverses(page: Page) -> None:
    for n, label in ((1, "Name"), (2, "Email"), (4, "Dossier ID")):
        button = page.locator("[data-rv-sort]", has_text=label)
        head = page.locator(f"[data-rv] th:nth-child({n})")
        if n == 1:  # it opens by name
            expect(head).to_have_attribute("aria-sort", "ascending")
        else:
            button.click()
            expect(head).to_have_attribute("aria-sort", "ascending")
            assert _column(page, n) == sorted(_column(page, n))
        button.click()
        expect(head).to_have_attribute("aria-sort", "descending")
        expect(button).to_contain_text("1↓")
        assert _column(page, n) == sorted(_column(page, n), reverse=True)
    assert page.locator('[data-rv] th[aria-sort="none"]').count() == 3


def test_a_result_sorts_in_the_outcome_s_order_then_by_name(page: Page) -> None:
    names = _column(page, 1)
    page.locator("[data-rv-sort]", has_text="Shortlisting").click()
    values = _column(page, 3)
    order = ["re-appointment", "interview", "not shortlisted", "—"]
    assert values == sorted(values, key=order.index) and len(set(values)) > 2
    first = _column(page, 1)[: values.count("re-appointment")]
    assert first == [n for n in names if n in first]


def test_search_and_filter_narrow_together(page: Page) -> None:
    rows, shown = page.locator("[data-rv-row]:visible"), page.locator("[data-rv-shown]")
    total = rows.count()
    search = page.locator("[data-rv-search]")
    for words in ("AISHA BELLO", "aisha.bello@", "p3bd7kq2wx"):
        search.fill(words)
        expect(rows).to_have_count(1)
    expect(shown).to_have_text(f"Showing 1 of {total}")
    search.fill("aisha")
    some = rows.count()
    page.locator("[data-rv-filter]").select_option("Interview")
    assert 0 < rows.count() < some
    assert set(_column(page, 3)) == {"interview"}
    search.fill("nobody at all")
    expect(shown).to_have_text(f"Showing 0 of {total}")


def test_back_from_a_dossier_the_rows_match_the_search(page: Page) -> None:
    page.locator("[data-rv-search]").fill("aisha")
    page.goto("http://applydesk.test/applydesk/me")
    page.go_back()
    typed = page.locator("[data-rv-search]").input_value()
    rows = page.locator("[data-rv-row]")
    found = [f for f in rows.evaluate_all("rs => rs.map(r => r.dataset.find)") if typed in f]
    assert page.locator("[data-rv-row]:visible").count() == len(found) > 0


def test_a_phone_puts_the_email_and_id_under_the_name(page: Page) -> None:
    page.set_viewport_size({"width": 390, "height": 844})
    wrap = page.locator(".me-rv-wrap")
    assert wrap.evaluate("e => e.scrollWidth <= e.clientWidth")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    row = page.locator("[data-rv-row]").first
    assert row.locator("td:visible").count() == 2
    under = page.locator(".me-rv-under")
    expect(under.first).to_contain_text("@example.edu")
    # An email too long for its column breaks before its @, never mid-word.
    lines = under.evaluate_all(
        """es => es.map(e => {
          const r = document.createRange();
          r.selectNodeContents([...e.childNodes].find(n => (n.data || "").startsWith("@")));
          return r.getClientRects().length;
        })"""
    )
    assert set(lines) == {1}


def test_no_result_is_a_choice_and_two_tables_stay_apart(
    monkeypatch: pytest.MonkeyPatch, page: Page
) -> None:
    both = (_found("g1", "g2"),)
    monkeypatch.setattr(routes_me.evaluators, "listed", lambda e, i: ((), *both))
    _release(monkeypatch, "o1", "o2")
    page.goto(URL)
    first, second = page.locator("[data-rv]").first, page.locator("[data-rv]").nth(1)
    total = second.locator("[data-rv-row]:visible").count()
    first.locator("[data-rv-search]").fill("aisha")
    first.locator("[data-rv-filter]").nth(1).select_option("No result")
    first.locator("[data-rv-sort]", has_text="Email").click()
    assert 0 < first.locator("[data-rv-row]:visible").count() < total
    assert second.locator("[data-rv-row]:visible").count() == total
    expect(second.locator("th").first).to_have_attribute("aria-sort", "ascending")
