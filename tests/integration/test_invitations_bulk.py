"""The Invitations table card's Bulk actions block (segment 20T rungs 3
and 4; `guide/segment_20T_invitations_bulk.md`).

Collapsed by default, at the top of the toolbar's left pane above Show
columns. Its groups are the table's status groups, with counts over every
row; the phase decides the pair of actions, and other phases show none."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.identity import AuthenticatedUser
from app.db.models import (
    Assignment,
    AuditEvent,
    Invitation,
    Response,
    Reviewer,
    ReviewSession,
    User,
)
from app.web.views._invitations import build_invitations_rows

from .test_reviewer_refused_writes import _ready_session


def _page(client: TestClient, review_session: ReviewSession, query: str = "") -> str:
    return client.get(f"/operator/sessions/{review_session.public_id}/invitations{query}").text


def _block(page: str) -> str:
    start = page.index("data-bulk-actions")
    return page[start : page.index("</details>", start)]


def test_activated_offers_close_and_open_collapsed(client: TestClient, db: Session) -> None:
    review_session = _ready_session(client, db, code="bulk-open")
    page = _page(client, review_session)
    assert '<details class="bulk-actions" data-bulk-actions>' in page  # closed by default
    block = _block(page)
    assert "data-bulk-close-now" in block and "data-bulk-open-now" in block
    assert "data-bulk-extend" not in block
    # Above Show columns, in the left pane.
    assert page.index("data-bulk-actions") < page.index("toolbar-pane toolbar-right")


def test_groups_carry_counts_and_the_default(client: TestClient, db: Session) -> None:
    review_session = _ready_session(client, db, code="bulk-groups")
    block = _block(_page(client, review_session))
    for label in ("Not yet invited", "Not yet started", "Not yet submitted", "Submitted"):
        assert label in block
    submitted = block[block.index('value="submitted"') :]
    assert "checked" not in submitted[: submitted.index(">")]
    not_started = block[block.index('value="not_started"') :]
    assert "checked" in not_started[: not_started.index(">")]


def test_closed_offers_extend_and_remove(client: TestClient, db: Session) -> None:
    review_session = _ready_session(client, db, code="bulk-closed")
    client.post(f"/operator/sessions/{review_session.public_id}/workflow/close")
    block = _block(_page(client, review_session))
    assert "data-bulk-extend" in block and "data-bulk-remove" in block
    assert "data-bulk-close-now" not in block
    opened = _page(client, review_session, "?bulk=extend")
    assert '<details class="bulk-actions" data-bulk-actions open>' in opened
    assert "data-bulk-extend-form" in _block(opened)


def test_no_block_in_other_phases(client: TestClient, db: Session) -> None:
    review_session = _ready_session(client, db, code="bulk-none")
    review_session.deadline = datetime.now(UTC) - timedelta(minutes=1)
    db.commit()
    client.post(f"/operator/sessions/{review_session.public_id}/workflow/close")
    review_session.responses_release_at = datetime.now(UTC) - timedelta(minutes=1)
    db.commit()
    assert "data-bulk-actions" not in _page(client, review_session)


# --- rung 4: the actions ------------------------------------------------------


def _bulk(client: TestClient, review_session: ReviewSession, action: str, **data):  # noqa: ANN003, ANN202
    return client.post(
        f"/operator/sessions/{review_session.public_id}/invitations/bulk/{action}",
        data=data,
        follow_redirects=False,
    )


def _reviewers(db: Session, review_session: ReviewSession) -> dict[str, Reviewer]:
    rows = db.execute(select(Reviewer).where(Reviewer.session_id == review_session.id)).scalars()
    found = {r.email: r for r in rows}
    for r in found.values():
        db.refresh(r)
    return found


NOT_SUBMITTED = ["not_sent", "not_started", "in_progress"]


def test_bulk_close_and_open_over_the_default_groups(client: TestClient, db: Session) -> None:
    review_session = _ready_session(client, db, code="bulk-close-open")
    closed = _bulk(client, review_session, "close", groups=NOT_SUBMITTED)
    assert "bulk_done=close" in closed.headers["location"]
    assert all(r.closed_early_at for r in _reviewers(db, review_session).values())
    page = client.get(closed.headers["location"]).text
    assert "data-bulk-notice" in page and "Closed 2 of 2 reviewers." in page
    _bulk(client, review_session, "open", groups=NOT_SUBMITTED)
    assert not any(r.closed_early_at for r in _reviewers(db, review_session).values())
    batch = db.execute(
        select(AuditEvent).where(
            AuditEvent.session_id == review_session.id,
            AuditEvent.event_type.in_(["reviewers.closed_early", "reviewers.reopened"]),
        )
    ).scalars()
    assert len(list(batch)) == 2


def test_bulk_extend_never_shortens_and_follows_the_ticked_groups(
    client: TestClient, db: Session
) -> None:
    """A later own End is kept; groups are the table's own (both reviewers
    here sit in *Not yet invited*, since no invitation went out)."""
    review_session = _ready_session(client, db, code="bulk-extend")
    client.post(f"/operator/sessions/{review_session.public_id}/workflow/close")
    db.refresh(review_session)
    later = datetime.now(UTC) + timedelta(days=5)
    _reviewers(db, review_session)["sam@example.edu"].end_at = later
    db.commit()
    when = (datetime.now(UTC) + timedelta(days=2)).strftime("%Y-%m-%d %H:%M")
    nothing = _bulk(client, review_session, "extend", groups=["submitted"], end_at=when, seen=0)
    assert "done=0" in nothing.headers["location"]
    assert _reviewers(db, review_session)["rae@example.edu"].end_at is None
    done = _bulk(client, review_session, "extend", groups=NOT_SUBMITTED, end_at=when, seen=2)
    assert "done=1" in done.headers["location"] and "same=1" in done.headers["location"]
    people = _reviewers(db, review_session)
    assert people["rae@example.edu"].end_at is not None
    sam_end = people["sam@example.edu"].end_at
    assert sam_end is not None
    assert abs(sam_end.replace(tzinfo=UTC) - later) < timedelta(seconds=1)
    per = db.execute(
        select(AuditEvent).where(
            AuditEvent.session_id == review_session.id,
            AuditEvent.event_type == "reviewer.end_extended",
        )
    ).scalars()
    assert len(list(per)) == 1


def test_bulk_extend_refuses_a_bad_end_once(client: TestClient, db: Session) -> None:
    review_session = _ready_session(client, db, code="bulk-extend-bad")
    client.post(f"/operator/sessions/{review_session.public_id}/workflow/close")
    refused = _bulk(client, review_session, "extend", groups=NOT_SUBMITTED, end_at="nonsense")
    assert "bulk_error=invalid" in refused.headers["location"]
    assert not any(r.end_at for r in _reviewers(db, review_session).values())


def test_bulk_extend_refuses_an_end_already_past(client: TestClient, db: Session) -> None:
    """Later than the session's End, but not than now (findings L4, 2026-12-23)."""
    review_session = _ready_session(client, db, code="bulk-extend-past")
    client.post(f"/operator/sessions/{review_session.public_id}/workflow/close")
    db.refresh(review_session)
    review_session.deadline = datetime.now(UTC) - timedelta(days=3)
    db.commit()
    past = (datetime.now(UTC) - timedelta(days=1)).strftime("%Y-%m-%d %H:%M")
    refused = _bulk(client, review_session, "extend", groups=NOT_SUBMITTED, end_at=past, seen=2)
    assert "bulk_error=not_later" in refused.headers["location"]
    assert not any(r.end_at for r in _reviewers(db, review_session).values())


