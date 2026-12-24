from __future__ import annotations

import re
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import markupsafe
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.identity import AuthenticatedUser
from app.db.models import (
    Assignment,
    AuditEvent,
    EmailOutbox,
    Invitation,
    Reviewer,
    ReviewSession,
)
from app.db.models.email_outbox import EMAIL_OUTBOX_STATUSES
from app.services import email_send, reviewer_end
from app.services import invitations as inv_service
from app.services import session_lifecycle as lifecycle
from app.web import views
from app.web.views._reviewer_dates import RESEND_NOT_SENT

from ._full_matrix import (
    generate_via_page_button,
    pin_full_matrix_on_all_instruments,
)
from ._invitation_states import _create_session, _populate, bulk_remind_incomplete, bulk_send_all
from ._lookups import must_search
from ._public_id import public_id
from ._validated import validate_session

# --------------------------------------------------------------------------- #
# Fixture helpers
# --------------------------------------------------------------------------- #


def _activate(client: TestClient, session_id: int) -> None:
    pid = public_id(session_id)
    # Prepare: since 19Q.2 rung 2 it is what creates the invitations, and every test below
    # that used to call `POST /invitations/generate` now relies on it.
    response = client.post(
        f"/operator/sessions/{pid}/workflow/prepare",
        follow_redirects=False,
    )
    # 303 alone says nothing: `workflow_prepare` also 303s on a failed
    # validation, on the response-loss detour and on the `is_editable`
    # precondition. 19Q.2 rung 1 wrote that guard for
    # `_strand_an_invitation` and rung 3 re-fixtured 46 tests without
    # it — named by the item's cumulative cold read.
    assert response.status_code == 303, response.text
    assert "super_status=failed" not in response.headers["location"], (
        f"Prepare did not succeed: {response.headers['location']}"
    )
    response = client.post(
        f"/operator/sessions/{pid}/activate",
        data={"acknowledge_warnings": "true"},
        follow_redirects=False,
    )
    assert response.status_code == 303, response.text


def _ready_session(
    client: TestClient,
    db: Session,
    code: str = "inv-1",
    reviewer_email: str = "rae@example.edu",
) -> ReviewSession:
    session = _create_session(client, db, code)
    _populate(client, db, session.id, reviewer_email=reviewer_email)
    _activate(client, session.id)
    db.refresh(session)
    return session


# --------------------------------------------------------------------------- #
# Tests
# --------------------------------------------------------------------------- #


def test_invitations_page_renders_workflow_card(client: TestClient, db: Session) -> None:
    """Per spec/workflow_card.md — the Invitations page hosts
    the Workflow card with ``next_action_return_to=invitations``."""
    session = _ready_session(client, db, code="inv-card")
    body = client.get(f"/operator/sessions/{session.public_id}/invitations").text
    assert 'id="next-action"' in body
    assert "<h2>Workflow</h2>" in body
    # In a ready session, the card's invitation forms render with
    # the page-specific return_to slug.
    assert 'value="invitations"' in body


def test_the_generate_route_is_gone(client: TestClient, db: Session) -> None:
    """`POST /invitations/generate` retired at 19Q Item 2 rung 3.

    Three tests used to live here — one per assigned reviewer and
    idempotent, 409 from `draft`, live from `validated`. Every one of
    those properties is now Prepare's and is asserted against Prepare
    in `test_workflow_super_button.py`
    (`test_prepare_creates_one_invitation_per_eligible_reviewer`,
    `test_a_failed_validation_creates_no_invitations`,
    `test_re_prepare_is_additive_and_preserves_existing_tokens`), so
    they are deleted rather than re-aimed: re-aiming them at Prepare
    would have duplicated those three under names that describe a
    button nobody can press.

    What is left is the one thing those tests cannot say — that the
    route itself is gone. A POST is not a bookmark (Item 2, open
    question 2), so it 404s rather than redirecting.
    """
    session = _ready_session(client, db, code="gen-gone")
    response = client.post(
        f"/operator/sessions/{session.public_id}/invitations/generate",
        follow_redirects=False,
    )
    assert response.status_code == 404, (
        "the Create invites route answered; Prepare is the only "
        "creator since rung 2 and the button retired at rung 3"
    )


def _ready_session_without_invitations(
    client: TestClient,
    db: Session,
    code: str,
    reviewer_email: str = "rae@example.edu",
) -> ReviewSession:
    """A `ready` session with assignments and **no** invitations.

    Since 19Q.2 rung 2, Prepare creates one invitation per eligible
    reviewer, so `_ready_session` — which goes through Prepare — can no
    longer produce this state. The `?validated=1` promotion could —
    it flipped `draft -> validated` without running Prepare — and the
    author's ruling of 2026-09-18 kept it for that reason; the ruling of
    2026-10-02 (findings B15) retired it, since no page linked there.
    No operator path reaches this state now. The fixture builds it
    through the service (`validate_session`), so the page's handling of
    a reviewer with no invitation row stays guarded for data that
    predates Prepare.

    The tests below are the ones that guard what the page does when a
    listed reviewer has no invitation row. Pointing them at
    `_ready_session` after rung 3 would have made every one of them
    vacuous — a table where every row always has an invitation cannot
    exercise the row that does not.
    """
    session = _create_session(client, db, code)
    _populate(client, db, session.id, reviewer_email=reviewer_email)
    validate_session(session)
    client.get(f"/operator/sessions/{session.public_id}/assignments")
    response = client.post(
        f"/operator/sessions/{session.public_id}/activate",
        data={"acknowledge_warnings": "true"},
        follow_redirects=False,
    )
    assert response.status_code == 303, response.text
    db.refresh(session)
    assert (
        db.execute(select(Invitation).where(Invitation.session_id == session.id)).first() is None
    ), "this fixture exists to have no invitations; something created one"
    return session


def _validated_session(
    client: TestClient,
    db: Session,
    code: str,
    reviewer_email: str = "rae@example.edu",
) -> ReviewSession:
    """Bring a session to ``validated`` without activating, so 18F
    Part 2's "invitations from Prepared" path can be exercised."""
    session = _create_session(client, db, code)
    _populate(client, db, session.id, reviewer_email=reviewer_email)
    response = client.post(
        f"/operator/sessions/{session.public_id}/workflow/prepare",
        follow_redirects=False,
    )
    assert response.status_code == 303, response.text
    db.refresh(session)
    return session


def test_send_all_works_from_validated_session(client: TestClient, db: Session) -> None:
    """18F Part 2 — the bulk Send is live from Validated too, so an
    operator can notify reviewers ahead of activation. The service, not
    the route: the route refuses until 14G (findings L2)."""
    session = _validated_session(client, db, "val-send")
    assert session.status == "validated"
    assert bulk_send_all(db, session) == 1


def test_reviewer_pre_open_page_renders_for_validated_session(
    client: TestClient,
    db: Session,
    make_client,
) -> None:
    """18F Part 2 — a reviewer with a roster row who lands on the
    response surface URL of a not-yet-activated session sees the
    "not currently open" page instead of the form or a 403
    (participant audit M3 wording)."""
    session = _validated_session(client, db, "val-preopen")
    rae = AuthenticatedUser(
        principal_id="rae-oid",
        email="rae@example.edu",
        name="Rae",
        provider="aad",
    )
    rae_client = make_client(rae)
    page = rae_client.get(f"/me/sessions/{session.public_id}/1")
    assert page.status_code == 200
    body = page.text
    assert "<title>Review not open" in body
    assert "This review is not currently open." in body


def test_send_records_the_invitation_and_queues_its_outbox_row(
    client: TestClient, db: Session
) -> None:
    session = _ready_session(client, db, code="send-1")
    invitation = db.execute(
        select(Invitation).where(Invitation.session_id == session.id)
    ).scalar_one()

    response = client.post(
        f"/operator/sessions/{session.public_id}/invitations/{invitation.id}/send",
        follow_redirects=False,
    )
    assert response.status_code == 303

    db.refresh(invitation)
    assert invitation.status == "sent"
    assert invitation.sent_at is not None

    outbox = db.execute(
        select(EmailOutbox).where(EmailOutbox.invitation_id == invitation.id)
    ).scalar_one()
    assert outbox.kind == "invitation"
    # Sent through the operator's mailbox at once (14F rung 3a; the
    # suite's mailer is a FakeMailer).
    assert outbox.status == "sent"
    assert outbox.sent_at is not None
    assert outbox.backend == "graph"
    assert outbox.to_email == "rae@example.edu"
    assert "/me/invite/" in outbox.body  # raw token URL embedded


def test_send_all_writes_one_outbox_per_pending(client: TestClient, db: Session) -> None:
    session = _ready_session(client, db, code="sendall-1")

    # The service: the bulk route refuses until 14G (findings L2).
    assert bulk_send_all(db, session) == 1
    outbox_count = len(
        db.execute(select(EmailOutbox).where(EmailOutbox.session_id == session.id)).scalars().all()
    )
    pending_count = len(
        db.execute(
            select(Invitation).where(
                Invitation.session_id == session.id,
                Invitation.status == "pending",
            )
        )
        .scalars()
        .all()
    )
    assert outbox_count == 1
    assert pending_count == 0  # all flipped to sent


def test_regenerate_rotates_token_and_resets_status(client: TestClient, db: Session) -> None:
    session = _ready_session(client, db, code="regen-1")
    invitation = db.execute(
        select(Invitation).where(Invitation.session_id == session.id)
    ).scalar_one()
    client.post(
        f"/operator/sessions/{session.public_id}/invitations/{invitation.id}/send",
        follow_redirects=False,
    )
    db.refresh(invitation)
    old_hash = invitation.token_hash
    assert invitation.status == "sent"

    response = client.post(
        f"/operator/sessions/{session.public_id}/invitations/{invitation.id}/regenerate",
        follow_redirects=False,
    )
    assert response.status_code == 303
    db.refresh(invitation)
    assert invitation.token_hash != old_hash
    assert invitation.status == "pending"
    assert invitation.sent_at is None
    assert invitation.opened_at is None


def _extract_invite_token(outbox_body: str) -> str:
    match = re.search(r"/me/invite/([A-Za-z0-9_\-]+)", outbox_body)
    assert match is not None, f"could not find invite URL in: {outbox_body!r}"
    return match.group(1)


def test_token_url_with_matching_email_stamps_opened_and_redirects(
    db: Session,
    alice: AuthenticatedUser,
    make_client: Callable[[AuthenticatedUser], TestClient],
) -> None:
    operator = make_client(alice)
    session = _ready_session(operator, db, code="open-1")
    invitation = db.execute(
        select(Invitation).where(Invitation.session_id == session.id)
    ).scalar_one()
    operator.post(f"/operator/sessions/{session.public_id}/invitations/{invitation.id}/send")
    outbox = db.execute(
        select(EmailOutbox).where(EmailOutbox.invitation_id == invitation.id)
    ).scalar_one()
    raw_token = _extract_invite_token(outbox.body)

    rae = AuthenticatedUser(
        principal_id="rae-oid", email="rae@example.edu", name="Rae", provider="aad"
    )
    rae_client = make_client(rae)

    response = rae_client.get(f"/me/invite/{raw_token}", follow_redirects=False)
    assert response.status_code == 303
    assert response.headers["location"] == f"/me/sessions/{session.public_id}"

    db.refresh(invitation)
    assert invitation.status == "opened"
    assert invitation.opened_at is not None


def test_token_url_repeat_visit_does_not_restamp(
    db: Session,
    alice: AuthenticatedUser,
    make_client: Callable[[AuthenticatedUser], TestClient],
) -> None:
    operator = make_client(alice)
    session = _ready_session(operator, db, code="repeat-1")
    invitation = db.execute(
        select(Invitation).where(Invitation.session_id == session.id)
    ).scalar_one()
    operator.post(f"/operator/sessions/{session.public_id}/invitations/{invitation.id}/send")
    outbox = db.execute(
        select(EmailOutbox).where(EmailOutbox.invitation_id == invitation.id)
    ).scalar_one()
    raw_token = _extract_invite_token(outbox.body)

    rae = AuthenticatedUser(
        principal_id="rae-oid", email="rae@example.edu", name="Rae", provider="aad"
    )
    rae_client = make_client(rae)
    rae_client.get(f"/me/invite/{raw_token}", follow_redirects=False)
    db.refresh(invitation)
    first_opened_at = invitation.opened_at
    rae_client.get(f"/me/invite/{raw_token}", follow_redirects=False)
    rae_client.get(f"/me/invite/{raw_token}", follow_redirects=False)
    db.refresh(invitation)
    assert invitation.opened_at == first_opened_at


def test_token_url_with_mismatched_email_returns_403(
    db: Session,
    alice: AuthenticatedUser,
    make_client: Callable[[AuthenticatedUser], TestClient],
) -> None:
    operator = make_client(alice)
    session = _ready_session(operator, db, code="mismatch-1")
    invitation = db.execute(
        select(Invitation).where(Invitation.session_id == session.id)
    ).scalar_one()
    operator.post(f"/operator/sessions/{session.public_id}/invitations/{invitation.id}/send")
    outbox = db.execute(
        select(EmailOutbox).where(EmailOutbox.invitation_id == invitation.id)
    ).scalar_one()
    raw_token = _extract_invite_token(outbox.body)

    eve = AuthenticatedUser(
        principal_id="eve-oid", email="eve@example.edu", name="Eve", provider="aad"
    )
    eve_client = make_client(eve)
    response = eve_client.get(f"/me/invite/{raw_token}", follow_redirects=False)
    assert response.status_code == 403
    assert "belongs to someone else" in response.text

    db.refresh(invitation)
    assert invitation.opened_at is None  # mismatch did not stamp


