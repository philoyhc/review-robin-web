"""What a published stage fixes, beyond Process, in a real Chromium
(segment AD1K rung 4): the Form builder read-only (AD-03), an opened
gate's cells on Dossiers (AD-04), blind review (AD-05) and a release
waiting on its emails (AD-21). Skips without a Chromium build, as
`test_form_browser.py`'s."""

from __future__ import annotations

import pytest
from playwright.sync_api import Dialog, Page

from applydesk import workflow
from applydesk.tests.test_form_browser import ORIGIN
from applydesk.tests.test_form_browser import page as page  # the fixture, re-exported

MODEL = f"{ORIGIN}/applydesk/operator/exercises/wa9juxbc2t"


def test_a_published_form_reads_but_does_not_change(page: Page) -> None:
    page.goto(f"{MODEL}/form")
    note = page.locator("[data-fb-fixed-note]")
    assert note.inner_text().startswith("Applications is published: revert it to draft")
    main = page.locator(".fb-main")
    editable = main.locator(
        "input:not([disabled]), select:not([disabled]), textarea:not([disabled])"
    )
    assert editable.count() == 0
    grip = main.locator("[data-fc-grip]").first
    assert grip.is_disabled()
    toggle = main.locator("#fb-cards [data-fc-toggle]").first
    toggle.click()  # its cards still open, to be read
    assert toggle.get_attribute("aria-expanded") == "true"
    assert page.locator("[data-fb-preview]").is_enabled()
    save = page.locator("[data-fb-save]")  # FA5: the Outline's Save too
    assert save.is_disabled() and "is published" in (save.get_attribute("title") or "")


def test_an_opened_gate_s_cells_stay_fixed_when_unlocked(page: Page) -> None:
    page.goto(f"{MODEL}/dossiers")
    page.locator("[data-ap-lock]").click()
    assert (
        page.locator('th[data-col="g1"]')
        .inner_text()
        .endswith("Fixed: its Review Robin session has opened")
    )
    chip = page.locator('[data-cell="g1"] [data-ap-adm]').first
    assert chip.is_disabled()
    assert (chip.get_attribute("title") or "").startswith("Its Review Robin session has opened")
    g3 = page.locator('[data-cell="g3"] [data-ap-adm]').first
    assert g3.is_enabled()  # not sent yet: its entries still move


def test_a_release_waits_on_its_emails_and_a_withdrawn_one_too(page: Page) -> None:
    page.goto(f"{MODEL}/dossiers")
    page.locator("[data-ap-lock]").click()
    selection = page.locator('[data-ap-release="Selection"]')
    assert selection.is_disabled()
    title = page.locator('th[data-col="o2"] .ap-rel').get_attribute("title") or ""
    assert title.startswith("Write its emails on Emails first: Selection: Outcome · Applicants")
    shortlisting = page.locator('[data-ap-release="Shortlisting"]')
    assert shortlisting.is_enabled()  # released already: it may be withdrawn
    shortlisting.click()
    ask = page.locator('[data-ap-ask="withdraw"]')
    assert ask.locator("h2").inner_text() == "Withdraw the release of Shortlisting?"
    ask.locator("[data-ap-ask-no]").click()
    assert shortlisting.is_checked()  # dismissed: still released


def test_blind_review_is_fixed_once_a_gate_s_stage_is_published(page: Page) -> None:
    page.goto(MODEL)
    card = page.locator("[data-details]")
    card.get_by_role("button", name="Unlock").click()
    blind = card.locator('[data-dt="blind"]')
    assert blind.is_disabled()
    assert (
        "fixed: a gate's Review Robin session has opened" in card.locator(".dt-check").inner_text()
    )


def test_a_withdrawn_release_waits_on_owed_emails(
    page: Page, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Codex: Shortlisting, released, with its emails now owed, may be
    withdrawn, but not released again until they are written."""
    monkeypatch.setitem(workflow._WRITTEN, "wa9juxbc2t", frozenset())
    page.goto(f"{MODEL}/dossiers")
    page.locator("[data-ap-lock]").click()
    shortlisting = page.locator('[data-ap-release="Shortlisting"]')
    shortlisting.click()  # withdrawn
    page.locator('[data-ap-ask="withdraw"] [data-ap-ask-reason]').fill("Too early")
    page.locator('[data-ap-ask="withdraw"] [data-ap-ask-yes]').click()
    assert not shortlisting.is_checked()
    said: list[str] = []

    def accept(d: Dialog) -> None:
        said.append(d.message)
        d.accept()

    page.once("dialog", accept)
    shortlisting.click()
    assert said and said[0].startswith("Write its emails on Emails first:")
    assert not shortlisting.is_checked()
