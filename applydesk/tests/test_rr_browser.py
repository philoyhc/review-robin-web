"""The Review Robin card in a real Chromium (segment AD1M rung 4), its
steps saved on the server (segment AD2T) and Review Robin simulated. Skips without a Chromium
build, as `test_form_browser.py`'s."""

from __future__ import annotations

import re
from dataclasses import replace

import pytest
from playwright.sync_api import Locator, Page, expect
from sqlalchemy import select

from applydesk import db, stages
from applydesk.models import Exercise, Gate, GateTransfer
from applydesk.tests._timeline import patch_sample_timeline
from applydesk.tests.test_form_browser import ORIGIN
from applydesk.tests.test_form_browser import page as page  # the fixture, re-exported

EX = "wa9juxbc2t"
EVALUATIONS = f"{ORIGIN}/applydesk/operator/exercises/{EX}/evaluations"
INTERVIEW = f"{EVALUATIONS}/g3"  # Suggested, its pairs awaiting approval


def _card(page: Page) -> Locator:
    """The card, opened: it folds, shut on load (author, 2026-11-20)."""
    card = page.locator("#ev-rr")
    card.evaluate("c => { c.querySelector('[data-rr-fold]').open = true; }")
    return card


def _transfers(key: str = "g3") -> list[GateTransfer]:
    """The gate's transfers as stored (segment AD2T rung 4), oldest first."""
    session = db.new_session()
    try:
        ex = session.scalars(select(Exercise).where(Exercise.public_id == EX)).one()
        gate = session.scalars(select(Gate).where(Gate.exercise_id == ex.id, Gate.key == key)).one()
        rows = list(
            session.scalars(
                select(GateTransfer)
                .where(GateTransfer.gate_id == gate.id)
                .order_by(GateTransfer.id)
            )
        )
        session.expunge_all()
        return rows
    finally:
        session.close()


def _said(page: Page) -> Locator:
    """What the card last said. Read it through `expect`, which waits:
    a click's answer comes back by fetch, after the click returns."""
    return _card(page).locator("[data-rr-said]")


def _starts(prefix: str) -> re.Pattern[str]:
    return re.compile("^" + re.escape(prefix))


def _approve_all(page: Page) -> Locator:
    """Saved (segment AD2P rung 5): the page reloads, and its card is
    opened again."""
    with page.expect_event("load"):
        page.locator('[data-ev-act="approve-all"]').click()
    return _card(page)


def test_send_waits_for_approvals_then_is_kept_on_the_server(page: Page) -> None:
    page.on("dialog", lambda d: d.accept())
    page.goto(INTERVIEW)
    card = _card(page)
    send, resend = card.locator('[data-rr-act="send"]'), card.locator('[data-rr-act="resend"]')
    assert send.is_enabled() and resend.is_disabled()
    send.click()  # the approvals are owed
    expect(_said(page)).to_have_text("Not sent (invalid_setup): 40 dossiers to approve.")
    _approve_all(page)
    card = _card(page)
    send = card.locator('[data-rr-act="send"]')
    assert page.locator(".ev-head [data-gate-state]").text_content() == "Ready"
    send.click()
    expect(_said(page)).to_have_text(
        _starts("Sent (simulated): Review Robin would now hold a draft session")
    )
    expect(page.locator(".ev-head [data-gate-state]")).to_have_text("Sent")
    expect(card.locator("[data-rr-link]")).to_have_text("Linked; sent, its session not yet open")
    expect(card.locator("[data-rr-last]")).to_have_text(_starts("Sent "))
    expect(send).to_be_disabled()
    expect(card.locator('[data-rr-act="resend"]')).to_be_disabled()
    expect(card.locator("[data-rr-changed]")).to_be_hidden()
    # Kept on the server (segment AD2T rung 4): with this tab's storage
    # cleared, as another tab's would be, the page still reads it.
    page.evaluate("() => sessionStorage.clear()")
    page.reload()
    card = _card(page)
    assert page.locator(".ev-head [data-gate-state]").text_content() == "Sent"
    assert card.locator('[data-rr-act="send"]').is_disabled()
    # Evaluations' table says so too.
    page.goto(EVALUATIONS)
    row = page.locator('tr[data-gate="g3"]')
    assert row.locator("[data-gate-state]").text_content() == "Sent"
    assert [t.kind for t in _transfers()] == ["send"]