def test_token_url_treats_an_inactive_reviewer_as_not_a_reviewer(
    db: Session,
    alice: AuthenticatedUser,
    make_client: Callable[[AuthenticatedUser], TestClient],
) -> None:
    """Author's ruling, 2026-10-02: an inactive reviewer at the invite
    landing is treated as if not a reviewer at all — the 404 an unknown
    token gets, not the redirect into the surface's 404 and not the
    mismatch page (which would tell them the invitation was issued to
    their own address). A stranger holding the token gets the same 404.
    Nor does the visit count as an open: no ``opened_at`` stamp and no
    ``invitation.opened`` audit event."""
    operator = make_client(alice)
    session = _ready_session(operator, db, code="inactive-open")
    invitation = db.execute(
        select(Invitation).where(Invitation.session_id == session.id)
    ).scalar_one()
    operator.post(f"/operator/sessions/{session.public_id}/invitations/{invitation.id}/send")
    outbox = db.execute(
        select(EmailOutbox).where(EmailOutbox.invitation_id == invitation.id)
    ).scalar_one()
    raw_token = _extract_invite_token(outbox.body)
    reviewer = db.get(Reviewer, invitation.reviewer_id)
    assert reviewer is not None and reviewer.email == "rae@example.edu"
    reviewer.status = "inactive"
    db.commit()

    rae = AuthenticatedUser(
        principal_id="rae-oid", email="rae@example.edu", name="Rae", provider="aad"
    )
    response = make_client(rae).get(f"/me/invite/{raw_token}", follow_redirects=False)
    assert response.status_code == 404
    assert "belongs to someone else" not in response.text

    eve = AuthenticatedUser(
        principal_id="eve-oid", email="eve@example.edu", name="Eve", provider="aad"
    )
    stranger = make_client(eve).get(f"/me/invite/{raw_token}", follow_redirects=False)
    assert stranger.status_code == 404

    db.refresh(invitation)
    assert invitation.opened_at is None
    assert invitation.status == "sent"
    assert (
        db.execute(select(AuditEvent).where(AuditEvent.event_type == "invitation.opened")).first()
        is None
    )

    # Reactivating restores the link — the row was hidden, not broken.
    reviewer.status = "active"
    db.commit()
    reopened = make_client(rae).get(f"/me/invite/{raw_token}", follow_redirects=False)
    assert reopened.status_code == 303


def test_token_url_with_unknown_token_returns_404(client: TestClient) -> None:
    response = client.get("/me/invite/not-a-real-token", follow_redirects=False)
    assert response.status_code == 404


def test_revert_then_reactivate_keeps_existing_invitations_idempotent(
    client: TestClient, db: Session
) -> None:
    session = _ready_session(client, db, code="reactivate-1")
    invitation = db.execute(
        select(Invitation).where(Invitation.session_id == session.id)
    ).scalar_one()
    initial_hash = invitation.token_hash

    # Revert + reactivate without touching the roster.
    client.post(
        f"/operator/sessions/{session.public_id}/revert",
        data={"confirm": "true"},
        follow_redirects=False,
    )
    _activate(client, session.id)

    # The re-Prepare inside `_activate` is a no-op for invitations:
    # same row, same token. It used to be a `POST /invitations/generate`
    # here; since 19Q.2 rung 3 that route is gone and Prepare is the
    # only creator, so this asserts the same idempotence one layer up.
    rows = db.execute(select(Invitation).where(Invitation.session_id == session.id)).scalars().all()
    assert len(rows) == 1
    assert rows[0].token_hash == initial_hash


def test_manage_invitations_no_longer_links_to_outbox(client: TestClient, db: Session) -> None:
    """The "View outbox" button on Manage Invitations retired in
    16A PR 3 and the per-session ``/operator/sessions/{id}/outbox``
    route retired in the inline-outbox reshape. Both verifications
    landed here so future refactors don't accidentally bring either
    back. Outbox content rendering itself is exercised by
    ``test_sys_admin_outbox_inline.py``.
    """
    session = _ready_session(client, db, code="outbox-retired")
    invitations_body = client.get(f"/operator/sessions/{session.public_id}/invitations").text
    assert (
        f'href="/operator/sessions/{session.public_id}/outbox">View outbox</a>'
        not in invitations_body
    )
    # The per-session route is gone — direct access 404s.
    response = client.get(f"/operator/sessions/{session.public_id}/outbox")
    assert response.status_code == 404


def test_audit_events_written_for_lifecycle(client: TestClient, db: Session) -> None:
    session = _ready_session(client, db, code="audit-inv")
    invitation = db.execute(
        select(Invitation).where(Invitation.session_id == session.id)
    ).scalar_one()
    client.post(f"/operator/sessions/{session.public_id}/invitations/{invitation.id}/send")
    client.post(f"/operator/sessions/{session.public_id}/invitations/{invitation.id}/regenerate")

    events = {
        e.event_type
        for e in db.execute(select(AuditEvent).where(AuditEvent.session_id == session.id)).scalars()
    }
    assert {"invitations.generated", "invitation.sent", "invitation.regenerated"}.issubset(events)

    generated = db.execute(
        select(AuditEvent).where(AuditEvent.event_type == "invitations.generated")
    ).scalar_one()
    assert generated.detail is not None
    assert len(generated.detail["set_changes"]["added"]) == 1


def test_record_open_audit_event_written(
    db: Session,
    alice: AuthenticatedUser,
    make_client: Callable[[AuthenticatedUser], TestClient],
) -> None:
    operator = make_client(alice)
    session = _ready_session(operator, db, code="open-audit")
    invitation = db.execute(
        select(Invitation).where(Invitation.session_id == session.id)
    ).scalar_one()
    operator.post(f"/operator/sessions/{session.public_id}/invitations/{invitation.id}/send")
    outbox = db.execute(
        select(EmailOutbox).where(EmailOutbox.invitation_id == invitation.id)
    ).scalar_one()
    raw_token = _extract_invite_token(outbox.body)

    rae = AuthenticatedUser(
        principal_id="rae-oid", email="rae@example.edu", name="Rae", provider="aad"
    )
    make_client(rae).get(f"/me/invite/{raw_token}", follow_redirects=False)

    opened = db.execute(
        select(AuditEvent).where(AuditEvent.event_type == "invitation.opened")
    ).scalar_one()
    assert opened.detail is not None
    assert opened.detail["refs"]["invitation_id"] == invitation.id


# --------------------------------------------------------------------------- #
# Segment 11C Part 1 — consolidated Manage Invitations page
# --------------------------------------------------------------------------- #


def test_invitations_page_renders_consolidated_column_headers(
    client: TestClient, db: Session
) -> None:
    session = _ready_session(client, db, code="cols-1")

    body = client.get(f"/operator/sessions/{session.public_id}/invitations").text
    # The full new column spec from segment_11C plan, in order.
    #
    # Matched by sort key rather than by `<th>Label</th>`: Segment 19I
    # Item 11 made every one of these sortable, so the header now
    # carries a class, a key and a button. Pinning the label to its
    # key keeps both facts — the column exists, and it is the column
    # the sort cascade names.
    start = body.index("<thead>")
    head = body[start : body.index("</thead>", start)]
    # Three labels were narrowed in Segment 19I Item 11 after the tag
    # columns pushed the table past its container at every viewport
    # width: `Review Progress` -> `Progress`, `Last reminder` ->
    # `Reminder`, and `Required Fields` kept both words stacked onto
    # two lines rather than shortened.
    for key, label in (
        ("name", "Reviewer"),
        ("email_status", "Email Status"),
        ("email_sent_at", "Sent"),
        ("review_progress", "Progress"),
        ("required_fields", "Required<br>Fields"),
        ("last_reminder_at", "Reminder"),
    ):
        assert f'data-sort-key="{key}">{label}' in head, (
            f"missing column header: {label!r} under key {key!r}"
        )
    # The dropped "Opened" column from the pre-rewrite shape stays out.
    assert "Opened" not in head


def test_invitations_page_renders_review_progress_and_required_fields_format(
    client: TestClient, db: Session
) -> None:
    session = _ready_session(client, db, code="prog-fmt")

    body = client.get(f"/operator/sessions/{session.public_id}/invitations").text
    # Review Progress: "{state} ({done}/{total})". Single reviewer with
    # one assignment (Rae ⨯ Carol), no responses yet → "not started (0/1)".
    assert "not started" in body
    assert "(0/1)" in body  # review progress + required fields both 0/0 or 0/1


def test_invitations_data_cells_render_in_pills(client: TestClient, db: Session) -> None:
    """Email Status / Email Sent / Review Progress / Required Fields /
    Last reminder all render their cell content inside a
    ``<span class="pill ...">`` so the table reads as a sparkline of
    state at a glance."""
    session = _ready_session(client, db, code="pill-cells")
    invitation = db.execute(
        select(Invitation).where(Invitation.session_id == session.id)
    ).scalar_one()

    # Pre-send state: not-sent pill, em-dash pills for empty cells.
    body = client.get(f"/operator/sessions/{session.public_id}/invitations").text
    assert '<span class="pill pill-empty">not sent</span>' in body
    # Review Progress pill (not started state) carries the formatted count.
    # audit V2 — "not started" is now the canonical blue pill-info
    # (blue = nothing yet), via the shared progress_pill helper.
    # 20R: a pill with a total is a link to the reviewer's surface.
    assert '<a class="pill pill-link pill-info"' in body
    assert ">not started (0/1)&nbsp;↗</a>" in body
    # Required Fields pill — "(0/{total})" or "—" depending on
    # whether the seeded instrument has required fields. Either way
    # the cell content is wrapped in a pill.
    assert (
        '<span class="pill pill-empty">(0/' in body
        or '<span class="pill pill-empty">—</span>' in body
    )
    # Last reminder pre-send is em-dash in pill-empty.
    assert '<span class="pill pill-empty">—</span>' in body

    # After send: Email Sent timestamp wraps in a pill-count.
    client.post(f"/operator/sessions/{session.public_id}/invitations/{invitation.id}/send")
    body = client.get(f"/operator/sessions/{session.public_id}/invitations").text
    # The Email Sent cell now carries a pill-count with a timestamp
    # (look for the year prefix as a reasonable shape proxy).
    assert (
        '<span class="pill pill-count">202' in body or '<span class="pill pill-count">203' in body
    )


def test_invitations_page_email_status_reflects_outbox_row(client: TestClient, db: Session) -> None:
    session = _ready_session(client, db, code="email-status")
    body = client.get(f"/operator/sessions/{session.public_id}/invitations").text
    # Before send: no outbox row exists → "not sent" pill.
    assert "not sent" in body

    invitation = db.execute(
        select(Invitation).where(Invitation.session_id == session.id)
    ).scalar_one()
    client.post(f"/operator/sessions/{session.public_id}/invitations/{invitation.id}/send")
    body = client.get(f"/operator/sessions/{session.public_id}/invitations").text
    # After send: sent through the operator's mailbox (14F rung 3a).
    assert '<span class="pill pill-count">sent</span>' in body


def test_invitations_page_reviewer_name_links_to_drill_in(client: TestClient, db: Session) -> None:
    """**The link does not wait for an invitation** (19P.6 rung 1).

    It used to render on `{% if row.invitation %}`, so the table was a
    list of names that went nowhere until Create invites — which is the
    moment an operator most wants to open one. The page is keyed on the
    reviewer now, so the link exists for every row.

    Asserted in that order — before generate, then after — because the
    before case is the whole point and an after-only assertion passes on
    the old markup too.
    """
    session = _ready_session_without_invitations(client, db, "drill-link")
    reviewer = db.execute(select(Reviewer).where(Reviewer.session_id == session.id)).scalar_one()
    href = f'href="/operator/sessions/{session.public_id}/invitations/reviewers/{reviewer.id}"'

    no_invitations = (
        db.execute(select(Invitation).where(Invitation.session_id == session.id)).scalars().all()
    )
    assert no_invitations == []
    assert href in client.get(f"/operator/sessions/{session.public_id}/invitations").text

    assert href in client.get(f"/operator/sessions/{session.public_id}/invitations").text


def test_old_invitation_keyed_detail_url_308s_to_the_reviewer_url(
    client: TestClient, db: Session
) -> None:
    """The pre-19P.6 URL is permanent-redirected, so a bookmark or a
    pasted link survives the re-key. 308 rather than 303: the move is
    permanent and the method is preserved."""
    # A throwaway session first, so this session's reviewer ids start
    # above 1 while its invitation ids start at 1. Without it both are
    # 1 and the Location assertion below holds whichever id the route
    # interpolates — which is how the first version of this test
    # survived a mutation swapping them.
    #
    # **The pad has to create reviewers without creating invitations**,
    # or the two sequences advance in lockstep and the ids coincide
    # again. They did, briefly, at 19Q.2 rung 3: the pad was a
    # `_ready_session`, which since rung 2 mints one invitation per
    # reviewer, so padding by one advanced both by one. The assertion
    # below caught it, which is the whole reason it is written down
    # rather than left to the fixture.
    _ready_session_without_invitations(client, db, "drill-308-pad")
    session = _ready_session(client, db, code="drill-308")
    invitation = db.execute(
        select(Invitation).where(Invitation.session_id == session.id)
    ).scalar_one()
    assert invitation.id != invitation.reviewer_id, (
        "vacuity: the ids coincide, so this test cannot tell them apart"
    )

    response = client.get(
        f"/operator/sessions/{session.public_id}/invitations/{invitation.id}/detail",
        follow_redirects=False,
    )
    assert response.status_code == 308
    assert response.headers["location"] == (
        f"/operator/sessions/{session.public_id}/invitations/reviewers/{invitation.reviewer_id}"
    )


# 19P.6 rung 2a — the Invitation card's two fact lines, sliced out of
# the page before anything is asserted about them.
#
# Scoped deliberately. `base.html` inlines the whole app's CSS and JS
# into every page, so a substring assertion over `response.text` can
# match prose *about* the thing rather than the thing, and a negative
# assertion (`assert "created" not in body`) can fail on a CSS comment.
# Both directions of that trap have cost this segment a rung already.
#
# The pill markup is asserted whole rather than by its text. Asserting
# the text would be ambiguous — "not created" contains "created" — and
# matching the whole span also pins the pill role, which carries the
# meaning: `pill-count` is informational, `pill-empty` is the warning
# amber (`spec/ui_elements.md` §9).
_CREATED = '<span class="pill pill-count">created</span>'
_NOT_CREATED = '<span class="pill pill-empty">not created</span>'
_NO_DATE = '<span class="pill pill-empty">\u2014</span>'


def _DELIVERY(status: str) -> str:
    """The delivery-state pill's exact markup for one status."""
    return f'<span class="pill pill-empty">{status}</span>'


def _invitation_facts(body: str) -> str:
    """The `#invitation-facts` block: the Invite line and the dates line."""
    start = body.index('<div id="invitation-facts">')
    return body[start : body.index("</div>", start)]


def _invitation_card(body: str) -> str:
    """The whole Invitation card — heading through to the next card.

    Wider than `_invitation_facts` on purpose. A negative assertion
    scoped to the facts block is vacuous for anything the block cannot
    contain by construction; the card is the region that could
    plausibly regrow a field, so it is the region to deny.
    """
    start = body.index('<h2 style="margin-top: 0;">Invitation</h2>')
    nxt = body.find('<div class="card">', start)
    return body[start : nxt if nxt != -1 else len(body)]


