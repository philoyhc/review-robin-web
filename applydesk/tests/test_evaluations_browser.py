"""The gate pages under Evaluations in a real Chromium (segment AD1H):
the table sorted as Review Robin's, click and shift-click; and AD1G
rung 6b's operations by mode, each saved at once (segment AD2P rung 5).
Without a
Chromium build the test skips, saying why; ``RRW_REQUIRE_BROWSER=1``
(set by CI) turns that skip into a failure."""

from __future__ import annotations

import pytest
from playwright.sync_api import Locator, Page, Route, expect

from applydesk.tests.test_form_browser import page as page

ORIGIN = "http://applydesk.test"
MODEL = "wa9juxbc2t"
GATE3 = f"{ORIGIN}/applydesk/operator/exercises/{MODEL}/evaluations/g3"


def _badges(page: Page) -> list[str]:
    return page.locator("th.ev-sortable .ev-sort-badge").all_inner_texts()


def test_a_column_sorts_and_shift_adds_it_to_the_cascade(page: Page) -> None:
    """As Review Robin's tables (author, 2026-11-17): a click sorts, again
    reverses, again clears; shift-click adds a column to the cascade."""
    page.goto(GATE3)
    assert _badges(page) == ["↕", "↕", "↕", "↕"]
    page.get_by_role("link", name="Sort by Evaluator").click()
    assert page.url.endswith("?sort=evaluator#ev-table-card")
    assert _badges(page) == ["↕", "1↑", "↕", "↕"]
    page.get_by_role("link", name="Sort by Applicant").click(modifiers=["Shift"])
    assert "sort=evaluator%2Ccandidate" in page.url
    assert _badges(page) == ["2↑", "1↑", "↕", "↕"]
    rows = page.locator("#ev-table-card tbody tr")
    first = [rows.nth(i).locator("td").nth(1).inner_text() for i in range(4)]
    assert first == sorted(first, key=str.casefold)
    page.get_by_role("link", name="Sort by Evaluator").click()  # alone, up: replaces
    assert _badges(page) == ["↕", "1↑", "↕", "↕"]
    page.get_by_role("link", name="Sort by Evaluator").click()
    assert _badges(page) == ["↕", "1↓", "↕", "↕"]
    page.get_by_role("link", name="Sort by Evaluator").click()
    assert _badges(page) == ["↕", "↕", "↕", "↕"] and "sort=" not in page.url


# --- Each mode's operations, saved at once (segment AD2P rung 5) ---
def _saved_as(monkeypatch: pytest.MonkeyPatch, key: str, **changes: object) -> None:
    """The model exercise's gate ``key`` changed for one test (its mode,
    sources or Total), saved as Process saves it, which reconciles its
    pairs; and not sent, so its page takes changes."""
    from dataclasses import replace

    from applydesk import db, process_store, stages, workflow

    built = tuple(
        replace(st, columns=tuple(replace(c, **changes) if c.key == key else c for c in st.columns))
        for st in stages.plan_of(MODEL).stages
    )
    session = db.new_session()
    try:
        process_store.save(session, MODEL, built, process_store.revision(MODEL), None)
        session.commit()
    finally:
        session.close()
    # Not sent: whether it is Ready is derived (AD-33).
    monkeypatch.delitem(workflow._GATES[MODEL], key, raising=False)  # pyright: ignore[reportPrivateUsage]  -- a sample's state


def _row(page: Page, who: str, evaluator: str = "") -> Locator:
    rows = page.locator("#ev-table-card tbody tr", has_text=who)
    return rows.filter(has_text=evaluator).first if evaluator else rows.first


def _states(page: Page, who: str) -> list[str]:
    return (
        page.locator("#ev-table-card tbody tr", has_text=who)
        .locator("[data-ev-state]")
        .all_text_contents()
    )


def _counts(page: Page) -> str:
    return page.locator("[data-ev-counts]").inner_text()


def _saving(page: Page, button: Locator) -> None:
    """A click that saves: the page reloads on success (its load, since
    Playwright counts the script's history change as a navigation)."""
    with page.expect_event("load"):
        button.click()


def _add(page: Page, who: str, label: str = "") -> None:
    """+Pair for ``who``: the evaluator labelled ``label``, else the first
    offered."""
    page.get_by_role("button", name="+Pair").click()
    page.locator("[data-ev-add-who]").select_option(label=who)
    if label:
        page.locator("[data-ev-add-evaluator]").select_option(label=label)


def _offered(page: Page) -> list[str]:
    return page.locator("[data-ev-add-evaluator] option").all_inner_texts()