def test_bulk_actions_refuse_out_of_phase(client: TestClient, db: Session) -> None:
    review_session = _ready_session(client, db, code="bulk-phase")
    refused = _bulk(client, review_session, "remove", groups=NOT_SUBMITTED)
    assert "bulk_error=not_closed" in refused.headers["location"]
    assert _bulk(client, review_session, "explode", groups=NOT_SUBMITTED).status_code == 404


def test_the_page_count_reports_who_left_the_groups(client: TestClient, db: Session) -> None:
    review_session = _ready_session(client, db, code="bulk-left")
    done = _bulk(client, review_session, "close", groups=NOT_SUBMITTED, seen=3)
    assert "sel=3" in done.headers["location"] and "left=1" in done.headers["location"]
    page = client.get(done.headers["location"]).text
    assert "1 left the ticked groups since the page loaded" in page


def test_an_empty_selection_is_refused_and_writes_nothing(client: TestClient, db: Session) -> None:
    review_session = _ready_session(client, db, code="bulk-empty")
    refused = _bulk(client, review_session, "close")
    assert "bulk_error=no_selection" in refused.headers["location"]
    events = db.execute(
        select(AuditEvent).where(
            AuditEvent.session_id == review_session.id,
            AuditEvent.event_type.in_(
                [
                    "reviewers.end_extended",
                    "reviewers.end_cleared",
                    "reviewers.closed_early",
                    "reviewers.reopened",
                ]
            ),
        )
    ).scalars()
    assert not list(events)