@pytest.mark.parametrize("how", ["inactive", "unassigned"])
def test_detail_page_renders_for_a_reviewer_the_table_does_not_list(
    client: TestClient, db: Session, how: str
) -> None:
    """The page must render when `row` is None, not 500.

    The table lists `_assigned_active_reviewers` — active reviewers
    with an included assignment — so there are **two** ways off it, and
    both are covered here: the reviewer goes inactive, or their
    assignments do.

    **This state is not new at 19P.6**, though the first version of
    this docstring said it was. Deactivating a reviewer leaves their
    invitation alone, so the old invitation-keyed URL already reached
    this page from a bookmark — measured on the pre-re-key commit:
    200, no Review Progress card. What the re-key changes is *who* can
    reach it: every reviewer in the session, including one that never
    had an invitation, where before only an invitation could name one.
    """
    # No invitations at all, then make the reviewer ineligible — the
    # test needs *both* facts and since 19Q.2 rung 2 a Prepared
    # session has an invitation for everyone who was eligible at
    # Prepare time, including this reviewer before the edit below.
    session = _ready_session_without_invitations(client, db, f"drill-norow-{how[:4]}")
    reviewer = db.execute(select(Reviewer).where(Reviewer.session_id == session.id)).scalar_one()
    if how == "inactive":
        reviewer.status = "inactive"
    else:
        for assignment in db.execute(
            select(Assignment).where(Assignment.session_id == session.id)
        ).scalars():
            assignment.include = False
    db.commit()

    # Precondition: the reviewer really is off the table. Without this
    # the assertions below pass for a reviewer who simply has no
    # responses yet.
    assert reviewer.id not in {r.reviewer.id for r in views.build_invitations_rows(db, session)}

    response = client.get(
        f"/operator/sessions/{session.public_id}/invitations/reviewers/{reviewer.id}"
    )
    assert response.status_code == 200, response.text
    body = response.text
    assert reviewer.email in body
    # No invitation exists here, so the top line says so and the dates
    # line is two em-dashes — "no date", not "no invitation" (19P.6
    # rung 2a; the two are separate facts and the card reports both).
    facts = _invitation_facts(body)
    assert _NOT_CREATED in facts
    assert _CREATED not in facts
    assert facts.count(_NO_DATE) == 2
    # 19P.6 rung 2a, after Codex: this reviewer is off the table, which
    # is the same predicate `generate_invitations` selects on, so
    # **Create invites** cannot reach them. The card must not tell the
    # operator to press it.
    card = _invitation_card(body)
    assert "will skip this one" in card
    assert "Prepare session</strong> on the" not in card
    # The per-row cards need a row; this reviewer has none. The string
    # appears once in the whole template tree and not in `base.html`.
    assert "Review Progress" not in body


def test_detail_page_keeps_the_invite_url_for_a_reviewer_off_the_table(
    client: TestClient, db: Session
) -> None:
    """A sent invitation outlives its reviewer's place on the table.

    `reviewers.bulk_inactivate` flips `status` only, so an invitation
    that was already sent is still the live link in that reviewer's
    inbox — and the page that shows it must keep showing it. Deriving
    the invitation from `build_invitations_rows` loses it, because that
    row set is `_assigned_active_reviewers`; the lookup is by reviewer
    and session instead, which is what the old invitation-keyed route
    effectively did.
    """
    session = _ready_session(client, db, code="drill-url-off")
    invitation = db.execute(
        select(Invitation).where(Invitation.session_id == session.id)
    ).scalar_one()
    client.post(f"/operator/sessions/{session.public_id}/invitations/{invitation.id}/send")
    reviewer = db.execute(
        select(Reviewer).where(Reviewer.id == invitation.reviewer_id)
    ).scalar_one()
    reviewer.status = "inactive"
    db.commit()

    assert reviewer.id not in {r.reviewer.id for r in views.build_invitations_rows(db, session)}
    body = client.get(
        f"/operator/sessions/{session.public_id}/invitations/reviewers/{reviewer.id}"
    ).text
    assert "/me/invite/" in body
    assert "No invitation URL has been issued yet." not in body
    # 19P.6 rung 2a — and the card's own two lines survive the same
    # way, for the same reason. They read `invitation`, whose `sent_at`
    # and `last_reminder_at` are columns on the row itself; the first
    # draft read `row`, which is `_assigned_active_reviewers` and so is
    # None here — reporting "created" with no send date for a reviewer
    # whose invitation had demonstrably been sent.
    facts = _invitation_facts(body)
    assert _CREATED in facts
    assert facts.count(_NO_DATE) == 1, (
        "Send recorded carries the send timestamp even off the table; only Last reminder is empty"
    )


def test_detail_page_does_not_claim_an_invitation_that_was_never_created(
    client: TestClient, db: Session
) -> None:
    """Reported from the dev slot, 2026-09-17: assignments generated,
    **Create invites not clicked**, and the Invitation card read
    "Email Status: not sent &middot; Email Sent: — &middot; Last
    reminder: —" — a card describing an invitation that does not
    exist, on a page whose own chrome pill said `Invitations: NOT
    CREATED` two inches above.

    `email_status` comes from the **outbox**, so it falls back to
    "not sent" when there is no invitation to have an outbox row. The
    card used to be gated on `row`, and rows exist for every assigned
    active reviewer. Rung 1 made that state reachable from the table;
    before it, the page needed an invitation in the path, so "not
    sent" always meant one existed.
    """
    session = _ready_session_without_invitations(client, db, "drill-noinv")
    reviewer = db.execute(select(Reviewer).where(Reviewer.session_id == session.id)).scalar_one()
    # Assignments exist; invitations deliberately do not.
    assert (
        db.execute(select(Invitation).where(Invitation.session_id == session.id)).scalars().all()
        == []
    )
    row = next(r for r in views.build_invitations_rows(db, session) if r.reviewer.id == reviewer.id)
    assert row.email_status == "not sent", (
        "premise: the row still reports an email status with no invitation"
    )

    body = client.get(
        f"/operator/sessions/{session.public_id}/invitations/reviewers/{reviewer.id}"
    ).text
    facts = _invitation_facts(body)
    # The top line reports the state the page previously got wrong.
    assert _NOT_CREATED in facts
    assert _CREATED not in facts
    # The dates line still renders, both slots empty: the author's
    # correction, 2026-09-17 — the em-dashes are right, they mean "no
    # date attached", and hiding the line was the over-correction.
    assert "Invite:" in facts
    assert "Sent:" in facts
    assert "Last reminder:" in facts
    assert facts.count(_NO_DATE) == 2
    # And the card no longer reports an outbox-derived email status
    # anywhere, which is what made it claim "not sent" with nothing to
    # send. Asserted over the whole Invitation card, not over
    # `#invitation-facts`: that block cannot contain the string by
    # construction, so scoping this one would make it vacuous.
    assert "Email Status" not in _invitation_card(body)
    # Review Progress is unaffected — the assignments are real.
    assert "Review Progress" in body


def test_detail_page_links_to_the_reviewer_surface_in_a_new_tab(
    client: TestClient, db: Session
) -> None:
    """The Review Progress card's `Open reviewer surface` link.

    Placement, destination and target are all decided in Item 6's
    § *Where the link goes* rather than iterated on the dev slot, so
    they are asserted rather than left to a look:

    - a `.card-action-row` at the **foot of the card**;
    - straight at `/preview-surface`, **never through `/previews`**,
      which is what keeps Item 7's retirement of that hub cheap;
    - a new tab, so the drill-in stays put behind it.
    """
    session = _ready_session(client, db, code="drill-surface")
    reviewer = db.execute(select(Reviewer).where(Reviewer.session_id == session.id)).scalar_one()
    body = client.get(
        f"/operator/sessions/{session.public_id}/invitations/reviewers/{reviewer.id}"
    ).text

    card = body[body.index("Review Progress") :]
    row = card[card.index('<div class="card-action-row">') :]
    row = row[: row.index("</div>")]
    assert ">\n          Open reviewer surface\n        </a>" in row
    assert 'class="btn secondary"' in row
    assert 'target="_blank"' in row and 'rel="noopener"' in row
    assert (
        f'href="/operator/sessions/{session.public_id}/preview-surface/1'
        f'?reviewer_email=rae%40example.edu"' in row
    )
    assert "/previews" not in row

    # **Last child of the card**, which is the placement decision and
    # not an accident of where it happened to be written: after the
    # action row closes, the only markup left before the card closes is
    # whitespace and that closing tag.
    after_row = card[card.index("</div>", card.index("card-action-row")) + 6 :]
    assert after_row.lstrip().startswith("</div>"), after_row[:120]

    # The promise the link makes good on is gone from the note.
    assert "will land in a future" not in card


def test_progress_pill_links_to_the_reviewer_surface_in_a_new_tab(
    client: TestClient, db: Session
) -> None:
    """Segment 20R: the Progress pill is the drill-in's `Open reviewer
    surface`, one click from the table — same address, a new tab, the
    chip edge, and a name that keeps the count and says where it goes."""
    session = _ready_session(client, db, code="pill-surface")
    body = client.get(f"/operator/sessions/{session.public_id}/invitations").text

    link = body[body.index('<a class="pill pill-link') :]
    link = link[: link.index("</a>") + 4]
    assert 'class="pill pill-link pill-info"' in link
    assert 'target="_blank" rel="noopener"' in link
    assert (
        f'href="/operator/sessions/{session.public_id}/preview-surface/1'
        f'?reviewer_email=rae%40example.edu"' in link
    )
    assert 'aria-label="not started (0/1): open Rae&rsquo;s reviewer surface (new tab)"' in link
    assert ">not started (0/1)&nbsp;↗</a>" in link
    # The same address the drill-in's button opens.
    reviewer = db.execute(select(Reviewer).where(Reviewer.session_id == session.id)).scalar_one()
    detail = client.get(
        f"/operator/sessions/{session.public_id}/invitations/reviewers/{reviewer.id}"
    ).text
    href = link[link.index('href="') : link.index('"', link.index('href="') + 6) + 1]
    assert href in detail


def test_progress_pill_with_no_assignments_is_not_a_link(client: TestClient, db: Session) -> None:
    """Segment 20R: a reviewer with nothing assigned has no surface to
    check, so the `—` stays a plain pill — the rule the drill-in's
    button already follows."""
    session = _ready_session_with_two_reviewers(client, db, code="pill-none")
    ren = db.execute(
        select(Reviewer).where(
            Reviewer.session_id == session.id, Reviewer.email == "ren@example.edu"
        )
    ).scalar_one()
    for assignment in db.execute(
        select(Assignment).where(Assignment.reviewer_id == ren.id)
    ).scalars():
        db.delete(assignment)
    db.commit()

    body = client.get(f"/operator/sessions/{session.public_id}/invitations").text
    assert body.count('class="pill pill-link') == 1
    assert "reviewer_email=rae%40example.edu" in body
    assert "reviewer_email=ren%40example.edu" not in body


def test_detail_page_404s_for_a_reviewer_in_another_session(
    client: TestClient, db: Session
) -> None:
    """The scoped lookup the hoisted `_require_reviewer_in_session`
    exists for — a reviewer id is not a capability."""
    mine = _ready_session(client, db, code="drill-scope-a")
    theirs = _ready_session(client, db, code="drill-scope-b")
    other_reviewer = db.execute(
        select(Reviewer).where(Reviewer.session_id == theirs.id)
    ).scalar_one()
    response = client.get(
        f"/operator/sessions/{mine.public_id}/invitations/reviewers/{other_reviewer.id}"
    )
    assert response.status_code == 404


def test_invitation_reviewer_detail_renders(client: TestClient, db: Session) -> None:
    session = _ready_session(client, db, code="drill-detail")
    invitation = db.execute(
        select(Invitation).where(Invitation.session_id == session.id)
    ).scalar_one()
    response = client.get(
        f"/operator/sessions/{session.public_id}/invitations/reviewers/{invitation.reviewer_id}"
    )
    assert response.status_code == 200
    body = response.text
    assert "rae@example.edu" in body
    # Created but never sent: top line created, both dates empty.
    facts = _invitation_facts(body)
    assert _CREATED in facts
    assert _NOT_CREATED not in facts
    assert facts.count(_NO_DATE) == 2
    # Pre-send there is no URL to show, and "issued" is why: the raw
    # token is discarded at generate and only recovered from the body
    # of the email that carried it.
    assert "No invitation URL has been issued yet." in body

    # After send: the Send recorded slot takes a timestamp, Last reminder
    # stays empty, and the URL surfaces.
    client.post(f"/operator/sessions/{session.public_id}/invitations/{invitation.id}/send")
    body = client.get(
        f"/operator/sessions/{session.public_id}/invitations/reviewers/{invitation.reviewer_id}"
    ).text
    facts = _invitation_facts(body)
    assert _CREATED in facts
    assert facts.count(_NO_DATE) == 1, (
        "Send recorded should carry a timestamp; only Last reminder is empty"
    )
    assert "/me/invite/" in body


@pytest.mark.parametrize(
    ("email_tab", "active_label", "expected_body"),
    (
        ("invitation", "Invitation", "Invitation to review:"),
        ("reminder", "Reminder", "Reminder: review for"),
        (
            "responses_received",
            "Responses received",
            "Responses received:",
        ),
    ),
)
def test_invitation_reviewer_detail_renders_email_preview_tab(
    client: TestClient,
    db: Session,
    email_tab: str,
    active_label: str,
    expected_body: str,
) -> None:
    session = _ready_session(client, db, code=f"drill-email-{email_tab}")
    reviewer = db.execute(select(Reviewer).where(Reviewer.session_id == session.id)).scalar_one()

    response = client.get(
        f"/operator/sessions/{session.public_id}/invitations/reviewers/{reviewer.id}",
        params={"email": email_tab},
    )

    assert response.status_code == 200
    body = response.text
    assert (f'<span class="nav-tab active" aria-current="page">{active_label}</span>') in body
    assert expected_body in body
    assert f"<strong>To:</strong> {reviewer.email}" in body
    assert 'id="email-previews"' in body
    assert f"/operator/sessions/{session.public_id}/invitations/reviewers/{reviewer.id}" in body