def test_a_change_since_sent_is_re_sent(page: Page) -> None:
    page.on("dialog", lambda d: d.accept())
    page.goto(INTERVIEW)
    _approve_all(page)
    card = _card(page)
    card.locator('[data-rr-act="send"]').click()
    expect(_said(page)).to_have_text(_starts("Sent (simulated)"))
    resend = card.locator('[data-rr-act="resend"]')
    card.locator("[data-rr-name]").fill("RA interviews 2026")
    expect(card.locator("[data-rr-changed]")).to_be_visible()
    expect(resend).to_be_enabled()
    resend.click()
    expect(_said(page)).to_have_text(_starts("Re-sent (simulated): the draft"))
    expect(card.locator("[data-rr-changed]")).to_be_hidden()
    expect(resend).to_be_disabled()
    # The files changing since (here the stored digest) marks it too.
    session = db.new_session()
    try:
        last = session.get(GateTransfer, _transfers()[-1].id)
        assert last is not None
        last.digest = "older"
        session.commit()
    finally:
        session.close()
    page.reload()
    card = _card(page)
    assert card.locator("[data-rr-changed]").is_visible()
    assert card.locator("[data-rr-name]").input_value() == "RA interviews 2026"


def test_a_taken_code_is_refused(page: Page) -> None:
    page.on("dialog", lambda d: d.accept())
    page.goto(INTERVIEW)
    _approve_all(page)
    card = _card(page)
    card.locator("[data-rr-code]").fill(f"{EX.upper()}-G1")
    card.locator('[data-rr-act="send"]').click()
    expect(_said(page)).to_have_text(
        f"Not sent (session_code_conflict): {EX.upper()}-G1 is Gate 1's session code."
        " Choose another."
    )
    card.locator("[data-rr-code]").fill("")
    card.locator('[data-rr-act="send"]').click()
    expect(_said(page)).to_contain_text("the session code must be 1 to 64 characters")


def test_an_opened_closed_or_detached_gate_sends_nothing(page: Page) -> None:
    base = f"{ORIGIN}/applydesk/operator/exercises/k7mfr3pq8z/evaluations"
    for n, why in (
        (1, "Opened in Review Robin"),
        (2, "Opened in Review Robin"),
        (3, "Detached: unlinked in Review Robin"),
    ):
        page.goto(f"{base}/g{n}")
        card = _card(page)
        # A detached gate's code is typed for a new session (segment AD6D).
        boxes = () if n == 3 else ("[data-rr-code]",)
        for sel in ('[data-rr-act="send"]', '[data-rr-act="resend"]', *boxes):
            el = card.locator(sel)
            assert el.is_disabled()
            assert (el.get_attribute("title") or "").startswith(why)


K7 = f"{ORIGIN}/applydesk/operator/exercises/k7mfr3pq8z/evaluations"


def test_pull_reads_progress_and_a_closed_session_s_final_pull_concludes(page: Page) -> None:
    """Ruling 57: a pull while the session is open reads progress only;
    once it has closed, *Pull final results* marks the gate *Results in*.
    Each is saved (segment AD2T rung 5), and the page reloads to show it."""
    page.goto(f"{K7}/g1")  # open, 2 of its 4 pairs reviewed (AD-32)
    card = _card(page)
    pull = card.locator('[data-rr-act="pull"]')
    assert pull.inner_text() == "Pull results" and pull.is_enabled()
    # The table starts shut, the actions above it in view (author, 2026-11-20),
    # its progress as last pulled.
    people = card.locator("[data-rr-people]")
    assert people.get_attribute("open") is None and pull.is_visible()
    assert " of " in (card.locator("[data-rr-done]").first.text_content() or "")
    with page.expect_event("load"):
        pull.click()
    card = page.locator("#ev-rr")
    assert card.locator("[data-rr-fold]").get_attribute("open") is not None
    assert people.get_attribute("open") is not None  # a pull opens what it filled
    expect(_said(page)).to_have_text(
        "Pulled (simulated): 2 of 4 reviewed; its session is still open."
    )
    assert page.locator(".ev-head [data-gate-state]").text_content() == "Sent"
    page.goto(f"{K7}/g2")  # closed, not pulled
    card = _card(page)
    pull = card.locator('[data-rr-act="pull"]')
    assert pull.inner_text() == "Pull final results"
    assert card.locator('[data-rr-act="invite"]').get_attribute("title") == "Its session has closed"
    with page.expect_event("load"):
        pull.click()
    card = page.locator("#ev-rr")
    expect(_said(page)).to_have_text(_starts("Results in (simulated): the gate is done."))
    assert page.locator(".ev-head [data-gate-state]").text_content() == "Results in"
    assert card.locator("[data-rr-link]").inner_text() == "Linked; its results are in"
    assert pull.is_disabled() and pull.get_attribute("title") == "Its results are in"
    done = card.locator("tr[data-rr-person]").first
    assert (
        done.locator("[data-rr-done]").inner_text()
        == done.locator("td").nth(1).inner_text() + " of " + done.locator("td").nth(1).inner_text()
    )
    # Saved, so Evaluations and another tab read it too.
    page.goto(K7)
    assert page.locator('tr[data-gate="g2"] [data-gate-state]').text_content() == "Results in"