def test_a_refusal_keeps_the_ticks_and_the_typed_end(client: TestClient, db: Session) -> None:
    review_session = _ready_session(client, db, code="bulk-keep-ticks")
    client.post(f"/operator/sessions/{review_session.public_id}/workflow/close")
    refused = _bulk(client, review_session, "extend", groups=["in_progress"], end_at="soon")
    page = client.get(refused.headers["location"]).text
    block = _block(page)
    assert "data-bulk-error" in block and 'value="soon"' in block
    in_progress = block[block.index('value="in_progress"') :]
    assert "checked" in in_progress[: in_progress.index(">")]
    not_started = block[block.index('value="not_started"') :]
    assert "checked" not in not_started[: not_started.index(">")]


def test_enter_in_the_end_box_extends_not_removes(client: TestClient, db: Session) -> None:
    """Cold read (20T): the form's first submit button is Extend."""
    review_session = _ready_session(client, db, code="bulk-enter")
    client.post(f"/operator/sessions/{review_session.public_id}/workflow/close")
    form = _block(_page(client, review_session))
    form = form[form.index("data-bulk-form") :]
    first = form[form.index("<button") :]
    assert "/invitations/bulk/extend" in first[: first.index(">")]


def test_bulk_extend_reopens_a_closed_reviewer(client: TestClient, db: Session) -> None:
    review_session = _ready_session(client, db, code="bulk-extend-reopen")
    _bulk(client, review_session, "close", groups=NOT_SUBMITTED, seen=2)
    client.post(f"/operator/sessions/{review_session.public_id}/workflow/close")
    when = (datetime.now(UTC) + timedelta(days=2)).strftime("%Y-%m-%d %H:%M")
    _bulk(client, review_session, "extend", groups=NOT_SUBMITTED, end_at=when, seen=2)
    people = _reviewers(db, review_session).values()
    assert all(r.closed_early_at is None and r.end_at for r in people)
    reopened = db.execute(
        select(AuditEvent).where(
            AuditEvent.session_id == review_session.id,
            AuditEvent.event_type == "reviewer.reopened",
        )
    ).scalars()
    assert {(e.detail or {}).get("reason") for e in reopened} == {"extended"}


def test_bulk_remove_on_a_closed_session(client: TestClient, db: Session) -> None:
    review_session = _ready_session(client, db, code="bulk-remove")
    client.post(f"/operator/sessions/{review_session.public_id}/workflow/close")
    when = (datetime.now(UTC) + timedelta(days=2)).strftime("%Y-%m-%d %H:%M")
    _bulk(client, review_session, "extend", groups=NOT_SUBMITTED, end_at=when, seen=2)
    _bulk(client, review_session, "remove", groups=NOT_SUBMITTED, seen=2)
    assert not any(r.end_at for r in _reviewers(db, review_session).values())


