"""The moves every walk of Apply Desk repeats, as functions of a page: for its
browser tests, and for a browser checklist's steps file
(`.claude/skills/browser-check/SKILL.md`), which imports them from here.

Each waits for what its move shows, so the next may follow at once. ``base``
is the host's address, without the ``/applydesk``."""

from __future__ import annotations

from playwright.sync_api import Locator, Page, expect

LOBBY = "/applydesk/operator/exercises"


def switch_to(page: Page, name: str) -> None:
    """Become another of the local directory's people, from the account menu."""
    page.locator("header details summary").last.click()
    with page.expect_navigation():
        page.get_by_text(f"Switch to {name}", exact=True).click()


def lobby_row(page: Page, name: str) -> Locator:
    """An exercise's row, with the Lobby open."""
    link = page.get_by_role("link", name=name, exact=True)
    return page.locator("tr[data-lb-row]").filter(has=link)


def open_exercise(page: Page, base: str, name: str) -> str:
    """An exercise's Home, from the Lobby; its address."""
    page.goto(base + LOBBY)
    lobby_row(page, name).get_by_role("link", name=name, exact=True).click()
    expect(page.get_by_role("heading", name=name, level=1)).to_be_visible()
    return page.url.split("#")[0].split("?")[0]


def my_page(home: str) -> str:
    """Where an applicant sees the exercise whose Home is at ``home``."""
    return home.replace("/operator/", "/me/")


def open_tab(page: Page, name: str) -> None:
    """Another of an exercise's pages, by its name in the row of tabs."""
    with page.expect_navigation():
        page.locator(".xnav").get_by_role("link", name=name, exact=True).click()


def answer(page: Page, question: str) -> Locator:
    """A question on the applicant's form."""
    return page.locator(".field").filter(has_text=question)


def stage(page: Page, name: str) -> Locator:
    """A stage's card on Process, opened."""
    card = page.locator("article.pc").filter(has_text=name).first
    if not card.locator("[data-pc='to']").is_visible():
        card.locator("[data-fc-toggle]").first.click()
    expect(card.locator("[data-pc='to']")).to_be_visible()
    return card


def set_end(page: Page, name: str, when: str) -> str:
    """Move a stage's *Ends*, ``2027-02-15T23:59``, and save; what it was."""
    ends = stage(page, name).locator("[data-pc='to']")
    was = ends.input_value()
    ends.fill(when)
    ends.press("Tab")
    page.get_by_role("button", name="Save", exact=True).last.click()
    expect(page.locator("[data-unsaved]")).to_be_hidden()  # or leaving the page would ask
    return was


def unlock(page: Page) -> None:
    """*Unlock*, on a page with one lock."""
    page.get_by_role("button", name="Unlock", exact=True).click()
    expect(page.get_by_role("button", name="Lock", exact=True)).to_be_visible()


def dossier(page: Page, who: str) -> Locator:
    """A row on Dossiers, by its applicant's name or its ID."""
    rows = page.locator("tbody tr").filter(has=page.locator("[data-ap-tick]"))
    return rows.filter(has=page.get_by_text(who, exact=True))


def close_exercise(page: Page, reason: str) -> None:
    """*Close exercise* on Home, with whatever is outstanding."""
    card = page.locator("[data-closing]")
    if card.locator("[data-closing-tick]").count():
        card.locator("[name=reason]").fill(reason)
        card.locator("[data-closing-tick]").check()
    with page.expect_navigation():
        card.get_by_role("button", name="Close exercise", exact=True).click()
    expect(page.locator("[data-closing-reopen]")).to_be_visible()