def test_a_dossier_is_approved_whole_and_taken_back_saved(page: Page) -> None:
    page.goto(GATE3)
    assert set(_states(page, "Kenji Russo")) == {"Suggested"}
    assert page.locator('[data-ev-act="discard"]').count() == 0  # nothing to discard
    _saving(page, _row(page, "Kenji Russo").get_by_role("button", name="Approve"))
    # Ruling 34: a dossier's evaluators are approved together.
    assert _states(page, "Kenji Russo") == ["Approved", "Approved"]
    page.reload()
    assert _states(page, "Kenji Russo") == ["Approved", "Approved"]
    # AD-25: a second click on Approved takes the approval back.
    approved = _row(page, "Kenji Russo").get_by_role("button", name="Approved")
    assert approved.get_attribute("aria-pressed") == "true"
    _saving(page, approved)
    assert set(_states(page, "Kenji Russo")) == {"Suggested"}


def test_approve_all_asks_first_while_a_dossier_is_short(page: Page) -> None:
    page.goto(GATE3)
    _saving(page, _row(page, "Kenji Russo").get_by_role("button", name="Remove"))
    assert _states(page, "Kenji Russo") == ["Short by 1"]
    asked: list[str] = []
    page.once("dialog", lambda d: (asked.append(d.message), d.dismiss())[1])
    page.get_by_role("button", name="Approve all").click()
    assert asked == ["Approve every pair? 1 dossier is still short of evaluators."]
    assert (
        "Approved" not in page.locator("#ev-table-card tbody [data-ev-state]").all_text_contents()
    )
    page.once("dialog", lambda d: d.accept())
    _saving(page, page.get_by_role("button", name="Approve all"))
    states = set(page.locator("#ev-table-card tbody [data-ev-state]").all_text_contents())
    assert states == {"Approved", "Short by 1"}
    assert page.get_by_role("button", name="Approve all").is_disabled()


def test_a_pair_is_removed_and_added_within_the_total(page: Page) -> None:
    """A dossier under the Total's min is short; one at its max takes no
    more; the head's counts and the load line follow every pair."""
    page.goto(GATE3)
    assert _counts(page) == "40 dossiers · 40 filled"
    assert not page.locator("[data-ev-add]").is_visible()  # closed until +Pair
    page.get_by_role("button", name="+Pair").click()
    page.get_by_role("button", name="Cancel").click()
    assert not page.locator("[data-ev-add]").is_visible()
    load = page.locator("[data-ev-load]").inner_text()
    gone = _row(page, "Kenji Russo").locator("td").nth(1).inner_text()
    _saving(page, _row(page, "Kenji Russo").get_by_role("button", name="Remove"))
    assert _states(page, "Kenji Russo") == ["Short by 1"]
    assert _counts(page) == "40 dossiers · 39 filled · 1 short"
    assert page.locator("[data-ev-load]").inner_text() != load
    kept = _row(page, "Kenji Russo").locator("td").nth(1).inner_text()
    # +Pair: Kenji's own evaluator is not offered again; another is.
    _add(page, "Kenji Russo")
    assert not [o for o in _offered(page) if o.startswith(kept + " ·")]
    fresh = next(o for o in _offered(page) if not o.startswith(gone + " ·"))
    page.locator("[data-ev-add-evaluator]").select_option(label=fresh)
    _saving(page, page.get_by_role("button", name="Add the pair"))
    assert _counts(page) == "40 dossiers · 40 filled"
    assert _row(page, "Kenji Russo", fresh.split(" ·")[0]).count() == 1
    # At its max, two: no third.
    _add(page, "Kenji Russo")
    page.get_by_role("button", name="Add the pair").click()
    assert page.locator("[data-ev-add-why]").inner_text() == (
        "Kenji Russo already has the most evaluators, 2."
    )
    page.locator("[data-ev-add-who]").press("Escape")
    assert not page.locator("[data-ev-add]").is_visible()


def test_an_assigned_gate_starts_empty_and_takes_pairs(
    page: Page, monkeypatch: pytest.MonkeyPatch
) -> None:
    _saved_as(monkeypatch, "g3", mode="assigned")
    page.goto(GATE3)
    assert _counts(page) == "40 dossiers · 0 filled · 40 short"
    assert _states(page, "Kenji Russo") == ["Not assigned"]
    _add(page, "Kenji Russo")
    _saving(page, page.get_by_role("button", name="Add the pair"))
    assert _states(page, "Kenji Russo") == ["Short by 1"]  # its None yet row gives way
    _add(page, "Kenji Russo")
    _saving(page, page.get_by_role("button", name="Add the pair"))
    assert _states(page, "Kenji Russo") == ["Assigned", "Assigned"]
    assert _counts(page) == "40 dossiers · 1 filled · 39 short"