def test_a_bulk_action_reaches_reviewers_past_the_first_page(
    client: TestClient, db: Session
) -> None:
    """Plan DoD: groups mean every row, not the 200 on one page."""
    from .test_preview_pager import _seed_paged_operations_session

    pid = _seed_paged_operations_session(client, db, code="bulk-many", reviewers=210)
    review_session = db.execute(
        select(ReviewSession).where(ReviewSession.public_id == pid)
    ).scalar_one()
    client.post(f"/operator/sessions/{pid}/workflow/prepare", follow_redirects=False)
    client.post(
        f"/operator/sessions/{pid}/workflow/activate",
        data={"acknowledge": "true"},
        follow_redirects=False,
    )
    db.refresh(review_session)
    assert review_session.status == "ready"
    done = _bulk(client, review_session, "close", groups=NOT_SUBMITTED, seen=210)
    assert "done=210" in done.headers["location"]
    assert all(r.closed_early_at for r in _reviewers(db, review_session).values())


def test_a_reviewer_who_submitted_since_the_click_is_left_alone(
    client: TestClient, db: Session, make_client, alice: AuthenticatedUser
) -> None:
    """Codex on #4399: group membership is re-read under the lock. Rae is
    resolved as *Not yet started* at the click, then submits before the
    lock; with *Submitted* unticked she is not closed."""
    from app.services import reviewer_end_bulk

    from .test_reviewer_own_end import _submit_rae

    review_session = _ready_session(client, db, code="bulk-race")
    rae = _reviewers(db, review_session)["rae@example.edu"]
    clicked = {rae.id: "not_started"}
    _submit_rae(make_client, db, review_session)
    result = reviewer_end_bulk.apply(
        db,
        action="close",
        review_session=review_session,
        members=clicked,
        groups=["not_started", "in_progress"],
        seen=1,
        user=db.execute(select(User).where(User.email == alice.email)).scalar_one(),
    )
    assert result.done == 0 and result.left_groups == 1
    db.refresh(rae)
    assert rae.closed_early_at is None


def test_a_reviewer_not_invited_who_submits_since_the_click_is_left_alone(
    client: TestClient, db: Session, make_client, alice: AuthenticatedUser
) -> None:
    """Submitting moves a reviewer into *Submitted* even with no invitation
    sent (author, 2026-12-05), so the re-read under the lock catches it."""
    from app.services import reviewer_end_bulk

    from .test_reviewer_own_end import _submit_rae

    review_session = _ready_session(client, db, code="bulk-race-uninvited")
    rae = _reviewers(db, review_session)["rae@example.edu"]
    _submit_rae(make_client, db, review_session)
    result = reviewer_end_bulk.apply(
        db,
        action="close",
        review_session=review_session,
        members={rae.id: "not_sent"},
        groups=NOT_SUBMITTED,
        seen=1,
        user=db.execute(select(User).where(User.email == alice.email)).scalar_one(),
    )
    assert result.done == 0 and result.left_groups == 1