def test_detail_page_dates_line_reports_a_sent_reminder(client: TestClient, db: Session) -> None:
    """The Last reminder slot takes a timestamp once a reminder goes.

    Added because mutation testing found the whole second half of the
    dates line unpinned: no test sent a reminder, so `{% if false %}`
    in that slot, and reading `row.last_reminder_at` instead of
    `invitation.last_reminder_at`, both survived the suite. Every
    assertion below fails on at least one of those.

    The reviewer is taken off the table on purpose, which is what
    separates the two sources: `row` is `_assigned_active_reviewers`
    and is None here, so the row-reading version renders an em-dash
    for a reminder that demonstrably went out.
    """
    session = _ready_session(client, db, code="drill-remind")
    invitation = db.execute(
        select(Invitation).where(Invitation.session_id == session.id)
    ).scalar_one()
    client.post(f"/operator/sessions/{session.public_id}/invitations/{invitation.id}/send")
    client.post(f"/operator/sessions/{session.public_id}/invitations/{invitation.id}/remind")
    db.refresh(invitation)
    assert invitation.last_reminder_at is not None, (
        "premise: the reminder actually stamped the invitation"
    )
    reviewer = db.execute(
        select(Reviewer).where(Reviewer.id == invitation.reviewer_id)
    ).scalar_one()
    reviewer.status = "inactive"
    db.commit()
    assert reviewer.id not in {r.reviewer.id for r in views.build_invitations_rows(db, session)}

    facts = _invitation_facts(
        client.get(
            f"/operator/sessions/{session.public_id}/invitations/reviewers/{reviewer.id}"
        ).text
    )
    assert _CREATED in facts
    # Both slots filled: neither em-dash survives a sent invitation
    # followed by a sent reminder.
    assert _NO_DATE not in facts
    assert "Sent:" in facts
    assert "Last reminder:" in facts


def _invitation_dates(body: str) -> str:
    """The `#invitation-dates` block (segment 20S): the four dates and the
    End row's buttons."""
    start = body.index('<dl class="dates-list" id="invitation-dates">')
    return body[start : body.index("</dl>", start) + 5]


def _end_row(dates: str) -> str:
    start = dates.index("<dt>End</dt>")
    return dates[start : dates.index("<dt>Release responses from</dt>", start)]


def _detail(client: TestClient, db: Session, session: ReviewSession) -> str:
    reviewer = db.execute(select(Reviewer).where(Reviewer.session_id == session.id)).scalar_one()
    return client.get(
        f"/operator/sessions/{session.public_id}/invitations/reviewers/{reviewer.id}"
    ).text


def test_detail_page_invitation_facts_share_one_line(client: TestClient, db: Session) -> None:
    """Segment 20S: Invite, Sent and Last reminder on one line (author,
    2026-12-05), still inside `#invitation-facts`."""
    session = _ready_session(client, db, code="drill-oneline")
    facts = _invitation_facts(_detail(client, db, session))
    assert facts.count("<p>") == 1
    assert facts.index("Invite:") < facts.index("Sent:") < facts.index("Last reminder:")


def test_detail_page_lists_the_session_dates(client: TestClient, db: Session) -> None:
    """Segment 20S: the card lists the session's four dates, read-only,
    under the labels Session Home uses."""
    session = _ready_session(client, db, code="drill-dates")
    dates = _invitation_dates(_detail(client, db, session))
    labels = ["Start", "End", "Release responses from", "Release responses until"]
    positions = [dates.index(f"<dt>{label}</dt>") for label in labels]
    assert positions == sorted(positions)
    # The dates are read-only; the one form in an Activated session is
    # segment 20U's *Close now*.
    assert "<input" not in dates
    assert dates.count("<form") == 1 and "data-close-now-form" in dates


def test_end_edit_waits_for_the_session_to_close(client: TestClient, db: Session) -> None:
    """Segment 20S: Edit on End is disabled, with the reason, while the
    session is Activated; Close session enables it, and the card says
    the session was closed by hand."""
    session = _ready_session(client, db, code="drill-end-edit")
    end = _end_row(_invitation_dates(_detail(client, db, session)))
    assert "data-end-edit" in end
    assert f'disabled title="{lifecycle.REVIEWER_END_NOT_CLOSED}"' in end

    client.post(f"/operator/sessions/{session.public_id}/workflow/close")
    db.refresh(session)
    assert lifecycle.is_expired(session), "premise: Close session closed it"
    end = _end_row(_invitation_dates(_detail(client, db, session)))
    edit = end[end.index("data-end-edit") :]
    edit = edit[: edit.index(">")]
    assert "disabled" not in edit
    assert "closed by hand" in end


def test_end_edit_closes_once_responses_release(client: TestClient, db: Session) -> None:
    """Segment 20S: once *Release responses from* arrives, Edit is
    disabled again, with that reason."""
    session = _ready_session(client, db, code="drill-end-released")
    client.post(f"/operator/sessions/{session.public_id}/workflow/close")
    db.refresh(session)
    session.responses_release_at = datetime.now(UTC) - timedelta(minutes=1)
    db.commit()
    end = _end_row(_invitation_dates(_detail(client, db, session)))
    assert f'disabled title="{lifecycle.REVIEWER_END_RELEASED}"' in end


def test_resend_waits_for_a_sent_invitation(client: TestClient, db: Session) -> None:
    """Segment 20S: Resend invitation sits after Edit, disabled until the
    invitation has been sent; inert at this rung (a button, no form)."""
    session = _ready_session(client, db, code="drill-resend")
    end = _end_row(_invitation_dates(_detail(client, db, session)))
    assert end.index("data-end-edit") < end.index("data-resend")
    assert f'disabled title="{RESEND_NOT_SENT}"' in end

    invitation = db.execute(
        select(Invitation).where(Invitation.session_id == session.id)
    ).scalar_one()
    client.post(f"/operator/sessions/{session.public_id}/invitations/{invitation.id}/send")
    end = _end_row(_invitation_dates(_detail(client, db, session)))
    resend = end[end.index("data-resend") :]
    resend = resend[: resend.index(">")]
    assert "disabled" not in resend
    # Rung 4: a real send, posted by its own form.
    assert f'action="/operator/sessions/{session.public_id}/invitations/reviewers/' in end


def _closed_by_hand(client: TestClient, db: Session, code: str) -> tuple[ReviewSession, Reviewer]:
    session = _ready_session(client, db, code=code)
    client.post(f"/operator/sessions/{session.public_id}/workflow/close")
    db.refresh(session)
    reviewer = db.execute(select(Reviewer).where(Reviewer.session_id == session.id)).scalar_one()
    return session, reviewer


def _end_url(session: ReviewSession, reviewer: Reviewer, tail: str = "") -> str:
    return f"/operator/sessions/{session.public_id}/invitations/reviewers/{reviewer.id}/end{tail}"


def _box(value: datetime) -> str:
    """A UTC instant as the End box's text in the session's zone (UTC in tests)."""
    return value.astimezone(UTC).strftime("%Y-%m-%d %H:%M")


def test_end_edit_opens_its_form(client: TestClient, db: Session) -> None:
    """Segment 20S rung 3: Edit is a link to `?edit=end`, which opens End's
    form under the dates; an Activated session refuses to open it."""
    session, reviewer = _closed_by_hand(client, db, "end-form")
    page = _detail(client, db, session)
    assert "?edit=end#invitation-dates" in _end_row(_invitation_dates(page))
    assert "data-end-form" not in page
    page = client.get(
        f"/operator/sessions/{session.public_id}/invitations/reviewers/{reviewer.id}?edit=end"
    ).text
    assert "data-end-form" in page
    assert f'action="{_end_url(session, reviewer)}"' in page

    ready = _ready_session(client, db, code="end-form-ready")
    other = db.execute(select(Reviewer).where(Reviewer.session_id == ready.id)).scalar_one()
    page = client.get(
        f"/operator/sessions/{ready.public_id}/invitations/reviewers/{other.id}?edit=end"
    ).text
    assert "data-end-form" not in page


def test_end_saves_and_extends_one_reviewer(client: TestClient, db: Session) -> None:
    """Segment 20S rung 3: a later End is saved, audited, and shown as the
    session's End struck through beside the reviewer's own."""
    session, reviewer = _closed_by_hand(client, db, "end-save")
    later = datetime.now(UTC) + timedelta(days=2)
    response = client.post(
        _end_url(session, reviewer), data={"end_at": _box(later)}, follow_redirects=False
    )
    assert response.status_code == 303
    db.refresh(reviewer)
    assert reviewer.end_at is not None
    assert _box(reviewer.end_at) == _box(later)
    event = db.execute(
        select(AuditEvent).where(AuditEvent.event_type == "reviewer.end_extended")
    ).scalar_one()
    assert event.detail is not None and event.detail["refs"] == {"reviewer_id": reviewer.id}

    end = _end_row(_invitation_dates(_detail(client, db, session)))
    # No session End to strike through: closed by hand, then the reviewer's.
    assert "closed by hand" in end and 'class="pill pill-success"' in end
    assert "data-end-remove" in end

    # With a session End, it is struck through beside the reviewer's own.
    session.deadline = datetime.now(UTC) - timedelta(hours=1)
    db.commit()
    assert "<s " in _end_row(_invitation_dates(_detail(client, db, session)))


@pytest.mark.parametrize(
    ("case", "code"),
    [
        ("not_later", "not_later"),
        # Later than the session's End, but already past (findings L4, 2026-12-23).
        ("past", "not_later"),
        ("release", "not_before_release"),
        ("garbled", "invalid"),
    ],
)
def test_end_refusals_keep_the_form_open(
    client: TestClient, db: Session, case: str, code: str
) -> None:
    """Segment 20S rung 3: a refused save goes back to the open form with
    its reason and the text as typed, and stores nothing."""
    session, reviewer = _closed_by_hand(client, db, f"end-refuse-{case}")
    now = datetime.now(UTC)
    if case == "release":
        session.responses_release_at = now + timedelta(days=1)
        db.commit()
        typed = _box(now + timedelta(days=3))
    elif case == "past":
        session.deadline = now - timedelta(days=3)
        db.commit()
        typed = _box(now - timedelta(days=1))
    elif case == "not_later":
        typed = _box(now - timedelta(hours=1))
    else:
        typed = "next tuesday"
    response = client.post(
        _end_url(session, reviewer), data={"end_at": typed}, follow_redirects=False
    )
    assert response.status_code == 303
    assert f"end_error={code}" in response.headers["location"]
    page = client.get(response.headers["location"].split("#")[0]).text
    assert "data-end-form" in page
    assert str(markupsafe.escape(reviewer_end.MESSAGES[code])) in page
    assert f'value="{typed}"' in page
    db.refresh(reviewer)
    assert reviewer.end_at is None


def test_end_is_refused_on_an_archived_session(client: TestClient, db: Session) -> None:
    """Segment 20S: an archived session refuses a reviewer's End, from a
    form left open or a direct POST (Codex on #4382)."""
    session, reviewer = _closed_by_hand(client, db, "end-refuse-archived")
    session.status = "archived"
    db.commit()
    later = datetime.now(UTC) + timedelta(days=2)
    response = client.post(
        _end_url(session, reviewer), data={"end_at": _box(later)}, follow_redirects=False
    )
    assert "end_error=archived" in response.headers["location"]
    db.refresh(reviewer)
    assert reviewer.end_at is None


def test_end_is_refused_while_the_session_is_open(client: TestClient, db: Session) -> None:
    """Segment 20S rung 3: an Activated session refuses a reviewer's End."""
    session = _ready_session(client, db, code="end-refuse-open")
    reviewer = db.execute(select(Reviewer).where(Reviewer.session_id == session.id)).scalar_one()
    later = datetime.now(UTC) + timedelta(days=2)
    response = client.post(
        _end_url(session, reviewer), data={"end_at": _box(later)}, follow_redirects=False
    )
    assert "end_error=not_closed" in response.headers["location"]
    db.refresh(reviewer)
    assert reviewer.end_at is None


def test_end_removal_clears_and_is_audited(client: TestClient, db: Session) -> None:
    """Segment 20S rung 3: Remove extension clears the reviewer's End."""
    session, reviewer = _closed_by_hand(client, db, "end-remove")
    later = datetime.now(UTC) + timedelta(days=2)
    client.post(_end_url(session, reviewer), data={"end_at": _box(later)})
    client.post(_end_url(session, reviewer, "/remove"))
    db.refresh(reviewer)
    assert reviewer.end_at is None
    assert db.execute(
        select(AuditEvent).where(AuditEvent.event_type == "reviewer.end_cleared")
    ).scalar_one()
    end = _end_row(_invitation_dates(_detail(client, db, session)))
    assert "data-end-remove" not in end and "<s " not in end


def _sent(client: TestClient, db: Session, code: str) -> tuple[ReviewSession, Reviewer, Invitation]:
    session = _ready_session(client, db, code=code)
    invitation = db.execute(
        select(Invitation).where(Invitation.session_id == session.id)
    ).scalar_one()
    client.post(f"/operator/sessions/{session.public_id}/invitations/{invitation.id}/send")
    reviewer = db.execute(
        select(Reviewer).where(Reviewer.id == invitation.reviewer_id)
    ).scalar_one()
    return session, reviewer, invitation


def _resend(client: TestClient, session: ReviewSession, reviewer: Reviewer):  # noqa: ANN202
    return client.post(
        f"/operator/sessions/{session.public_id}/invitations/reviewers/{reviewer.id}/resend",
        follow_redirects=False,
    )


def _invite_link(body: str) -> str:
    match = re.search(r"https?://\S+/me/invite/[A-Za-z0-9_\-]+", body)
    assert match is not None
    return match.group(0)


def test_resend_sends_the_invitation_again_with_the_same_link(
    client: TestClient, db: Session
) -> None:
    """Segment 20S rung 4: Resend invitation writes a second invitation
    email, sent as the operator, with the link already in the reviewer's
    inbox; it is audited."""
    session, reviewer, invitation = _sent(client, db, "resend-same")
    first = db.execute(
        select(EmailOutbox).where(EmailOutbox.invitation_id == invitation.id)
    ).scalar_one()

    response = _resend(client, session, reviewer)
    assert response.status_code == 303
    rows = (
        db.execute(
            select(EmailOutbox)
            .where(EmailOutbox.invitation_id == invitation.id)
            .order_by(EmailOutbox.id)
        )
        .scalars()
        .all()
    )
    assert len(rows) == 2
    second = rows[1]
    assert second.kind == "invitation"
    assert second.status == "sent" and second.backend == "graph"
    assert _invite_link(second.body) == _invite_link(first.body)
    assert db.execute(
        select(AuditEvent).where(AuditEvent.event_type == "invitation.resent")
    ).scalar_one()