def test_an_automatic_gate_is_edited_by_hand_never_re_run(
    page: Page, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Ruling 48: an Automatic fill is never re-made, only edited by hand:
    no Re-run, and +Pair and Remove as the other modes, saved."""
    _saved_as(monkeypatch, "g3", mode="automatic")
    page.goto(GATE3)
    assert page.get_by_role("button", name="Re-run").count() == 0
    assert page.get_by_role("button", name="+Pair").count() == 1
    assert page.get_by_role("button", name="Approve", exact=True).count() == 0
    _saving(page, _row(page, "Kenji Russo").get_by_role("button", name="Remove"))
    page.reload()
    assert _states(page, "Kenji Russo") == ["Short by 1"]


def test_a_source_s_min_and_max_hold_as_the_total_s(
    page: Page, monkeypatch: pytest.MonkeyPatch
) -> None:
    """As the server's fill: a dossier its second source gives fewer than
    that source's min is short, its Total met or not; +Pair stops at a
    source's max."""
    from applydesk.stages import Source, Total

    two = (Source("panel", "residential-staff", 1, 2), Source("panel", "current-ras", 1, 1))
    _saved_as(monkeypatch, "g3", sources=two, total=Total(2, 3))
    page.goto(GATE3)
    assert "short" not in _counts(page)
    _saving(page, _row(page, "Kenji Russo", "Current RAs").get_by_role("button", name="Remove"))
    assert set(_states(page, "Kenji Russo")) == {"Short"}
    assert _counts(page).endswith("· 1 short")
    _add(page, "Kenji Russo")
    ra = next(o for o in _offered(page) if o.endswith("· Current RAs"))
    page.locator("[data-ev-add-evaluator]").select_option(label=ra)
    _saving(page, page.get_by_role("button", name="Add the pair"))
    assert "short" not in _counts(page)
    # Under the Total's max of 3 once a staff member is off it, but at
    # Current RAs' max of 1.
    _saving(
        page, _row(page, "Kenji Russo", "Residential staff").get_by_role("button", name="Remove")
    )
    _add(page, "Kenji Russo")
    ra = next(o for o in _offered(page) if o.endswith("· Current RAs"))
    page.locator("[data-ev-add-evaluator]").select_option(label=ra)
    page.get_by_role("button", name="Add the pair").click()
    assert page.locator("[data-ev-add-why]").inner_text() == (
        "Kenji Russo already has the most from Current RAs, 1."
    )


def test_no_one_is_offered_to_review_themself(page: Page, monkeypatch: pytest.MonkeyPatch) -> None:
    """Gate 1's current RAs review every applicant but themselves: Aisha,
    an RA applying to return, is not offered for her own dossier."""
    from applydesk import workflow

    monkeypatch.delitem(workflow._GATES[MODEL], "g1")  # pyright: ignore[reportPrivateUsage]  -- not sent
    page.goto(GATE3.replace("g3", "g1"))
    _add(page, "Aisha Bello")
    # Her 29 reviewers are on it already: no one is left but herself, and
    # she is not offered.
    assert page.locator("[data-ev-add-evaluator] option").count() == 0
    page.get_by_role("button", name="Add the pair").click()
    assert page.locator("[data-ev-add-why]").inner_text() == "No one left to add from its panels."


def test_a_page_overtaken_by_another_change_is_told_to_reload(page: Page) -> None:
    from applydesk import db, pairs

    page.goto(GATE3)
    session = db.new_session()
    try:
        pairs.edit(session, MODEL, "g3", pairs.revision(MODEL, "g3"), "approve", None)
        session.commit()
    finally:
        session.close()
    _row(page, "Kenji Russo").get_by_role("button", name="Remove").click()
    assert page.locator("[data-ev-said]").inner_text() == (
        "Not saved: the pairs have changed since the page opened. Reload to see them."
    )
    page.reload()
    assert set(_states(page, "Kenji Russo")) == {"Approved"}


def test_a_flagged_dossier_says_why(page: Page) -> None:
    """Ruling 82: a hand-decided dossier a change left alone says why."""
    from datetime import UTC, datetime

    from sqlalchemy import select

    from applydesk import db
    from applydesk.models import Application, Dossier, Exercise, Gate, GateDossier

    page.goto(GATE3)
    key = _row(page, "Kenji Russo").get_attribute("data-ev-row")
    session = db.new_session()
    try:
        ex = session.scalars(select(Exercise).where(Exercise.public_id == MODEL)).one()
        gate = session.scalars(
            select(Gate).where(Gate.exercise_id == ex.id, Gate.key == "g3")
        ).one()
        dossier_id = session.scalars(
            select(Dossier.id)
            .join(Application, Application.id == Dossier.application_id)
            .where(Application.public_id == key)
        ).one()
        why = "Its evaluator left Current RAs"
        session.add(
            GateDossier(
                gate_id=gate.id, dossier_id=dossier_id, edited_at=datetime.now(UTC), flagged=why
            )
        )
        session.commit()
    finally:
        session.close()
    page.reload()
    assert _row(page, "Kenji Russo").locator("[data-ev-flag]").inner_text() == why


def test_ticked_rows_narrow_approve_to_their_dossiers(page: Page) -> None:
    """Author, 2026-11-19: ticks choose pairs; Approve then acts on the
    ticked rows' dossiers alone, its label saying so. Approval stays per
    dossier (ruling 34)."""
    page.goto(GATE3)
    approve = page.locator('[data-ev-act="approve-all"]')
    assert approve.inner_text() == "Approve all"
    _row(page, "Kenji Russo").locator("[data-ev-tick]").check()
    _row(page, "Aisha Rahman").locator("[data-ev-tick]").check()
    assert approve.inner_text() == "Approve ticked (2)"
    head = page.locator("[data-ev-tick-all]")
    assert head.evaluate("b => b.indeterminate") and not head.is_checked()
    _saving(page, approve)
    assert set(_states(page, "Kenji Russo")) == {"Approved"} == set(_states(page, "Aisha Rahman"))
    assert (
        page.locator("#ev-table-card tbody [data-ev-state]").all_text_contents().count("Approved")
        == 4
    )
    assert approve.inner_text() == "Approve all"  # ticks go with the reload
    head.check()
    assert head.is_checked() and not head.evaluate("b => b.indeterminate")
    assert (
        approve.inner_text() == f"Approve ticked ({page.locator('tbody [data-ev-tick]').count()})"
    )


def test_a_row_s_buttons_sit_at_its_end(page: Page) -> None:
    page.goto(GATE3)
    cell = _row(page, "Kenji Russo").locator("td.ev-acts")
    assert cell.evaluate("c => getComputedStyle(c).textAlign") == "right"
    assert cell.evaluate("c => c === c.parentElement.lastElementChild")


def test_approve_ticked_asks_first_when_a_ticked_dossier_is_short(page: Page) -> None:
    page.goto(GATE3)
    _saving(page, _row(page, "Kenji Russo").get_by_role("button", name="Remove"))
    _row(page, "Kenji Russo").locator("[data-ev-tick]").check()
    asked: list[str] = []
    page.once("dialog", lambda d: (asked.append(d.message), d.dismiss())[1])
    page.locator('[data-ev-act="approve-all"]').click()
    assert asked == ["Approve the ticked dossiers' pairs? 1 of them is still short of evaluators."]
    assert (
        "Approved" not in page.locator("#ev-table-card tbody [data-ev-state]").all_text_contents()
    )


def test_what_a_save_did_is_said_after_its_reload(page: Page) -> None:
    """The cold read: the reload keeps the status line's word, and focus
    goes back to the dossier acted on; a link cannot make it say more."""
    page.goto(GATE3)
    _saving(page, _row(page, "Kenji Russo").get_by_role("button", name="Approve"))
    expect(page.locator("[data-ev-said]")).to_have_text("Evaluators approved for Kenji Russo.")
    focused = page.evaluate("() => document.activeElement.closest('tr')?.dataset.evRow")
    assert focused == _row(page, "Kenji Russo").get_attribute("data-ev-row")
    assert "#" not in page.url
    page.goto(f"{GATE3}?offset=0#ev-done=anything:<b>x</b>")
    assert page.locator("[data-ev-said]").inner_text() == ""


def test_release_works_once_no_dossier_is_entered(
    page: Page, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Codex on #4356: with every dossier gone from the gate, the kept
    ones' Release still posts, and the page says why when it is refused."""
    from applydesk import routes_operator

    monkeypatch.setattr(routes_operator.stages, "assignments", lambda _e, _g: ([], []))
    monkeypatch.setattr(
        routes_operator.pairs_store,
        "departed",
        lambda _e, _g: (("AD-0001", "No longer entered at this gate", 2),),
    )
    posted: list[str] = []

    def refuse(route: Route) -> None:
        posted.append(route.request.post_data or "")
        route.fulfill(status=409, json={"error": "Not released.", "key": "stale"})

    page.route("**/evaluations/g3/pairs", refuse)
    page.goto(GATE3)
    page.get_by_role("button", name="Release AD-0001's pairs").click()
    expect(page.locator("[data-ev-said]")).to_have_text("Not released.")
    assert '"op": "release"' in posted[0].replace('":"', '": "')