def test_the_re_read_uses_the_tables_group_not_the_clicked_one(
    client: TestClient, db: Session, make_client, alice: AuthenticatedUser
) -> None:
    """diff-reviewer on #4401: Rae, never invited, is *Submitted* at the
    click, then changes an answer (which clears the submit). Under the lock
    she is *Not yet invited*, as the table shows her, not *Not yet
    submitted*: left alone with that group unticked, acted on with it
    ticked."""
    from app.services import reviewer_end_bulk

    from .test_reviewer_own_end import _submit_rae

    review_session = _ready_session(client, db, code="bulk-unsubmit")
    rae = _reviewers(db, review_session)["rae@example.edu"]
    _submit_rae(make_client, db, review_session)
    for response in db.execute(
        select(Response).join(Assignment).where(Assignment.reviewer_id == rae.id)
    ).scalars():
        response.submitted_at = None
    db.commit()
    operator = db.execute(select(User).where(User.email == alice.email)).scalar_one()

    def close(groups: list[str]) -> reviewer_end_bulk.BulkResult:
        return reviewer_end_bulk.apply(
            db,
            action="close",
            review_session=review_session,
            members={rae.id: "submitted"},
            groups=groups,
            seen=1,
            user=operator,
        )

    left = close(["submitted", "in_progress"])
    assert left.done == 0 and left.left_groups == 1
    acted = close(["submitted", "not_sent"])
    assert acted.done == 1 and acted.left_groups == 0


def test_a_regenerate_after_the_rows_loaded_counts_under_the_lock(
    client: TestClient, db: Session, alice: AuthenticatedUser
) -> None:
    """Codex on #4401: Rae is invited and *Not yet started* when the rows
    load; her invitation is regenerated (back to ``pending``) before the
    lock, behind the loaded objects' back. Under the lock she is *Not yet
    invited*, unticked, so she is left alone."""
    from sqlalchemy import text

    from app.services import reviewer_end_bulk

    review_session = _ready_session(client, db, code="bulk-regenerated")
    rae = _reviewers(db, review_session)["rae@example.edu"]
    invitation = db.execute(select(Invitation).where(Invitation.reviewer_id == rae.id)).scalar_one()
    client.post(f"/operator/sessions/{review_session.public_id}/invitations/{invitation.id}/send")
    states = {
        row.reviewer.id: row.summary_state for row in build_invitations_rows(db, review_session)
    }
    assert states[rae.id] == "not_started"
    db.connection().execute(
        text("UPDATE invitations SET status = 'pending' WHERE id = :id"), {"id": invitation.id}
    )
    result = reviewer_end_bulk.apply(
        db,
        action="close",
        review_session=review_session,
        members={rae.id: "not_started"},
        groups=["not_started"],
        seen=1,
        user=db.execute(select(User).where(User.email == alice.email)).scalar_one(),
    )
    assert result.done == 0 and result.left_groups == 1


def test_a_failed_send_is_not_yet_invited(
    client: TestClient, db: Session, alice: AuthenticatedUser
) -> None:
    """Failed sends count as *Not yet invited* (author, 2026-12-06), in the
    table and in the re-read under the lock: Rae is *Not yet started* when
    the rows load, then her send fails."""
    from sqlalchemy import text

    from app.services import reviewer_end_bulk

    review_session = _ready_session(client, db, code="bulk-failed-send")
    rae = _reviewers(db, review_session)["rae@example.edu"]
    invitation = db.execute(select(Invitation).where(Invitation.reviewer_id == rae.id)).scalar_one()
    client.post(f"/operator/sessions/{review_session.public_id}/invitations/{invitation.id}/send")
    rows = build_invitations_rows(db, review_session)
    assert {row.reviewer.id: row.summary_state for row in rows}[rae.id] == "not_started"
    db.connection().execute(
        text("UPDATE email_outbox SET status = 'failed' WHERE reviewer_id = :id"), {"id": rae.id}
    )
    operator = db.execute(select(User).where(User.email == alice.email)).scalar_one()

    def close(groups: list[str]) -> reviewer_end_bulk.BulkResult:
        return reviewer_end_bulk.apply(
            db,
            action="close",
            review_session=review_session,
            members={rae.id: "not_started"},
            groups=groups,
            seen=1,
            user=operator,
        )

    left = close(["not_started"])
    assert left.done == 0 and left.left_groups == 1
    rows = build_invitations_rows(db, review_session)
    by_id = {row.reviewer.id: row for row in rows}
    assert (by_id[rae.id].email_status, by_id[rae.id].summary_state) == ("failed", "not_sent")
    assert close(["not_sent"]).done == 1