def test_resend_works_on_a_closed_session_and_gives_the_reviewers_end(
    client: TestClient, db: Session
) -> None:
    """Segment 20S rung 4: an extended reviewer's resend goes out after the
    close, and its `$deadline` is their own End."""
    session, reviewer, invitation = _sent(client, db, "resend-closed")
    client.post(f"/operator/sessions/{session.public_id}/workflow/close")
    db.refresh(session)
    later = datetime.now(UTC) + timedelta(days=2)
    client.post(_end_url(session, reviewer), data={"end_at": _box(later)})
    db.refresh(reviewer)
    assert reviewer.end_at is not None

    assert _resend(client, session, reviewer).status_code == 303
    last = (
        db.execute(
            select(EmailOutbox)
            .where(EmailOutbox.invitation_id == invitation.id)
            .order_by(EmailOutbox.id.desc())
        )
        .scalars()
        .first()
    )
    assert last is not None
    assert later.strftime("%Y-%m-%d %H:%M") in last.body


def test_resend_refuses_an_unsent_invitation(client: TestClient, db: Session) -> None:
    """Segment 20S rung 4: nothing has been sent, so there is nothing to
    resend; the route refuses and queues nothing."""
    session = _ready_session(client, db, code="resend-unsent")
    reviewer = db.execute(select(Reviewer).where(Reviewer.session_id == session.id)).scalar_one()
    assert _resend(client, session, reviewer).status_code == 409
    assert (
        db.execute(select(EmailOutbox).where(EmailOutbox.session_id == session.id)).first() is None
    )


def test_detail_page_url_region_distinguishes_its_states(client: TestClient, db: Session) -> None:
    """`no URL` and `no invitation` are different, and say different things.

    Added after a cold read showed the three-way branch entirely
    unpinned: deleting the third branch left the suite at 48 passed.
    The rung's own mutation run had scored this CAUGHT, but that mutant
    rewrote `{% elif %}` to a second `{% else %}` and so was a Jinja
    syntax error — every render failed, which proves nothing about the
    assertions. A mutant that breaks the template is not a mutant.

    The distinction is real: `generate_invitations` discards the raw
    token (`invitations.py:170`), so the URL is recoverable only from
    the body of the email that carried it. An invitation can exist with
    no URL ever issued; an absent invitation is a different state, and
    the third branch names the action that fixes it.
    """
    # The three states have to be walked in order, and since 19Q.2
    # rung 3 the middle one is reached by Prepare rather than by a
    # `POST /invitations/generate`. Start with the fixture that has no
    # invitations at all, then revert and Prepare to create one.
    session = _ready_session_without_invitations(client, db, "drill-3way")
    reviewer = db.execute(select(Reviewer).where(Reviewer.session_id == session.id)).scalar_one()
    url = f"/operator/sessions/{session.public_id}/invitations/reviewers/{reviewer.id}"

    # No invitation: the card names the action, not the missing URL.
    card = _invitation_card(client.get(url).text)
    assert "creates one invitation per eligible reviewer" in card
    assert "No invitation URL has been issued yet." not in card

    client.post(
        f"/operator/sessions/{session.public_id}/revert",
        data={"confirm": "true"},
        follow_redirects=False,
    )
    response = client.post(
        f"/operator/sessions/{session.public_id}/workflow/prepare",
        follow_redirects=False,
    )
    assert response.status_code == 303, response.text

    # Invitation created, never sent: now it IS the missing URL.
    card = _invitation_card(client.get(url).text)
    assert "No invitation URL has been issued yet." in card
    assert "creates one invitation per eligible reviewer" not in card

    # Sent: the URL itself, and neither fallback. Per-row Send is
    # `ready`-only (B17, 2026-10-02), so activate first.
    response = client.post(
        f"/operator/sessions/{session.public_id}/activate",
        data={"acknowledge_warnings": "true"},
        follow_redirects=False,
    )
    assert response.status_code == 303, response.text
    invitation = db.execute(
        select(Invitation).where(Invitation.session_id == session.id)
    ).scalar_one()
    response = client.post(
        f"/operator/sessions/{session.public_id}/invitations/{invitation.id}/send",
        follow_redirects=False,
    )
    assert response.status_code == 303, response.text
    card = _invitation_card(client.get(url).text)
    assert "/me/invite/" in card
    assert "No invitation URL has been issued yet." not in card
    assert "creates one invitation per eligible reviewer" not in card


def test_detail_page_after_regenerate_reports_the_current_token(
    client: TestClient, db: Session
) -> None:
    """Regenerate resets the invitation; the card follows the invitation.

    `regenerate_token` clears `sent_at` and `last_reminder_at` (author,
    2026-09-18: a reminder on the old token reminded no one of the new
    one) but leaves every outbox row alone. The previous URL is still
    recoverable from the outbox but no longer shown, since its token is
    dead (`test_detail_page_hides_a_regenerated_link`, findings Cc4).
    """
    session = _ready_session(client, db, code="drill-regen")
    invitation = db.execute(
        select(Invitation).where(Invitation.session_id == session.id)
    ).scalar_one()
    client.post(f"/operator/sessions/{session.public_id}/invitations/{invitation.id}/send")
    client.post(f"/operator/sessions/{session.public_id}/invitations/{invitation.id}/remind")
    client.post(f"/operator/sessions/{session.public_id}/invitations/{invitation.id}/regenerate")
    db.refresh(invitation)
    assert invitation.sent_at is None, "premise: regenerate cleared the send"
    assert invitation.last_reminder_at is None, "premise: regenerate cleared the reminder"

    body = client.get(
        f"/operator/sessions/{session.public_id}/invitations/reviewers/{invitation.reviewer_id}"
    ).text
    facts = _invitation_facts(body)
    assert _CREATED in facts
    # Two em-dashes: Send recorded and Last reminder are both empty for
    # the new token.
    assert facts.count(_NO_DATE) == 2
    # No delivery pill: the old token's outbox row is `queued`, which
    # would render one, so this proves the pending-after-regenerate gate.
    assert _DELIVERY("queued") not in facts


def test_detail_page_shows_a_sent_link_as_it_resolves_now(client: TestClient, db: Session) -> None:
    """findings C1: the card shows the last email's link built again from
    its token, so one sent under another prefix (before the move under
    ``/reviewrobin``) shows as the link that works now."""
    from app.db.models import EmailOutbox

    session = _ready_session(client, db, code="drill-prefix-url")
    invitation = db.execute(
        select(Invitation).where(Invitation.session_id == session.id)
    ).scalar_one()
    page = f"/operator/sessions/{session.public_id}/invitations/reviewers/{invitation.reviewer_id}"
    client.post(f"/operator/sessions/{session.public_id}/invitations/{invitation.id}/send")
    current = must_search(r"https?://[^\s<>\"]*/me/invite/[\w-]+", client.get(page).text).group(0)
    outbox = db.execute(
        select(EmailOutbox).where(EmailOutbox.invitation_id == invitation.id)
    ).scalar_one()
    # The suite mounts the app at the root, so a prefix it no longer has
    # stands in for the one it gained.
    old = current.replace("/me/invite/", "/old-prefix/me/invite/")
    outbox.body = outbox.body.replace(current, old)
    db.commit()

    body = client.get(page).text
    assert current in body
    assert old not in body.replace(current, "")


def test_detail_page_hides_a_regenerated_link(client: TestClient, db: Session) -> None:
    """findings Cc4: after Regenerate the last email's link no longer
    resolves, so the card says the new link has not been sent rather
    than showing the dead one; the next send shows the live link."""
    session = _ready_session(client, db, code="drill-regen-url")
    invitation = db.execute(
        select(Invitation).where(Invitation.session_id == session.id)
    ).scalar_one()
    page = f"/operator/sessions/{session.public_id}/invitations/reviewers/{invitation.reviewer_id}"
    base = f"/operator/sessions/{session.public_id}/invitations/{invitation.id}"
    client.post(f"{base}/send")
    sent_body = client.get(page).text
    old_url = must_search(r"\S*/me/invite/[\w-]+", sent_body).group(0)

    client.post(f"{base}/regenerate")
    body = client.get(page).text
    assert old_url not in body
    assert "/me/invite/" not in body
    assert "The invitation link was regenerated." in body
    # Nothing is delivered while sending is off, so the notice does not
    # say the earlier link was "sent" to anyone (findings Fc3).
    assert "the earlier link no longer works" in body
    assert "sent before" not in body
    assert "No invitation URL has been issued yet." not in body

    client.post(f"{base}/send")
    body = client.get(page).text
    assert "/me/invite/" in body
    assert old_url not in body
    assert "The invitation link was regenerated." not in body


def test_detail_page_reports_a_failed_delivery(client: TestClient, db: Session) -> None:
    """The Invitation card carries delivery state, `failed` included.

    Item 6 open question 5. `invitation.sent_at` says a send was
    attempted on the current token; the outbox row says what became of
    it. Rung 2a moved the card off the outbox for the *dates*, which
    was right — these are different facts — so the card now carries
    both rather than picking one.

    Nothing writes `failed` yet: `send_invitation` flips the row to
    `sent` in the same call, and Segment 14B Part A lights up the real
    transport that will. The status is set directly here because the
    column already accepts the model's full `EMAIL_OUTBOX_STATUSES`
    and the card must not wait for the producer to exist.
    """
    session = _ready_session(client, db, code="drill-failed")
    invitation = db.execute(
        select(Invitation).where(Invitation.session_id == session.id)
    ).scalar_one()
    client.post(f"/operator/sessions/{session.public_id}/invitations/{invitation.id}/send")
    outbox = db.execute(
        select(EmailOutbox).where(EmailOutbox.invitation_id == invitation.id)
    ).scalar_one()
    assert "failed" in EMAIL_OUTBOX_STATUSES, "premise: the model allows it"
    outbox.status = "failed"
    db.commit()

    facts = _invitation_facts(
        client.get(
            f"/operator/sessions/{session.public_id}/invitations/reviewers/{invitation.reviewer_id}"
        ).text
    )
    # The send time stays — the attempt happened — and the state joins it.
    assert _CREATED in facts
    assert _DELIVERY("failed") in facts
    # One em-dash only, and it is Last reminder's: the send attempt
    # happened, so Send recorded keeps its timestamp and gains the state
    # beside it rather than being replaced by it.
    assert facts.count(_NO_DATE) == 1


def test_detail_page_shows_no_delivery_pill_on_an_ordinary_send(
    client: TestClient, db: Session
) -> None:
    """`sent` is the ordinary case and earns no pill of its own.

    The counterpart to the test above: without this, rendering the
    status unconditionally would pass there and clutter every card.
    """
    session = _ready_session(client, db, code="drill-sent-ok")
    invitation = db.execute(
        select(Invitation).where(Invitation.session_id == session.id)
    ).scalar_one()
    client.post(f"/operator/sessions/{session.public_id}/invitations/{invitation.id}/send")
    facts = _invitation_facts(
        client.get(
            f"/operator/sessions/{session.public_id}/invitations/reviewers/{invitation.reviewer_id}"
        ).text
    )
    # Asserted as whole pill markup, not as the word: when Segment 14B
    # restores the label "Email sent:", "sent" is a substring of it
    # again, and a bare `not in` would fail on the label and prove
    # nothing about the pill.
    assert _DELIVERY("sent") not in facts, (
        "an ordinary send shows its timestamp, not a redundant pill"
    )
    assert "Sent:" in facts, "premise: the slot is there"


def test_table_and_card_agree_on_a_failed_delivery(client: TestClient, db: Session) -> None:
    """One fact, one reading, on both surfaces.

    19P.6 rung 3, after a cold read. Rung 2b gave the drill-in card a
    delivery-state pill and claimed the value was "rendered, never
    enumerated" — true of that template, false of this page: the table
    branched on `sent` / `queued` and sent everything else to an
    `{% else %}` printing the literal `not sent`. So a failed row read
    `not sent` in the table and `failed` one click away, which is the
    genre of contradiction this item exists to close.
    """
    session = _ready_session(client, db, code="tbl-card-agree")
    invitation = db.execute(
        select(Invitation).where(Invitation.session_id == session.id)
    ).scalar_one()
    client.post(f"/operator/sessions/{session.public_id}/invitations/{invitation.id}/send")
    outbox = db.execute(
        select(EmailOutbox).where(EmailOutbox.invitation_id == invitation.id)
    ).scalar_one()
    outbox.status = "failed"
    db.commit()

    table = client.get(f"/operator/sessions/{session.public_id}/invitations").text
    assert _DELIVERY("failed") in table
    assert _DELIVERY("not sent") not in table, (
        "the table must not relabel a failed delivery as never sent"
    )
    facts = _invitation_facts(
        client.get(
            f"/operator/sessions/{session.public_id}/invitations/reviewers/{invitation.reviewer_id}"
        ).text
    )
    assert _DELIVERY("failed") in facts


def test_delivery_pill_does_not_need_a_send_timestamp(client: TestClient, db: Session) -> None:
    """A failed send shows its state even with no delivery date.

    Codex, on 19P.6 rung 3's PR: the pill was gated on
    `invitation.sent_at`, so a `queued` / `sending` / `failed` row whose
    timestamp is still NULL rendered an em-dash and nothing else —
    hiding exactly what the pill exists to show. Unreachable today,
    because `send_invitation` writes `sent_at` and `status="sent"` in
    one breath, but the shape a 14B async dispatch would produce.

    Simulated by clearing `sent_at` while leaving `status` alone, which
    is precisely the divergence at issue. The counterpart —
    `test_detail_page_after_regenerate_reports_the_current_token` —
    pins the case that stops this from being a plain ungating: there
    `status` is back to `pending`, and no pill renders.
    """
    session = _ready_session(client, db, code="drill-nodate")
    invitation = db.execute(
        select(Invitation).where(Invitation.session_id == session.id)
    ).scalar_one()
    client.post(f"/operator/sessions/{session.public_id}/invitations/{invitation.id}/send")
    outbox = db.execute(
        select(EmailOutbox).where(EmailOutbox.invitation_id == invitation.id)
    ).scalar_one()
    outbox.status = "failed"
    invitation.sent_at = None
    db.commit()
    assert invitation.status != "pending", (
        "premise: the current token has been sent, only the date is absent"
    )

    facts = _invitation_facts(
        client.get(
            f"/operator/sessions/{session.public_id}/invitations/reviewers/{invitation.reviewer_id}"
        ).text
    )
    assert _DELIVERY("failed") in facts, (
        "the state must not depend on the timestamp being populated"
    )
    # The date slot is honestly empty — two facts, not one standing in
    # for the other.
    assert facts.count(_NO_DATE) == 2