def test_a_detached_gate_is_marked_concluded(page: Page) -> None:
    """Ruling 58: a detached gate is never pulled; the operator concludes it."""
    page.goto(f"{K7}/g3")
    card = _card(page)
    for act in ("pull", "invite", "remind"):
        btn = card.locator(f'[data-rr-act="{act}"]')
        assert btn.is_disabled()
        assert (btn.get_attribute("title") or "").startswith("Detached: unlinked in Review Robin")
    conclude = card.locator('[data-rr-act="conclude"]')
    assert conclude.is_visible() and conclude.is_enabled()
    with page.expect_event("load"):
        conclude.click()
    card = page.locator("#ev-rr")
    expect(_said(page)).to_have_text(
        _starts("Concluded: the gate's results are what was last pulled")
    )
    assert page.locator(".ev-head [data-gate-state]").text_content() == "Results in"
    assert card.locator('[data-rr-act="conclude"]').is_hidden()
    page.goto(f"{K7}/g1")
    assert _card(page).locator('[data-rr-act="conclude"]').is_hidden()


def test_invite_and_remind_show_the_email_first(page: Page) -> None:
    page.goto(f"{K7}/g1")
    card = _card(page)
    invite = card.locator('[data-rr-act="invite"]')
    invite.click()
    mail = card.locator("[data-rr-mail]")
    expect(mail).to_be_visible()
    expect(invite).to_have_attribute("aria-expanded", "true")
    expect(card.locator("[data-rr-mail-what]")).to_have_text(
        "Invite 2 evaluators to review in Review Robin"
    )
    body = card.locator("[data-rr-mail-body]")
    expect(body).to_contain_text("/reviewrobin/me")
    expect(body).to_contain_text("Sign in to Review Robin")
    card.locator('[data-rr-act="mail-cancel"]').click()
    expect(mail).to_be_hidden()
    expect(card.locator("[data-rr-invited]")).to_have_text("—")
    invite.click()
    card.locator('[data-rr-act="mail-send"]').click()
    expect(_said(page)).to_have_text("2 emails are queued. Messages says when each has gone.")
    expect(card.locator("[data-rr-invited]")).to_contain_text("2 evaluators, last on")
    expect(mail).to_be_hidden()
    invite.click()  # once each
    expect(_said(page)).to_contain_text("Everyone paired has been invited.")
    expect(mail).to_be_hidden()
    page.reload()
    card = _card(page)
    expect(card.locator("[data-rr-invited]")).to_contain_text("2 evaluators, last on")
    card.locator('[data-rr-act="remind"]').click()
    expect(card.locator("[data-rr-mail-what]")).to_contain_text("not yet done")
    expect(card.locator("[data-rr-mail-body]")).to_contain_text("still to finish")
    page.keyboard.press("Escape")
    expect(card.locator("[data-rr-mail]")).to_be_hidden()
    # A gate sent in the tab invites; it cannot remind until it opens.
    page.on("dialog", lambda d: d.accept())
    page.goto(INTERVIEW)
    card = _card(page)
    assert card.locator('[data-rr-act="invite"]').get_attribute("title") == "Not sent yet"
    card = _approve_all(page)
    card.locator('[data-rr-act="send"]').click()
    expect(card.locator('[data-rr-act="invite"]')).to_be_enabled()
    remind = card.locator('[data-rr-act="remind"]')
    expect(remind).to_be_disabled()
    expect(remind).to_have_attribute("title", "Its session has not opened")