def test_a_failed_resend_does_not_demote_a_reviewer_it_reached(
    client: TestClient, db: Session, alice: AuthenticatedUser
) -> None:
    """Option 2 (author, 2026-12-06): a failed send makes Rae *Not yet
    invited* only if she never opened the invitation or started. Once she
    has opened it, a failed (re)send leaves her *Not yet started*, in the
    table and under the lock."""
    from sqlalchemy import text

    from app.services import reviewer_end_bulk

    review_session = _ready_session(client, db, code="bulk-failed-resend")
    rae = _reviewers(db, review_session)["rae@example.edu"]
    invitation = db.execute(select(Invitation).where(Invitation.reviewer_id == rae.id)).scalar_one()
    client.post(f"/operator/sessions/{review_session.public_id}/invitations/{invitation.id}/send")
    db.connection().execute(
        text(
            "UPDATE invitations SET status = 'opened', opened_at = CURRENT_TIMESTAMP WHERE id = :id"
        ),
        {"id": invitation.id},
    )
    db.connection().execute(
        text("UPDATE email_outbox SET status = 'failed' WHERE reviewer_id = :id"), {"id": rae.id}
    )
    result = reviewer_end_bulk.apply(
        db,
        action="close",
        review_session=review_session,
        members={rae.id: "not_started"},
        groups=["not_started"],
        seen=1,
        user=db.execute(select(User).where(User.email == alice.email)).scalar_one(),
    )
    assert result.done == 1 and result.left_groups == 0
    by_id = {row.reviewer.id: row for row in build_invitations_rows(db, review_session)}
    assert (by_id[rae.id].email_status, by_id[rae.id].summary_state) == ("failed", "not_started")


def test_a_submitted_reviewer_never_invited_is_in_submitted(
    client: TestClient, db: Session, make_client, alice: AuthenticatedUser
) -> None:
    """The groups name the status exactly: Rae submitted without an
    invitation email, so she counts as *Submitted*, not *Not yet invited*,
    and the default ticks leave her out (author, 2026-12-05)."""
    from .test_reviewer_own_end import _submit_rae

    review_session = _ready_session(client, db, code="bulk-uninvited-submitted")
    _submit_rae(make_client, db, review_session)
    states = {
        row.reviewer.email: (row.email_status, row.summary_state)
        for row in build_invitations_rows(db, review_session)
    }
    assert states["rae@example.edu"] == ("not sent", "submitted")
    assert states["sam@example.edu"] == ("not sent", "not_sent")
    client = make_client(alice)
    done = _bulk(client, review_session, "close", groups=NOT_SUBMITTED, seen=1)
    assert "done=1" in done.headers["location"]
    people = _reviewers(db, review_session)
    assert people["rae@example.edu"].closed_early_at is None
    assert people["sam@example.edu"].closed_early_at is not None


def test_remove_extensions_skips_the_end_fields_validation(client: TestClient, db: Session) -> None:
    """Codex on #4399: a half-typed End must not block Remove extensions."""
    review_session = _ready_session(client, db, code="bulk-novalidate")
    client.post(f"/operator/sessions/{review_session.public_id}/workflow/close")
    block = _block(_page(client, review_session))
    tag = block[block.index("data-bulk-remove") :]
    assert "formnovalidate" in tag[: tag.index(">")]


def test_an_empty_selection_stays_empty_after_the_refusal(client: TestClient, db: Session) -> None:
    """Codex on #4399: the refusal must not re-tick the default groups."""
    review_session = _ready_session(client, db, code="bulk-empty-kept")
    refused = _bulk(client, review_session, "close")
    block = _block(client.get(refused.headers["location"]).text)
    assert "data-bulk-error" in block
    for key in ("not_sent", "not_started", "in_progress", "submitted"):
        box = block[block.index(f'value="{key}"') :]
        assert "checked" not in box[: box.index(">")], key