def test_regenerate_clears_a_stale_delivery_pill(client: TestClient, db: Session) -> None:
    """A rotated token reports nothing about the old token's delivery.

    This is the test that stops the pill from simply being ungated.
    Measured: after a send whose outbox row reads `failed`, a
    **Regenerate** leaves `invitation.sent_at` NULL and `status` back at
    `pending`, while `most_recent_invitation_status` still returns
    `failed` — the previous token's fate, for a token that has been
    rotated and never sent.

    Written after a mutation run showed the sibling regenerate test
    could not catch this: its outbox row is `sent`, which renders no
    pill under any gate, so removing the gate entirely still passed.
    """
    session = _ready_session(client, db, code="drill-stale-pill")
    invitation = db.execute(
        select(Invitation).where(Invitation.session_id == session.id)
    ).scalar_one()
    client.post(f"/operator/sessions/{session.public_id}/invitations/{invitation.id}/send")
    outbox = db.execute(
        select(EmailOutbox).where(EmailOutbox.invitation_id == invitation.id)
    ).scalar_one()
    outbox.status = "failed"
    db.commit()
    client.post(f"/operator/sessions/{session.public_id}/invitations/{invitation.id}/regenerate")
    db.refresh(invitation)
    assert invitation.status == "pending", "premise: the token was rotated"
    assert inv_service.most_recent_invitation_status(db, invitation_id=invitation.id) == "failed", (
        "premise: the stale status is still what the outbox reports"
    )

    facts = _invitation_facts(
        client.get(
            f"/operator/sessions/{session.public_id}/invitations/reviewers/{invitation.reviewer_id}"
        ).text
    )
    assert _DELIVERY("failed") not in facts, (
        "the previous token's delivery must not be reported for this one"
    )


def _drill_in(client: TestClient, db: Session, code: str) -> tuple[ReviewSession, Invitation, str]:
    session = _ready_session(client, db, code=code)
    invitation = db.execute(
        select(Invitation).where(Invitation.session_id == session.id)
    ).scalar_one()
    page = f"/operator/sessions/{session.public_id}/invitations/reviewers/{invitation.reviewer_id}"
    return session, invitation, page


def _latest_email(db: Session, invitation: Invitation, kind: str) -> EmailOutbox:
    return (
        db.execute(
            select(EmailOutbox)
            .where(EmailOutbox.invitation_id == invitation.id, EmailOutbox.kind == kind)
            .order_by(EmailOutbox.id.desc())
        )
        .scalars()
        .first()
    ) or pytest.fail(f"no {kind} email")


def test_detail_page_says_why_the_last_emails_failed(client: TestClient, db: Session) -> None:
    """findings B1 (2026-12-23): the stored reason shows, and goes once
    the link it was for is regenerated."""
    session, invitation, page = _drill_in(client, db, "drill-why-failed")
    base = f"/operator/sessions/{session.public_id}/invitations/{invitation.id}"
    client.post(f"{base}/send")
    client.post(f"{base}/remind")
    assert "data-email-failure" not in client.get(page).text
    for kind, reason in (("invitation", "Mailbox is full."), ("reminder", "Refused <there>.")):
        row = _latest_email(db, invitation, kind)
        row.status, row.error_message = "failed", reason
    db.commit()
    card = _invitation_card(client.get(page).text)
    assert "Last invitation email failed. Mailbox is full." in card
    assert "Last reminder email failed. Refused &lt;there&gt;." in card

    client.post(f"{base}/regenerate")
    assert "data-email-failure" not in client.get(page).text


def test_detail_page_shows_no_url_until_an_email_goes_out(client: TestClient, db: Session) -> None:
    """findings B7 (2026-12-23): a scheduled email still waiting, or one
    that failed, has put no link in front of the reviewer."""
    session, invitation, page = _drill_in(client, db, "drill-unsent-url")
    client.post(f"/operator/sessions/{session.public_id}/invitations/{invitation.id}/send")
    row = _latest_email(db, invitation, "invitation")
    for status in ("queued", "failed"):
        # What the clock leaves: the row written, the invitation pending.
        invitation.status, invitation.sent_at, row.status = "pending", None, status
        db.commit()
        card = _invitation_card(client.get(page).text)
        assert "/me/invite/" not in card, status
        assert "No invitation URL has been issued yet." in card, status
    row.status = "sent"
    db.commit()
    assert "/me/invite/" in _invitation_card(client.get(page).text)

    # A later resend that failed leaves the link the first one carried.
    again = EmailOutbox(
        session_id=session.id,
        reviewer_id=invitation.reviewer_id,
        invitation_id=invitation.id,
        kind="invitation",
        to_email=row.to_email,
        subject=row.subject,
        body=row.body,
        status="failed",
        error_message="Refused.",
    )
    db.add(again)
    db.commit()
    card = _invitation_card(client.get(page).text)
    assert "/me/invite/" in card and "Last invitation email failed. Refused." in card


def _outbox_row(invitation: Invitation, sent: EmailOutbox, **changes: str) -> EmailOutbox:
    values = {"kind": "invitation", "body": sent.body, "status": "sent", **changes}
    return EmailOutbox(
        session_id=invitation.session_id,
        reviewer_id=invitation.reviewer_id,
        invitation_id=invitation.id,
        to_email=sent.to_email,
        subject=sent.subject,
        **values,
    )


@pytest.mark.parametrize("message", sorted(email_send.UNCERTAIN_MESSAGES))
def test_detail_page_keeps_the_url_of_an_email_that_may_have_gone(
    client: TestClient, db: Session, message: str
) -> None:
    session, invitation, page = _drill_in(client, db, "drill-uncertain")
    client.post(f"/operator/sessions/{session.public_id}/invitations/{invitation.id}/send")
    row = _latest_email(db, invitation, "invitation")
    row.status, row.error_message = "failed", message
    db.commit()
    assert "/me/invite/" in _invitation_card(client.get(page).text)


def test_detail_page_shows_the_url_a_reminder_carried(client: TestClient, db: Session) -> None:
    session, invitation, page = _drill_in(client, db, "drill-reminder-url")
    client.post(f"/operator/sessions/{session.public_id}/invitations/{invitation.id}/send")
    row = _latest_email(db, invitation, "invitation")
    invitation.status, row.status, row.error_message = "pending", "failed", "Refused."
    db.add(_outbox_row(invitation, row, kind="reminder"))
    db.commit()
    assert "/me/invite/" in _invitation_card(client.get(page).text)


def test_detail_page_claims_no_regenerate_after_two_refused_sends(
    client: TestClient, db: Session
) -> None:
    """A Send after a refused one mints a new link; nobody regenerated."""
    session, invitation, page = _drill_in(client, db, "drill-two-refused")
    client.post(f"/operator/sessions/{session.public_id}/invitations/{invitation.id}/send")
    row = _latest_email(db, invitation, "invitation")
    invitation.status, row.status, row.error_message = "pending", "failed", "Refused."
    dead = re.sub(r"/me/invite/[\w-]+", "/me/invite/old-token", row.body)
    db.add(_outbox_row(invitation, row, body=dead, status="failed", error_message="Refused."))
    db.commit()
    card = _invitation_card(client.get(page).text)
    assert "No invitation URL has been issued yet." in card
    assert "regenerated" not in card


def test_per_row_remind_redirects_to_invitations_page(client: TestClient, db: Session) -> None:
    session = _ready_session(client, db, code="remind-redir")
    invitation = db.execute(
        select(Invitation).where(Invitation.session_id == session.id)
    ).scalar_one()
    client.post(f"/operator/sessions/{session.public_id}/invitations/{invitation.id}/send")
    response = client.post(
        f"/operator/sessions/{session.public_id}/invitations/{invitation.id}/remind",
        follow_redirects=False,
    )
    assert response.status_code == 303
    assert response.headers["location"].endswith(
        f"/operator/sessions/{session.public_id}/invitations?email=sent"
    )


def test_per_row_remind_refuses_an_inactive_reviewer(client: TestClient, db: Session) -> None:
    """Per-row Remind carries per-row Send's eligibility gate: a reminder
    carries the invite link, and an inactive reviewer must not be sent
    it (author's ruling, 2026-10-02). The button is off the table for
    them, so this is the direct-POST / stale-tab path. The positive
    control is ``test_per_row_remind_redirects_to_invitations_page``."""
    session = _ready_session(client, db, code="remind-inactive")
    invitation = db.execute(
        select(Invitation).where(Invitation.session_id == session.id)
    ).scalar_one()
    client.post(f"/operator/sessions/{session.public_id}/invitations/{invitation.id}/send")
    reviewer = db.get(Reviewer, invitation.reviewer_id)
    assert reviewer is not None
    reviewer.status = "inactive"
    db.commit()

    response = client.post(
        f"/operator/sessions/{session.public_id}/invitations/{invitation.id}/remind",
        follow_redirects=False,
    )
    assert response.status_code == 409, response.text

    assert (
        db.execute(
            select(EmailOutbox).where(
                EmailOutbox.invitation_id == invitation.id,
                EmailOutbox.kind == inv_service.REMINDER_KIND,
            )
        ).first()
        is None
    )
    db.refresh(invitation)
    assert invitation.last_reminder_at is None


def test_remind_incomplete_refuses_and_its_service_reminds(client: TestClient, db: Session) -> None:
    session = _ready_session(client, db, code="bulk-remind")
    invitation = db.execute(
        select(Invitation).where(Invitation.session_id == session.id)
    ).scalar_one()
    client.post(f"/operator/sessions/{session.public_id}/invitations/{invitation.id}/send")
    # The bulk route refuses until 14G (findings L2); its service still
    # reminds the incomplete, for 14G to dispatch.
    response = client.post(
        f"/operator/sessions/{session.public_id}/invitations/remind-incomplete",
        follow_redirects=False,
    )
    assert response.status_code == 409
    assert bulk_remind_incomplete(db, session).sent_count == 1
    # A reminder outbox row was written.
    reminder_count = len(
        db.execute(
            select(EmailOutbox).where(
                EmailOutbox.session_id == session.id,
                EmailOutbox.kind == "reminder",
            )
        )
        .scalars()
        .all()
    )
    assert reminder_count == 1


def test_invitations_remind_incomplete_409_while_session_draft(
    client: TestClient, db: Session
) -> None:
    """The bulk reminder is ``ready``-only. The route 409s whatever the
    state until 14G (findings L2), so the state gate is the service's."""
    from app.services import session_guard

    session = _create_session(client, db, "bulk-draft")
    response = client.post(
        f"/operator/sessions/{session.public_id}/invitations/remind-incomplete",
        follow_redirects=False,
    )
    assert response.status_code == 409
    with pytest.raises(session_guard.SessionStateConflict):
        bulk_remind_incomplete(db, session)


def test_send_invitation_populates_cc_bcc_from_override_json(
    client: TestClient, db: Session
) -> None:
    session = _ready_session(client, db, code="cc-bcc")
    # Operator sets CC + BCC on the session's email_template_overrides
    # (the editor surface from Segment 11E PR 2 writes this same shape).
    session.email_template_overrides = {
        "invitation_cc": "ops@example.edu",
        "invitation_bcc": "audit@example.edu, archive@example.edu",
    }
    db.commit()

    invitation = db.execute(
        select(Invitation).where(Invitation.session_id == session.id)
    ).scalar_one()
    client.post(f"/operator/sessions/{session.public_id}/invitations/{invitation.id}/send")

    outbox = db.execute(
        select(EmailOutbox).where(EmailOutbox.invitation_id == invitation.id)
    ).scalar_one()
    assert outbox.cc_emails == "ops@example.edu"
    assert outbox.bcc_emails == "audit@example.edu, archive@example.edu"


def test_send_reminder_populates_cc_bcc_from_override_json(client: TestClient, db: Session) -> None:
    session = _ready_session(client, db, code="rem-cc-bcc")
    session.email_template_overrides = {
        "reminder_cc": "ops@example.edu",
        "reminder_bcc": "archive@example.edu",
    }
    db.commit()

    invitation = db.execute(
        select(Invitation).where(Invitation.session_id == session.id)
    ).scalar_one()
    client.post(f"/operator/sessions/{session.public_id}/invitations/{invitation.id}/send")
    client.post(f"/operator/sessions/{session.public_id}/invitations/{invitation.id}/remind")

    reminder = db.execute(
        select(EmailOutbox).where(
            EmailOutbox.invitation_id == invitation.id,
            EmailOutbox.kind == "reminder",
        )
    ).scalar_one()
    assert reminder.cc_emails == "ops@example.edu"
    assert reminder.bcc_emails == "archive@example.edu"


def test_send_omits_cc_bcc_when_overrides_blank(client: TestClient, db: Session) -> None:
    session = _ready_session(client, db, code="cc-bcc-blank")
    # No overrides set at all.
    invitation = db.execute(
        select(Invitation).where(Invitation.session_id == session.id)
    ).scalar_one()
    client.post(f"/operator/sessions/{session.public_id}/invitations/{invitation.id}/send")
    outbox = db.execute(
        select(EmailOutbox).where(EmailOutbox.invitation_id == invitation.id)
    ).scalar_one()
    assert outbox.cc_emails is None
    assert outbox.bcc_emails is None


# --------------------------------------------------------------------------- #
# Filter strip — status + search (Segment 11C Part 1 follow-up)
# --------------------------------------------------------------------------- #


def _ready_session_with_two_reviewers(client: TestClient, db: Session, code: str) -> ReviewSession:
    """Helper: ready session with two reviewers (rae + ren) so we can
    exercise filters that narrow to one row."""
    session = _create_session(client, db, code)
    client.post(
        f"/operator/sessions/{session.public_id}/reviewers/import",
        files={
            "file": (
                "r.csv",
                b"ReviewerName,ReviewerEmail\nRae,rae@example.edu\nRen,ren@example.edu\n",
                "text/csv",
            )
        },
        follow_redirects=False,
    )
    client.post(
        f"/operator/sessions/{session.public_id}/reviewees/import",
        files={
            "file": (
                "e.csv",
                b"RevieweeName,RevieweeEmail\nCarol,carol@example.edu\n",
                "text/csv",
            )
        },
        follow_redirects=False,
    )
    pin_full_matrix_on_all_instruments(db, session.id)
    generate_via_page_button(client, session.id)
    _activate(client, session.id)
    db.refresh(session)
    return session


