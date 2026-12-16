"""A real gate's Review Robin step in a real Chromium (segment AD6 rung 2):
the tab opens during the click on Review Robin's holding page, the card
posts the envelope to Review Robin's handoff route and brings its answer
back to Apply Desk, and the tab moves to the new draft's Session Home or
closes on a refusal. Apply Desk is served for real; Review Robin's
handoff routes answer as `spec/handoffs.md` says they do. Skips without a
Chromium build, as `test_form_browser.py`'s."""

from __future__ import annotations

import json
import re
from collections.abc import Callable

import pytest
from playwright.sync_api import Page, Route, expect
from sqlalchemy import select

from applydesk import db, rr_store
from applydesk.models import GateResultValue
from applydesk.tests.test_form_browser import ORIGIN
from applydesk.tests.test_form_browser import page as page  # the fixture, re-exported
from applydesk.tests.test_rr_browser import INTERVIEW, _approve_all, _card, _said, _transfers

pytestmark = pytest.mark.usefixtures("applydesk_db")

HOME = "/reviewrobin/operator/sessions/s1"


@pytest.fixture(autouse=True)
def _live(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(rr_store, "simulated", lambda public_id: False)


def _review_robin(page: Page, create: Callable[[Route], None]) -> list[dict[str, object]]:
    """Review Robin's handoff routes on this origin, the create answered by
    ``create``; the bodies posted to it, in order."""
    posted: list[dict[str, object]] = []

    def serve(route: Route) -> None:
        request = route.request
        if request.url.endswith("/operator/handoffs/new"):
            route.fulfill(status=200, body="<p>Holding</p>", content_type="text/html")
        elif request.url.endswith("/operator/handoffs/sessions"):
            posted.append(json.loads(request.post_data or "{}"))
            create(route)
        else:
            route.fulfill(status=200, body="<p>Session Home</p>", content_type="text/html")

    page.context.route(f"{ORIGIN}/reviewrobin/**", serve)
    return posted


def _created(route: Route) -> None:
    route.fulfill(
        status=201,
        content_type="application/json",
        body=json.dumps(
            {
                "status": "created",
                "session_ref": "s1",
                "session_code": "wa9juxbc2t-g3",
                "session_home_url": HOME,
            }
        ),
    )


def test_a_set_up_reaches_review_robin_and_its_tab_opens_the_draft(page: Page) -> None:
    posted = _review_robin(page, _created)
    page.goto(INTERVIEW)
    card = _card(page)
    with page.expect_popup() as opened:
        card.locator('[data-rr-act="setup"]').click()
    tab = opened.value
    expect(_said(page)).to_have_text(re.compile(r"^Set up: Review Robin holds an empty draft"))
    tab.wait_for_url(f"**{HOME}")
    assert len(posted) == 1
    body = posted[0]
    assert body["operation"] == "reviewrobin.create_draft_session"
    assert body["source_app"] == "applydesk"
    assert set(body["files"]) == {"settings"}  # pyright: ignore[reportArgumentType]  -- JSON
    assert [(t.kind, t.status) for t in _transfers()] == [("set_up", "created")]
    assert rr_store.kept("wa9juxbc2t", "g3").state == "set_up"


def test_not_an_operator_in_review_robin_closes_the_tab_and_says_why(page: Page) -> None:
    def refused(route: Route) -> None:
        # Review Robin's gate redirects someone who is not its operator (§2).
        route.fulfill(status=303, headers={"location": "/reviewrobin/me"})

    _review_robin(page, refused)
    page.goto(INTERVIEW)
    card = _card(page)
    with page.expect_popup() as opened:
        card.locator('[data-rr-act="setup"]').click()
    tab = opened.value
    expect(_said(page)).to_have_text(re.compile("you are not an operator there"))
    # Closed by the card once the refusal is recorded (it may already be).
    for _ in range(50):
        if tab.is_closed():
            break
        page.wait_for_timeout(100)
    assert tab.is_closed()
    assert [(t.kind, t.status) for t in _transfers()] == [("set_up", "not_authorized")]
    assert rr_store.kept("wa9juxbc2t", "g3").state == ""


def test_a_retried_set_up_shows_the_name_and_code_it_was_made_with(page: Page) -> None:
    """A lost answer is retried with the stored transfer; the card shows
    that transfer's name and code once it is received, even though the
    fields reverted on the reload between (Codex on #4444)."""
    answers = iter(("lost", "created"))

    def create(route: Route) -> None:
        if next(answers) == "lost":
            route.fulfill(status=502, body="Bad gateway", content_type="text/plain")
        else:
            _created(route)

    posted = _review_robin(page, create)
    page.goto(INTERVIEW)
    card = _card(page)
    card.locator("[data-rr-code]").fill("RA-INTERVIEWS")
    with page.expect_popup():
        card.locator('[data-rr-act="setup"]').click()
    expect(_said(page)).to_have_text(re.compile("Press the step again"))
    page.reload()
    card = _card(page)
    assert card.locator("[data-rr-code]").input_value() != "RA-INTERVIEWS"
    with page.expect_popup():
        card.locator('[data-rr-act="setup"]').click()
    expect(_said(page)).to_have_text(re.compile(r"^Set up: Review Robin holds an empty draft"))
    expect(card.locator("[data-rr-code]")).to_have_value("RA-INTERVIEWS")
    assert len(posted) == 2 and posted[0] == posted[1]


def test_a_retried_re_send_keeps_the_typed_name_and_re_send_pressable(page: Page) -> None:
    """A re-send whose answer is unreadable stays pending: the fields keep
    the name typed for it and *Re-send* stays pressable, as the card's
    *Press the step again* asks (Codex on cordware#246). Review Robin's
    update route answers here with its holding page, which is no answer."""
    _review_robin(page, _created)
    page.on("dialog", lambda d: d.accept())
    page.goto(INTERVIEW)
    card = _approve_all(page)
    with page.expect_popup():
        card.locator('[data-rr-act="send"]').click()
    expect(_said(page)).to_have_text(re.compile(r"^Sent: Review Robin holds"))
    card.locator("[data-rr-name]").fill("RA interviews, round 2")
    resend = card.locator('[data-rr-act="resend"]')
    expect(resend).to_be_enabled()
    resend.click()
    expect(_said(page)).to_have_text(re.compile("Press the step again"))
    expect(card.locator("[data-rr-name]")).to_have_value("RA interviews, round 2")
    expect(resend).to_be_enabled()
    assert [t.status for t in _transfers()] == ["created", "pending"]
    # Pressed again, the held transfer goes and is received (§6).
    page.context.route(
        f"{ORIGIN}/reviewrobin/operator/handoffs/*/update",
        lambda route: route.fulfill(
            status=200, content_type="application/json", body=json.dumps({"status": "updated"})
        ),
    )
    resend.click()
    expect(_said(page)).to_have_text(re.compile(r"^Re-sent: the draft"))
    expect(card.locator("[data-rr-name]")).to_have_value("RA interviews, round 2")
    assert [t.status for t in _transfers()] == ["created", "updated"]


def test_a_pull_reads_review_robins_status_for_the_session(page: Page) -> None:
    """Rung 4: *Pull results* on a real gate reads Review Robin's status
    route, named by the transfer that created the draft, and records the
    state and each evaluator's progress it read."""
    read: list[str] = []

    def status(route: Route) -> None:
        read.append(route.request.url)
        route.fulfill(
            status=200,
            content_type="application/json",
            body=json.dumps({"state": "ready", "state_label": "Activated", "reviewers": []}),
        )

    _review_robin(page, _created)
    page.context.route(f"{ORIGIN}/reviewrobin/operator/handoffs/*/status", status)
    page.on("dialog", lambda d: d.accept())
    page.goto(INTERVIEW)
    card = _approve_all(page)
    with page.expect_popup():
        card.locator('[data-rr-act="send"]').click()
    expect(_said(page)).to_have_text(re.compile(r"^Sent: Review Robin holds"))
    creating = _transfers()[0].transfer_id
    with page.expect_event("load"):
        card.locator('[data-rr-act="pull"]').click()
    assert read == [f"{ORIGIN}/reviewrobin/operator/handoffs/{creating}/status"]
    assert rr_store.kept("wa9juxbc2t", "g3").state == "opened"
    expect(_said(page)).not_to_contain_text("simulated")


def test_a_pull_review_robin_refuses_changes_nothing(page: Page) -> None:
    def status(route: Route) -> None:
        route.fulfill(
            status=403,
            content_type="application/json",
            body=json.dumps({"error": "not_authorized"}),
        )

    _review_robin(page, _created)
    page.context.route(f"{ORIGIN}/reviewrobin/operator/handoffs/*/status", status)
    page.on("dialog", lambda d: d.accept())
    page.goto(INTERVIEW)
    card = _approve_all(page)
    with page.expect_popup():
        card.locator('[data-rr-act="send"]').click()
    expect(_said(page)).to_have_text(re.compile(r"^Sent: Review Robin holds"))
    card.locator('[data-rr-act="pull"]').click()
    expect(_said(page)).to_have_text("Not pulled: Review Robin answered not_authorized. Try again.")
    assert rr_store.kept("wa9juxbc2t", "g3").state == "sent"


def test_a_session_unlinked_in_review_robin_is_detached(page: Page) -> None:
    """Unlinking keeps the transfer readable, its status 200 with
    ``linked_app`` null: the gate is detached (Codex on #4445)."""
    linked = iter(("applydesk", None))

    def status(route: Route) -> None:
        body = {"state": "ready", "linked_app": next(linked), "reviewers": []}
        route.fulfill(status=200, content_type="application/json", body=json.dumps(body))

    _review_robin(page, _created)
    page.context.route(f"{ORIGIN}/reviewrobin/operator/handoffs/*/status", status)
    page.on("dialog", lambda d: d.accept())
    page.goto(INTERVIEW)
    card = _approve_all(page)
    with page.expect_popup():
        card.locator('[data-rr-act="send"]').click()
    expect(_said(page)).to_have_text(re.compile(r"^Sent: Review Robin holds"))
    with page.expect_event("load"):
        card.locator('[data-rr-act="pull"]').click()
    assert rr_store.kept("wa9juxbc2t", "g3").state == "opened"
    card = _card(page)
    with page.expect_event("load"):
        card.locator('[data-rr-act="pull"]').click()
    assert rr_store.kept("wa9juxbc2t", "g3").state == "detached"


def test_pull_final_results_reads_the_answers_and_fills_the_gate(page: Page) -> None:
    """Rung 5: *Pull final results* reads results.csv for the creating
    transfer and the gate's results are derived from its answered rows."""
    states = iter(("ready", "expired", "expired"))
    fetched: list[str] = []

    def status(route: Route) -> None:
        body = {"state": next(states), "linked_app": "applydesk", "reviewers": []}
        route.fulfill(status=200, content_type="application/json", body=json.dumps(body))

    def results(route: Route) -> None:
        fetched.append(route.request.url)
        sent = next(t for t in _transfers() if t.kind == "send")
        first = sent.reviewees_csv.splitlines()[1].split(",")[1]
        head = "ReviewerEmail,RevieweeEmail,InstrumentSeq,FieldKey,Value,Answer"
        lines = [
            head,
            f"a@x.org,{first},1,score,4,answered",
            f"b@x.org,{first},1,score,5,answered",
            f'a@x.org,{first},1,comment,"Clear, ""strong""",answered',
            f"c@x.org,{first},1,score,1,not_asked",
        ]
        route.fulfill(status=200, content_type="text/csv", body="\r\n".join(lines) + "\r\n")

    _review_robin(page, _created)
    page.context.route(f"{ORIGIN}/reviewrobin/operator/handoffs/*/status", status)
    page.context.route(f"{ORIGIN}/reviewrobin/operator/handoffs/*/results.csv", results)
    page.on("dialog", lambda d: d.accept())
    page.goto(INTERVIEW)
    card = _approve_all(page)
    with page.expect_popup():
        card.locator('[data-rr-act="send"]').click()
    expect(_said(page)).to_have_text(re.compile(r"^Sent: Review Robin holds"))
    for _ in range(2):  # opened, then closed
        with page.expect_event("load"):
            card.locator('[data-rr-act="pull"]').click()
        card = _card(page)
    assert rr_store.kept("wa9juxbc2t", "g3").state == "closed"
    expect(card.locator('[data-rr-act="pull"]')).to_have_text("Pull final results")
    with page.expect_event("load"):
        card.locator('[data-rr-act="pull"]').click()
    creating = _transfers()[0].transfer_id
    assert fetched == [f"{ORIGIN}/reviewrobin/operator/handoffs/{creating}/results.csv"]
    assert rr_store.kept("wa9juxbc2t", "g3").state == "results_in"
    session = db.new_session()
    try:
        texts = set(session.scalars(select(GateResultValue.text)).all())
    finally:
        session.close()
    # c@x.org's row was not asked: counted apart, never as a score.
    assert any(t.startswith("4.5 from 2 of") and t.endswith("· 1 not asked") for t in texts)
    assert 'Clear, "strong"' in texts


def test_a_blocked_tab_still_records_the_set_up_and_says_where_to_open_it(page: Page) -> None:
    """A browser that refuses even a clicked tab (the author's browser
    check, 2026-12-14, could not make one): the set-up is still recorded
    and the card says *Open in Review Robin ↗* opens it."""
    _review_robin(page, _created)
    page.add_init_script("window.open = function () { return null; };")
    page.goto(INTERVIEW)
    _card(page).locator('[data-rr-act="setup"]').click()
    expect(_said(page)).to_have_text(re.compile("The new tab was blocked: Open in Review Robin"))
    assert rr_store.kept("wa9juxbc2t", "g3").state == "set_up"


def test_a_taken_code_stays_in_its_box_marked_to_be_corrected(page: Page) -> None:
    """Review Robin refuses a re-send whose code another session holds: the
    card says so and keeps the typed code, marked, until it is changed (the
    author's browser check, 2026-12-14); it used to snap back to the code
    last sent."""
    _review_robin(page, _created)
    page.on("dialog", lambda d: d.accept())
    page.goto(INTERVIEW)
    card = _approve_all(page)
    with page.expect_popup():
        card.locator('[data-rr-act="send"]').click()
    expect(_said(page)).to_have_text(re.compile(r"^Sent: Review Robin holds"))
    page.context.route(
        f"{ORIGIN}/reviewrobin/operator/handoffs/*/update",
        lambda route: route.fulfill(
            status=409,
            content_type="application/json",
            body=json.dumps({"error": "session_code_conflict"}),
        ),
    )
    code = card.locator("[data-rr-code]")
    code.fill("TAKEN-1")
    card.locator('[data-rr-act="resend"]').click()
    expect(_said(page)).to_have_text(re.compile("another of its sessions has that code"))
    expect(code).to_have_value("TAKEN-1")
    expect(code).to_have_attribute("aria-invalid", "true")
    code.fill("FREE-1")
    expect(code).not_to_have_attribute("aria-invalid", "true")


def test_a_code_another_gate_holds_is_marked_too(page: Page) -> None:
    """Apply Desk refuses a code another gate of the exercise holds before
    anything reaches Review Robin; the box is marked as for Review Robin's
    own refusal (diff-reviewer on the browser check's fixes)."""
    _review_robin(page, _created)
    page.goto(INTERVIEW)
    card = _card(page)
    code = card.locator("[data-rr-code]")
    code.fill("wa9juxbc2t-g1")
    with page.expect_popup():
        card.locator('[data-rr-act="setup"]').click()
    expect(_said(page)).to_have_text(re.compile("session_code_conflict"))
    expect(code).to_have_value("wa9juxbc2t-g1")
    expect(code).to_have_attribute("aria-invalid", "true")


def test_only_a_sample_gate_says_it_is_simulated(
    page: Page, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A real gate's Evaluations page has no Placeholder or *Simulated:*
    line (the author's browser check, 2026-12-14); a sample's keeps both."""
    page.goto(INTERVIEW)
    assert page.locator("p.placeholder").count() == 0
    assert page.get_by_text("Simulated: nothing reaches Review Robin").count() == 0
    monkeypatch.setattr(rr_store, "simulated", lambda public_id: True)
    page.goto(INTERVIEW)
    assert page.locator("p.placeholder").count() == 1
    assert page.get_by_text("Simulated: nothing reaches Review Robin").count() == 1


def _detached_live(page: Page, create: Callable[[Route], None]) -> list[dict[str, object]]:
    """g3 set up and sent, opened, then unlinked in Review Robin; its card
    on the reloaded page. The bodies posted to Review Robin's create."""
    linked = iter(("applydesk", None))

    def status(route: Route) -> None:
        body = {"state": "ready", "linked_app": next(linked), "reviewers": []}
        route.fulfill(status=200, content_type="application/json", body=json.dumps(body))

    answers = iter((_created,))
    posted = _review_robin(page, lambda r: next(answers, create)(r))
    page.context.route(f"{ORIGIN}/reviewrobin/operator/handoffs/*/status", status)
    page.on("dialog", lambda d: d.accept())
    page.goto(INTERVIEW)
    card = _approve_all(page)
    with page.expect_popup():
        card.locator('[data-rr-act="send"]').click()
    expect(_said(page)).to_have_text(re.compile(r"^Sent: Review Robin holds"))
    for _ in range(2):  # opened, then unlinked
        with page.expect_event("load"):
            _card(page).locator('[data-rr-act="pull"]').click()
    assert rr_store.kept("wa9juxbc2t", "g3").state == "detached"
    return posted


def test_a_detached_gate_s_new_session_is_a_create_and_the_page_redraws(page: Page) -> None:
    """Segment AD6D: after an unlink, *Set up in Review Robin* opens its tab
    and posts a create, never an update of the unlinked draft, under the
    proposed ``-2`` code; once Review Robin makes it, the page redraws the
    gate as set up."""
    posted = _detached_live(page, _created)
    card = _card(page)
    assert card.locator("[data-rr-code]").input_value() == "wa9juxbc2t-g3-2"
    with page.expect_popup(), page.expect_event("load"):
        card.locator('[data-rr-act="setup"]').click()
    assert rr_store.kept("wa9juxbc2t", "g3").state == "set_up"
    assert len(posted) == 2
    body = posted[1]
    assert body["operation"] == "reviewrobin.create_draft_session"
    assert body["session_suggestion"]["code"] == "wa9juxbc2t-g3-2"  # pyright: ignore[reportIndexIssue]  -- JSON
    expect(_said(page)).to_have_text(re.compile(r"^Set up: Review Robin holds an empty draft"))
    assert _transfers()[-1].session_round == 2


def test_a_refused_new_session_keeps_the_code_typed_for_it(page: Page) -> None:
    """The cumulative read: a refusal that is not the code's (here, not an
    operator there) leaves the box on the new session's code, never the
    unlinked one's, so pressing again does not meet its own old code."""

    def refused(route: Route) -> None:
        route.fulfill(status=303, headers={"location": "/reviewrobin/me"})

    _detached_live(page, refused)
    card = _card(page)
    # A real gate's last send, when it was, never the sample's wording.
    expect(card.locator("[data-rr-last]")).to_have_text(re.compile(r"^Sent \S"))
    assert card.locator("[data-rr-last]").text_content() != "Sent (sample)"
    with page.expect_popup():
        card.locator('[data-rr-act="setup"]').click()
    expect(_said(page)).to_have_text(re.compile(r"not an operator there"))
    assert card.locator("[data-rr-code]").input_value() == "wa9juxbc2t-g3-2"
    assert rr_store.kept("wa9juxbc2t", "g3").state == "detached"