def test_a_pair_saved_since_sent_marks_it_changed(page: Page) -> None:
    """The files are the pairs as saved (segment AD2P rung 5): a pair
    removed after the send changes them, so the card says so and
    Re-send sends them."""
    page.on("dialog", lambda d: d.accept())
    page.goto(INTERVIEW)
    _approve_all(page)
    card = _card(page)
    card.locator('[data-rr-act="send"]').click()
    expect(_said(page)).to_have_text(_starts("Sent (simulated)"))  # saved before the reload
    expect(card.locator("[data-rr-changed]")).to_be_hidden()
    with page.expect_event("load"):
        page.locator("#ev-table-card tbody tr").first.get_by_role("button", name="Remove").click()
    card = _card(page)
    assert card.locator("[data-rr-changed]").is_visible()
    assert card.locator('[data-rr-act="resend"]').is_enabled()


def test_a_detached_gate_keeps_what_was_last_reported(page: Page) -> None:
    page.goto(f"{K7}/g3")
    done = _card(page).locator("[data-rr-done]")
    assert done.count() and all(" of " in t for t in done.all_text_contents())


def test_a_scale_review_robin_would_refuse_is_never_sent(
    page: Page, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Segment AD2S, the cumulative read: publishing is not the only way
    out; a send or a re-send of a field Review Robin's import would
    refuse is refused here, by name."""
    model = stages._STAGES[EX]
    interviews = model[3]
    (g3,) = interviews.columns
    assert isinstance(g3, stages.Gate) and g3.fields
    bad = stages.Field("integer", "1", "5", "", scale=True)
    field = replace(g3.fields[0], field=bad)
    broken = replace(interviews, columns=(replace(g3, fields=(field, *g3.fields[1:])),))
    patch_sample_timeline(monkeypatch, EX, (*model[:3], broken, model[4]))
    page.on("dialog", lambda d: d.accept())
    page.goto(INTERVIEW)
    # A field Review Robin would refuse is refused before readiness.
    _card(page).locator('[data-rr-act="send"]').click()
    expect(_said(page)).to_have_text(
        f"Not sent (invalid_setup): field 1 ({field.label}) is a scale with no Step."
    )


def test_set_up_then_send_rosters_and_the_link_opens(page: Page) -> None:
    """Segment 23J (ruling 80): *Set up in Review Robin* before the gate is
    ready makes its session, *Open in Review Robin ↗* then opens it in a
    new tab, and *Send rosters* sends to the same transfer."""
    page.on("dialog", lambda d: d.accept())
    page.goto(INTERVIEW)
    card = _card(page)
    acts = card.locator(".rr-progress .rr-acts").first.locator("[data-rr-act]")
    assert acts.nth(0).inner_text() == "Set up in Review Robin"
    assert acts.nth(1).inner_text() == "Send rosters"
    set_up = card.locator('[data-rr-act="setup"]')
    assert set_up.is_enabled()
    assert card.locator("[data-rr-open] a").count() == 0  # nothing to open yet
    set_up.click()
    expect(_said(page)).to_have_text(
        _starts("Set up (simulated): Review Robin would now hold an empty draft")
    )
    expect(card.locator("[data-rr-link]")).to_have_text("Linked; set up, its rosters not yet sent")
    expect(card.locator("[data-rr-last]")).to_have_text(_starts("Set up "))
    link = card.locator("[data-rr-open] a")
    expect(link).to_have_count(1)
    assert link.get_attribute("target") == "_blank" and link.get_attribute("rel") == "noopener"
    # Straight to the session by its code (segment 23J, amended).
    code = card.locator("[data-rr-code]").input_value()
    assert (link.get_attribute("href") or "").endswith(
        f"/reviewrobin/operator/sessions/by-code/{code}"
    )
    expect(set_up).to_be_disabled()
    page.reload()  # kept on the server
    card = _card(page)
    assert card.locator('[data-rr-act="setup"]').is_disabled()
    assert card.locator("[data-rr-open] a").count() == 1
    card = _approve_all(page)
    card.locator('[data-rr-act="send"]').click()
    expect(_said(page)).to_have_text(_starts("Rosters sent (simulated): the draft"))
    # The rosters are the set-up draft's first update (`spec/handoffs.md` §6a).
    assert [(t.kind, t.status) for t in _transfers()] == [
        ("set_up", "created"),
        ("send", "updated"),
    ]


def test_a_set_up_with_no_code_is_refused(page: Page) -> None:
    page.goto(INTERVIEW)
    card = _card(page)
    card.locator("[data-rr-code]").fill("")
    card.locator('[data-rr-act="setup"]').click()
    expect(_said(page)).to_have_text(_starts("Not set up (invalid_package)"))
    expect(card.locator("[data-rr-open] a")).to_have_count(0)


def test_an_opened_gate_links_to_its_session_and_sets_nothing_up(page: Page) -> None:
    page.goto(f"{EVALUATIONS}/g1")
    card = _card(page)
    assert card.locator('[data-rr-act="setup"]').is_disabled()
    assert card.locator("[data-rr-open] a").count() == 1


def test_set_up_is_secondary_beside_send_rosters(page: Page) -> None:
    """Codex on #4227: one Primary per region (`spec/ui_elements.md` §6),
    *Send rosters*; *Set up in Review Robin* is Secondary."""
    page.goto(INTERVIEW)
    card = _card(page)
    assert "btn-secondary" in (card.locator('[data-rr-act="setup"]').get_attribute("class") or "")
    primaries = card.locator(".rr-progress .rr-acts").first.locator(".btn-primary")
    assert primaries.count() == 1 and primaries.first.get_attribute("data-rr-act") == "send"


def test_a_set_up_keeps_its_name_and_code_across_a_reload(page: Page) -> None:
    """Codex on #4228: the session's name and code chosen before *Set up*
    come back after a reload, so *Send rosters* sends them, not the
    defaults."""
    page.on("dialog", lambda d: d.accept())
    page.goto(INTERVIEW)
    card = _card(page)
    card.locator("[data-rr-name]").fill("Interviews, round 2")
    card.locator("[data-rr-code]").fill("RA-INT-2")
    card.locator('[data-rr-act="setup"]').click()
    expect(_said(page)).to_have_text(_starts("Set up (simulated)"))  # saved before the reload
    page.reload()
    card = _card(page)
    assert card.locator("[data-rr-name]").input_value() == "Interviews, round 2"
    assert card.locator("[data-rr-code]").input_value() == "RA-INT-2"
    card = _approve_all(page)
    card.locator('[data-rr-act="send"]').click()
    expect(_said(page)).to_have_text(_starts("Rosters sent (simulated)"))
    sent = _transfers()[-1]
    assert (sent.session_name, sent.session_code) == ("Interviews, round 2", "RA-INT-2")


def test_a_detached_gate_sets_up_a_new_session(page: Page) -> None:
    """Segment AD6D (ruling 58 amended): beside *Mark concluded*, *Set up in
    Review Robin* starts a new session, its code proposed with ``-2``; the
    page redraws it as set up, its rosters not yet sent."""
    page.goto(f"{K7}/g3")
    card = _card(page)
    setup = card.locator('[data-rr-act="setup"]')
    assert setup.is_enabled()
    assert card.locator('[data-rr-act="conclude"]').is_visible()
    code = card.locator("[data-rr-code]")
    assert code.is_enabled() and code.input_value() == "k7mfr3pq8z-g3-2"
    with page.expect_event("load"):
        setup.click()
    card = _card(page)
    expect(card.locator("[data-rr-link]")).to_have_text("Linked; set up, its rosters not yet sent")
    assert card.locator('[data-rr-act="conclude"]').is_hidden()
    assert card.locator("[data-rr-code]").input_value() == "k7mfr3pq8z-g3-2"
    assert card.locator('[data-rr-act="setup"]').is_disabled()
    assert page.locator(".ev-head [data-gate-state]").text_content() != "Detached"
    session = db.new_session()
    try:
        ex = session.scalars(select(Exercise).where(Exercise.public_id == "k7mfr3pq8z")).one()
        gate = session.scalars(
            select(Gate).where(Gate.exercise_id == ex.id, Gate.key == "g3")
        ).one()
        last = session.scalars(
            select(GateTransfer)
            .where(GateTransfer.gate_id == gate.id)
            .order_by(GateTransfer.id.desc())
        ).first()
        assert gate.rr_round == 2 and last is not None and last.session_round == 2
        assert (last.kind, last.session_code) == ("set_up", "k7mfr3pq8z-g3-2")
    finally:
        session.close()