def test_invitations_filter_strip_renders(client: TestClient, db: Session) -> None:
    session = _ready_session(client, db, code="filt-strip")
    body = client.get(f"/operator/sessions/{session.public_id}/invitations").text
    # Status dropdown lands with the four mapped options + All.
    assert '<option value="all"' in body
    assert '<option value="not_sent"' in body
    assert '<option value="not_started"' in body
    assert '<option value="in_progress"' in body
    assert '<option value="submitted"' in body
    # Search input renders, no Clear link when no filter active.
    assert 'name="q"' in body
    assert ">Clear</a>" not in body


def _strip_datalist(body: str) -> str:
    """Return the response body with `<datalist>` blocks removed.

    The Manage Invitations / Responses typeahead datalist legitimately
    contains every option regardless of the active filter, so
    "excluded reviewer not in body" assertions need to look at
    everything *outside* the datalist."""
    return re.sub(r"<datalist[^>]*>.*?</datalist>", "", body, flags=re.DOTALL)


def test_the_count_line_sits_with_the_table_not_the_filter_row(
    client: TestClient, db: Session
) -> None:
    """Segment 19I Item 10 — the count moved out of `.filter-actions`
    to the top-left of the table card, in the rosters' class, so all
    seven preview pages report the same way in the same place.

    `Clear` and the submit stay in the actions row: they are actions,
    and the count is a report about the rows below.

    **19P.5 rung 3 moved the filter into the table card's toolbar**, so
    "with the table, not the filter row" is now a claim about the two
    panes rather than about two cards. The submit is `Search` there,
    not `Apply` — the label the other five pages use.
    """
    session = _ready_session_with_two_reviewers(client, db, "inv-count-line")

    body = client.get(f"/operator/sessions/{session.public_id}/invitations?q=rae").text

    # Left pane: what the table is showing.
    left = body[body.index('<div class="toolbar-pane toolbar-left">') :]
    left = left[: left.index('<div class="toolbar-pane toolbar-right">')]
    assert '<p class="muted table-showing-hint">' in left
    assert "Showing 1 reviewer." in left

    # Right pane's actions row: the controls, and no report.
    start = body.index('<div class="filter-actions">')
    actions = body[start : body.index("</div>", start)]
    assert "Showing" not in actions
    assert ">Clear</a>" in actions
    assert ">Search</button>" in actions
    assert ">Apply</button>" not in actions


def test_the_count_line_is_absent_when_no_filter_narrows(client: TestClient, db: Session) -> None:
    """`Showing 2 of 2` is noise — the rule Item 4 set for the
    rosters, now shared. Note this page is **uncapped** by decision
    (19I Item 10), so the cap branch can never fire here: absent or
    the plain filter count are its only two states."""
    session = _ready_session_with_two_reviewers(client, db, "inv-count-quiet")

    body = client.get(f"/operator/sessions/{session.public_id}/invitations").text

    assert '<p class="muted table-showing-hint">' not in body
    assert "more not shown" not in body


def test_invitations_filter_status_narrows_rows(client: TestClient, db: Session) -> None:
    session = _ready_session_with_two_reviewers(client, db, "filt-status")
    # Send invitation for Rae only — Ren stays "not sent".
    invitation_rae = (
        db.execute(
            select(Invitation)
            .join(Invitation.reviewer)
            .where(Invitation.session_id == session.id)
            .order_by(Invitation.id)
        )
        .scalars()
        .first()
    )
    assert invitation_rae is not None
    client.post(f"/operator/sessions/{session.public_id}/invitations/{invitation_rae.id}/send")
    # Filter to "Not yet sent" → only Ren.
    body = _strip_datalist(
        client.get(f"/operator/sessions/{session.public_id}/invitations?status=not_sent").text
    )
    assert "ren@example.edu" in body
    assert "rae@example.edu" not in body
    # Clear link surfaces when filter is active.
    assert ">Clear</a>" in body
    # The count line renders — with the noun this page is organised
    # around. Invitations is one row per *reviewer*, so it says
    # "reviewers" even though the rows are invitations (19I Item 10).
    assert "Showing 1 reviewer." in body


def test_invitations_filter_search_narrows_rows(client: TestClient, db: Session) -> None:
    session = _ready_session_with_two_reviewers(client, db, "filt-search")
    # Search by partial email.
    body = _strip_datalist(
        client.get(f"/operator/sessions/{session.public_id}/invitations?q=rae").text
    )
    assert "rae@example.edu" in body
    assert "ren@example.edu" not in body
    # Search is case-insensitive.
    body = _strip_datalist(
        client.get(f"/operator/sessions/{session.public_id}/invitations?q=REN").text
    )
    assert "ren@example.edu" in body


def test_invitations_filter_no_match_shows_empty_message(client: TestClient, db: Session) -> None:
    session = _ready_session_with_two_reviewers(client, db, "filt-empty")
    body = client.get(f"/operator/sessions/{session.public_id}/invitations?q=nobody").text
    assert "No reviewers match the current filter." in body


# --------------------------------------------------------------------------- #
# Bulk regenerate-all (Segment 11C Part 1 follow-up)
# --------------------------------------------------------------------------- #


def test_regenerate_all_rotates_every_token_and_resets_status(
    client: TestClient, db: Session
) -> None:
    session = _ready_session_with_two_reviewers(client, db, "regen-all-rot")
    # Send Rae's invitation so its status is "sent" and we can confirm
    # regenerate-all flips it back to "pending".
    rae_invitation = (
        db.execute(
            select(Invitation)
            .join(Invitation.reviewer)
            .where(Invitation.session_id == session.id)
            .order_by(Invitation.id)
        )
        .scalars()
        .first()
    )
    assert rae_invitation is not None
    client.post(f"/operator/sessions/{session.public_id}/invitations/{rae_invitation.id}/send")
    db.refresh(rae_invitation)
    rae_old_hash = rae_invitation.token_hash
    assert rae_invitation.status == "sent"

    response = client.post(
        f"/operator/sessions/{session.public_id}/invitations/regenerate-all",
        follow_redirects=False,
    )
    assert response.status_code == 303
    assert response.headers["location"].endswith(
        f"/operator/sessions/{session.public_id}/invitations"
    )

    rows = db.execute(select(Invitation).where(Invitation.session_id == session.id)).scalars().all()
    assert len(rows) == 2
    for inv in rows:
        assert inv.status == "pending"
        assert inv.sent_at is None
        assert inv.opened_at is None
    db.refresh(rae_invitation)
    assert rae_invitation.token_hash != rae_old_hash


def test_regenerate_all_writes_single_batch_audit_event(client: TestClient, db: Session) -> None:
    session = _ready_session_with_two_reviewers(client, db, "regen-all-audit")
    client.post(f"/operator/sessions/{session.public_id}/invitations/regenerate-all")

    audit_rows = (
        db.execute(
            select(AuditEvent).where(
                AuditEvent.session_id == session.id,
                AuditEvent.event_type == "invitations.regenerated",
            )
        )
        .scalars()
        .all()
    )
    assert len(audit_rows) == 1
    detail = audit_rows[0].detail
    assert detail is not None
    updated = detail["set_changes"]["updated"]
    assert len(updated) == 2
    assert all("invitation_id" in entry and "reviewer_id" in entry for entry in updated)


def test_regenerate_all_409_while_session_draft(client: TestClient, db: Session) -> None:
    session = _create_session(client, db, "regen-all-draft")
    response = client.post(
        f"/operator/sessions/{session.public_id}/invitations/regenerate-all",
        follow_redirects=False,
    )
    assert response.status_code == 409


def test_regenerate_all_with_zero_invitations_writes_no_audit(
    client: TestClient, db: Session
) -> None:
    session = _ready_session_without_invitations(client, db, "regen-all-empty")
    # Don't generate invitations.
    response = client.post(
        f"/operator/sessions/{session.public_id}/invitations/regenerate-all",
        follow_redirects=False,
    )
    assert response.status_code == 303
    audit_rows = (
        db.execute(
            select(AuditEvent).where(
                AuditEvent.session_id == session.id,
                AuditEvent.event_type == "invitations.regenerated",
            )
        )
        .scalars()
        .all()
    )
    assert audit_rows == []


def test_invitations_info_card_omits_bulk_action_buttons(client: TestClient, db: Session) -> None:
    """The info card on the Invitations page retired its bulk-
    action buttons (Generate invitations / Send all pending /
    Regenerate all / Send reminders) with the
    Workflow-card-as-Operations-chrome rollout. The card now
    reports an eight-counter lifecycle inventory only; the
    affordances those buttons covered live on the Workflow card's
    Create / Send invites / Send reminders super-buttons. The
    /invitations/regenerate-all route stays alive for the per-
    invitation regenerate flow (still surfaced in the per-row
    actions column)."""
    session = _ready_session(client, db, code="regen-all-btn")
    body = client.get(f"/operator/sessions/{session.public_id}/invitations").text
    # The card itself renders with its new info-list shape.
    assert 'id="invitations-info-card"' in body
    # Bulk-action buttons retire.
    assert "Regenerate all" not in body
    assert "Send all pending" not in body
    # The eight counters are present.
    for label in (
        "Eligible reviewers",
        "Invitations created",
        "Invitations sent",
        "Pending invitations",
        "Reminders sent",
        "Pending reminders",
        "Completed reviews",
        "Incomplete reviews",
    ):
        assert f">{label}\n" in body or label in body, label


# --------------------------------------------------------------------------- #
# 19Q Item 2 rung 1 — Send all respects eligibility
# --------------------------------------------------------------------------- #


def _two_reviewer_validated_session(client: TestClient, db: Session, code: str) -> ReviewSession:
    """A prepared session with two assigned, active reviewers."""
    session = _create_session(client, db, code)
    client.post(
        f"/operator/sessions/{session.public_id}/reviewers/import",
        files={
            "file": (
                "r.csv",
                b"ReviewerName,ReviewerEmail\nRae,rae@example.edu\nSam,sam@example.edu\n",
                "text/csv",
            )
        },
        follow_redirects=False,
    )
    client.post(
        f"/operator/sessions/{session.public_id}/reviewees/import",
        files={
            "file": (
                "e.csv",
                b"RevieweeName,RevieweeEmail\nCarol,carol@example.edu\n",
                "text/csv",
            )
        },
        follow_redirects=False,
    )
    pin_full_matrix_on_all_instruments(db, session.id)
    generate_via_page_button(client, session.id)
    response = client.post(
        f"/operator/sessions/{session.public_id}/workflow/prepare",
        follow_redirects=False,
    )
    assert response.status_code == 303, response.text
    db.refresh(session)
    return session


def _strand_an_invitation(
    client: TestClient, db: Session, session: ReviewSession, email: str
) -> Reviewer:
    """Invite both reviewers, then make one ineligible and re-Prepare.

    This is the live sequence, not a contrived one. `bulk_inactivate`
    flips `Reviewer.status` and leaves the invitation alone — stated at
    `app/web/routes_operator/_operations.py:561` — and lifecycle never
    deletes invitation rows (`scheduled_events/_invites.py:167-171`
    states the invariant; the only `delete(Invitation)` in the tree is
    `app/services/session_purge.py`), so the row survives
    the round trip to `draft` and back. The reviewer is then off the
    Manage Invitations table, which lists
    `monitoring.per_reviewer_progress` (assigned **and** active), while
    their `pending` row is still in the send set.
    """
    assert _pending_count(db, session.id) == 2

    stranded = db.execute(
        select(Reviewer).where(Reviewer.session_id == session.id, Reviewer.email == email)
    ).scalar_one()
    response = client.post(
        f"/operator/sessions/{session.public_id}/reviewers/bulk-inactivate",
        data={"reviewer_ids": [stranded.id]},
        follow_redirects=False,
    )
    assert response.status_code == 303, response.text

    # The edit invalidated the session; Prepare again so Send all is live.
    response = client.post(
        f"/operator/sessions/{session.public_id}/workflow/prepare",
        follow_redirects=False,
    )
    assert response.status_code == 303, response.text

    db.refresh(stranded)
    db.refresh(session)
    assert stranded.status != "active"
    # `workflow_prepare` answers 303 on a *failed* validation too, so
    # the status code above says nothing about the state we are in.
    # Without this the send-all tests could be exercising a refusal
    # rather than a filtered send.
    assert session.status in {"validated", "ready"}, (
        f"session is {session.status}; the re-Prepare did not validate, "
        "so Send all would refuse and these tests would prove nothing"
    )
    assert _pending_count(db, session.id) == 2, (
        "the stranded invitation must survive — if lifecycle started "
        "deleting these rows this test would pass for the wrong reason"
    )
    return stranded


def _pending_count(db: Session, session_id: int) -> int:
    return len(
        db.execute(
            select(Invitation).where(
                Invitation.session_id == session_id,
                Invitation.status == "pending",
            )
        )
        .scalars()
        .all()
    )


def test_send_all_skips_a_reviewer_who_is_no_longer_eligible(
    client: TestClient, db: Session
) -> None:
    """19Q Item 2 rung 1 — the operator Send all button.

    The Manage Invitations table lists only assigned, active reviewers,
    so before this fix the operator saw one row and the button emailed
    two people. **The page and the button disagreed about who is in
    the session**, and the one the operator could not see is the one
    who got the mail.
    """
    session = _two_reviewer_validated_session(db=db, client=client, code="sa-elig")
    stranded = _strand_an_invitation(client, db, session, "sam@example.edu")

    # The service: the bulk route refuses until 14G (findings L2).
    assert bulk_send_all(db, session) == 1

    recipients = {
        row.to_email
        for row in db.execute(
            select(EmailOutbox).where(EmailOutbox.session_id == session.id)
        ).scalars()
    }
    assert recipients == {"rae@example.edu"}, (
        f"Send all emailed {sorted(recipients)}; `{stranded.email}` is "
        "inactive and off the Manage Invitations table"
    )


def test_send_all_leaves_the_ineligible_invitation_pending(client: TestClient, db: Session) -> None:
    """Skipped, not consumed.

    Rung 1 filters the send set; it does not prune rows — that is
    explicitly out of scope, because deleting one risks removing a
    *sent* invitation still live in a reviewer's inbox. So the row must
    still be `pending` afterwards, ready to send if the reviewer is
    reactivated.
    """
    session = _two_reviewer_validated_session(db=db, client=client, code="sa-keep")
    stranded = _strand_an_invitation(client, db, session, "sam@example.edu")

    # The service: the bulk route refuses until 14G (findings L2).
    sent = bulk_send_all(db, session)
    # Both assertions below are satisfied by a send that never
    # happened — a state refusal, an error, or a Send all that became a
    # total no-op would all leave the row `pending` with a null
    # `sent_at`. So prove a send *did* happen first, and that the
    # eligible reviewer got theirs.
    assert sent == 1
    mailed = {
        row.to_email
        for row in db.execute(
            select(EmailOutbox).where(EmailOutbox.session_id == session.id)
        ).scalars()
    }
    assert mailed == {"rae@example.edu"}

    row = db.execute(
        select(Invitation).where(
            Invitation.session_id == session.id,
            Invitation.reviewer_id == stranded.id,
        )
    ).scalar_one()
    assert row.status == "pending"
    assert row.sent_at is None


def test_send_all_skips_an_active_reviewer_with_no_included_assignment(
    client: TestClient, db: Session
) -> None:
    """The other half of ineligibility, which had no test.

    `bulk_inactivate` was the only path exercised, and it moves
    `Reviewer.status`. Eligibility has a second limb — at least one
    `include=True` assignment — and a filter checking only the status
    would pass every other test in this file.

    **The exclusion is set directly, and the first draft of this test
    proved why.** It used `POST /assignments/bulk-inactivate` and then
    re-Prepared, and failed: Sam was mailed anyway. `workflow_prepare`
    runs `assignments.replace_assignments`
    (`app/web/routes_operator/_workflow.py:145`), which re-materialises
    every row from the instrument's pinned rule set
    (`app/services/assignments/_generate.py:826`), so a per-row
    exclusion is gone by the time Send all is reachable — the session
    has to pass through Prepare to be sendable at all. In the field
    this state comes from a **rule** that excludes the reviewer's
    pairs, which regeneration reproduces rather than undoes. Writing
    the column is the honest short-cut to that state; going through
    the rule engine would test the rule engine.
    """
    session = _two_reviewer_validated_session(db=db, client=client, code="sa-unassigned")
    assert _pending_count(db, session.id) == 2

    stranded = db.execute(
        select(Reviewer).where(
            Reviewer.session_id == session.id,
            Reviewer.email == "sam@example.edu",
        )
    ).scalar_one()
    rows = list(
        db.execute(
            select(Assignment).where(
                Assignment.session_id == session.id,
                Assignment.reviewer_id == stranded.id,
            )
        ).scalars()
    )
    assert rows, "fixture produced no assignments to exclude"
    for assignment in rows:
        assignment.include = False
    db.flush()
    db.commit()

    db.refresh(stranded)
    db.refresh(session)
    assert stranded.status == "active", (
        "this test is about the assignment limb; if the reviewer went "
        "inactive it collapses into the sibling test"
    )
    assert session.status in {"validated", "ready"}

    # The service: the bulk route refuses until 14G (findings L2).
    assert bulk_send_all(db, session) == 1

    mailed = {
        row.to_email
        for row in db.execute(
            select(EmailOutbox).where(EmailOutbox.session_id == session.id)
        ).scalars()
    }
    assert mailed == {"rae@example.edu"}


def test_pending_counter_counts_what_send_all_can_actually_send(
    client: TestClient, db: Session
) -> None:
    """The info-card pill and the button must agree.

    "Pending invitations" is a nonzero-is-attention pill
    (`spec/operations_pages.md`), so a count the operator cannot clear
    is worse than no count. Filtering the send set without filtering
    this counter would have left an ineligible reviewer's row showing
    amber permanently, with no control on the page able to act on it —
    the rung moving its own defect from the button to the counter
    rather than removing it.
    """
    session = _two_reviewer_validated_session(db=db, client=client, code="sa-pill")
    _strand_an_invitation(client, db, session, "sam@example.edu")

    # The service: the bulk route refuses until 14G (findings L2).
    bulk_send_all(db, session)

    rows = invitations_view_rows = inv_service.list_sendable_invitations(db, session.id)
    assert rows == [], "the eligible invitation was sent, so nothing is sendable"
    assert invitations_view_rows == []

    body = client.get(f"/operator/sessions/{session.public_id}/invitations").text
    assert "Pending invitations" in body
    # The stranded row is still `pending` in the table, and must not be
    # counted here — the counter is about what can still be sent.
    assert _pending_count(db, session.id) == 1
    marker = body.split("Pending invitations", 1)[1][:200]
    assert 'pill-count">0<' in marker, (
        f"the Pending invitations pill still counts the unsendable row; saw: {marker!r}"
    )


def test_send_one_refuses_a_reviewer_the_bulk_paths_would_skip(
    client: TestClient, db: Session
) -> None:
    """All three send paths agree, not two of three.

    The per-row Send button renders only for rows the table lists, so
    this is reachable by a direct POST or a stale tab. Before rung 1
    the route's own comment said it matched "the bulk send-path's
    active-only gate" — true when the bulk path had no gate at all,
    and a half-truth in the other direction once the bulk paths
    filtered on assigned-and-active.
    """
    session = _two_reviewer_validated_session(db=db, client=client, code="sa-one")
    stranded = _strand_an_invitation(client, db, session, "sam@example.edu")

    invitation = db.execute(
        select(Invitation).where(
            Invitation.session_id == session.id,
            Invitation.reviewer_id == stranded.id,
        )
    ).scalar_one()
    response = client.post(
        f"/operator/sessions/{session.public_id}/invitations/{invitation.id}/send",
        follow_redirects=False,
    )
    assert response.status_code == 409, response.text

    assert (
        db.execute(select(EmailOutbox).where(EmailOutbox.to_email == stranded.email)).first()
        is None
    )


def test_an_open_session_with_no_invitations_is_told_a_remedy_it_can_reach(
    client: TestClient, db: Session
) -> None:
    """The copy must name an action the state actually offers.

    19Q Item 2 rung 3's first attempt told a `ready` operator to
    "include an assignment for an active reviewer and run Prepare
    session again". Measured in that state: the Prepare button is not
    rendered (`prepare_visible` is `(is_draft and not is_setup_empty)
    or is_validated`), `POST /workflow/prepare` 303s to
    `super_step=precondition`, and every roster mutator 409s on
    `_require_editable`. **Both named remedies were unreachable in the
    only state where the copy renders** — found by the item's
    cumulative cold read, not by any test, which is why this exists.

    Revert is the way back, and it is not free: it closes every
    accepting instrument (`session_lifecycle.py`), so the copy says
    that rather than letting the operator discover it.
    """
    session = _ready_session_without_invitations(client, db, "open-noinv")

    # The premise, asserted rather than assumed — if Prepare ever
    # becomes reachable from `ready`, this test should fail and the
    # copy should go back to naming it.
    assert (
        client.post(
            f"/operator/sessions/{session.public_id}/workflow/prepare",
            follow_redirects=False,
        )
        .headers["location"]
        .find("super_step=precondition")
        != -1
    ), "Prepare is reachable from `ready` now; the copy below is stale"

    body = client.get(f"/operator/sessions/{session.public_id}").text
    assert "no invitations exist" in body
    assert "Revert to draft" in body
    assert "stops responses" in body
    assert "next-action-prepare-form" not in body, "the Prepare button renders here after all"


def _next_action_body(page: str) -> str:
    """The Workflow card's prose block, without its button row.

    Sliced rather than searched, because two of the three strings below
    occur elsewhere on the page. Measured on a rendered State 2 page:
    `"validate"` appears 9 more times, almost all of them
    `--lifecycle-validated-*` custom properties in `base.html`'s inline
    stylesheet, and `"invitation"` once more in the Operations nav
    tab's href. Only `"assignment pairs"` is unique to the copy, so a
    whole-page `in` would pass vacuously on the other two.
    """
    start = page.index('<div class="next-action-body">')
    return page[start : page.index("</div>", start)]


def test_the_copy_that_prompts_prepare_names_what_prepare_does(
    client: TestClient, db: Session
) -> None:
    """State 2 is the only Workflow-card copy an operator reads
    *before* pressing Prepare, and until 19Q Item 3 it named two of
    Prepare's three effects — the assignment pairs and the validation,
    but not the invitations 19Q Item 2 rung 2 moved into
    ``workflow_prepare``. States 4 and 7 both name invitation creation,
    so the card explained it only to an operator who had already run
    the thing, or who had reached a state where running it was the
    remedy.

    Nothing asserted this string, which is how it stayed stale through
    the rung that made it wrong: ``ready for prime time`` appeared in
    ``spec/workflow_card.md`` and in no test at all.

    Pinned by **effect**, not by sentence. The three claims must be
    named, and the third must also be true — a copy test that only
    greps for the word would still pass on the day Prepare stopped
    creating invitations, which is the failure worth catching.
    """
    session = _create_session(client, db, "state2-copy")
    _populate(client, db, session.id, reviewer_email="rae@example.edu")

    card = _next_action_body(client.get(f"/operator/sessions/{session.public_id}").text)

    # The premise: this is State 2 — Prepare is offered, and it has not
    # run, so no invitations exist yet.
    assert "next-action-prepare-form" in card
    assert not inv_service.has_invitations(db, session.id)

    for claim in ("assignment pairs", "invitation", "validate"):
        assert claim in card, f"State 2 copy does not name {claim!r}: {card}"

    # And the claim the copy gained is true from exactly this state.
    response = client.post(
        f"/operator/sessions/{session.public_id}/workflow/prepare",
        follow_redirects=False,
    )
    assert response.status_code == 303, response.text
    assert "super_status=failed" not in response.headers["location"]
    assert inv_service.has_invitations(db, session.id)


def test_state_6_copy_says_sent_and_where_delivery_shows(client: TestClient, db: Session) -> None:
    """State 6 — invitations sent. It used to say no mail leaves the app
    (19O Item 7), true while no transport was wired. Since 14F a per-row
    Send delivers from the operator's mailbox, and with bulk off
    (`RRW_BULK_SEND`, the shipped default) that is how a session reaches
    State 6 (findings D2, 2026-11-06)."""
    session = _validated_session(client, db, "state6-copy")
    invitation = (
        db.execute(select(Invitation).where(Invitation.session_id == session.id)).scalars().first()
    )
    assert invitation is not None
    response = client.post(
        f"/operator/sessions/{session.public_id}/invitations/{invitation.id}/send",
        follow_redirects=False,
    )
    assert response.headers["location"].endswith("/invitations?email=sent")
    card = _next_action_body(client.get(f"/operator/sessions/{session.public_id}").text)
    assert "Invitations are sent; check each one&rsquo;s delivery on Invitations." in card
    assert "no mail leaves the app" not in card


def test_an_archived_session_answers_404_on_the_surface(
    client: TestClient,
    db: Session,
    make_client,
) -> None:
    """Findings A25 (2026-10-03) gave an archived session a "closed"
    page through an old link; since the author's ruling of 2026-10-16
    an archived session is off limits, so the surface answers the bare
    404 a stranger gets and names nothing."""
    session = _validated_session(client, db, "arch-preopen")
    session.status = "archived"
    db.commit()
    rae = AuthenticatedUser(
        principal_id="rae-oid",
        email="rae@example.edu",
        name="Rae",
        provider="aad",
    )
    resp = make_client(rae).get(f"/me/sessions/{session.public_id}/1")
    assert resp.status_code == 404
    assert session.name not in resp.text


def test_an_archived_sessions_invitation_link_answers_404(
    db: Session,
    alice: AuthenticatedUser,
    make_client: Callable[[AuthenticatedUser], TestClient],
) -> None:
    """The token is looked up only for a session that isn't archived,
    so the landing gives its usual 404 and never stamps an open."""
    operator = make_client(alice)
    session = _ready_session(operator, db, code="arch-invite")
    invitation = db.execute(
        select(Invitation).where(Invitation.session_id == session.id)
    ).scalar_one()
    operator.post(f"/operator/sessions/{session.public_id}/invitations/{invitation.id}/send")
    outbox = db.execute(
        select(EmailOutbox).where(EmailOutbox.invitation_id == invitation.id)
    ).scalar_one()
    raw_token = _extract_invite_token(outbox.body)
    session.status = "archived"
    db.commit()

    rae = AuthenticatedUser(
        principal_id="rae-oid", email="rae@example.edu", name="Rae", provider="aad"
    )
    response = make_client(rae).get(f"/me/invite/{raw_token}", follow_redirects=False)
    assert response.status_code == 404
    db.refresh(invitation)
    assert invitation.opened_at is None


def test_regenerate_all_resets_the_table_and_the_sent_counter(
    client: TestClient, db: Session
) -> None:
    """After **Regenerate all** every row is back at ``pending``, and
    the table and the info card say so: the old token's outbox row
    still reads ``sent``, but neither the Email Status pill, the Sent
    date nor the *Invitations sent* counter reports it (findings O2)."""
    session = _ready_session(client, db, code="regen-all-table")
    invitation = db.execute(
        select(Invitation).where(Invitation.session_id == session.id)
    ).scalar_one()
    client.post(f"/operator/sessions/{session.public_id}/invitations/{invitation.id}/send")
    sent = client.get(f"/operator/sessions/{session.public_id}/invitations").text
    assert '<span class="pill pill-count">sent</span>' in sent, (
        "premise: the send shows in the table"
    )

    response = client.post(
        f"/operator/sessions/{session.public_id}/invitations/regenerate-all",
        follow_redirects=False,
    )
    assert response.status_code == 303
    db.refresh(invitation)
    assert invitation.status == "pending", "premise: the token was rotated"

    body = client.get(f"/operator/sessions/{session.public_id}/invitations").text
    assert '<span class="pill pill-count">sent</span>' not in body
    assert _DELIVERY("not sent") in body
    assert re.search(r"Invitations sent\s*<span class=\"pill pill-count\">0</span>", body), (
        "the sent counter must not count a rotated token"
    )
    [row] = views.build_invitations_rows(db, session)
    assert row.email_status == "not sent"
    assert row.email_sent_at is None


def test_regenerate_all_clears_the_last_reminder(client: TestClient, db: Session) -> None:
    """A reminder sent on the old token reminded no one of the new one, so
    Regenerate all clears ``last_reminder_at`` with the other stamps
    (author, 2026-09-18). The per-row path is pinned by
    ``test_detail_page_after_regenerate_reports_the_current_token``."""
    session = _ready_session(client, db, code="regen-all-reminder")
    invitation = db.execute(
        select(Invitation).where(Invitation.session_id == session.id)
    ).scalar_one()
    base = f"/operator/sessions/{session.public_id}/invitations"
    client.post(f"{base}/{invitation.id}/send")
    client.post(f"{base}/{invitation.id}/remind")
    db.refresh(invitation)
    assert invitation.last_reminder_at is not None, "premise: the reminder was stamped"

    client.post(f"{base}/regenerate-all")
    db.refresh(invitation)
    assert invitation.last_reminder_at is None
    assert invitation.status == "pending"
