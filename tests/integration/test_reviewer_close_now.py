"""*Close now* and *Open now* on a reviewer's Invitation card (segment 20U
rung 2, `guide/segment_20U_reviewer_early_end.md`).

Before the session's end, the card offers one of the two, never both;
*Close now* stamps ``reviewers.closed_early_at`` and *Open now* clears
it. After the close, a later End of the reviewer's own (20S) reopens
them. The write gate's refusal lands at rung 3."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.identity import AuthenticatedUser
from app.db.models import AuditEvent, Invitation, Reviewer, ReviewSession
from app.services import due_actions, invitations

from ._answer_form import answer_form
from .test_reviewer_own_end import SAM, _save, _saved, _submit_rae
from .test_reviewer_refused_writes import RAE, _ready_session


def _rae(db: Session, review_session: ReviewSession) -> Reviewer:
    return db.execute(
        select(Reviewer).where(
            Reviewer.session_id == review_session.id, Reviewer.email == "rae@example.edu"
        )
    ).scalar_one()


def _card(client: TestClient, review_session: ReviewSession, rae: Reviewer) -> str:
    return client.get(
        f"/operator/sessions/{review_session.public_id}/invitations/reviewers/{rae.id}"
    ).text


def _post(client: TestClient, review_session: ReviewSession, rae: Reviewer, tail: str):  # noqa: ANN202
    return client.post(
        f"/operator/sessions/{review_session.public_id}/invitations/reviewers/{rae.id}/{tail}",
        follow_redirects=False,
    )


def _events(db: Session, review_session: ReviewSession, event_type: str) -> list[AuditEvent]:
    return list(
        db.execute(
            select(AuditEvent).where(
                AuditEvent.session_id == review_session.id,
                AuditEvent.event_type == event_type,
            )
        ).scalars()
    )


def test_an_open_reviewer_is_offered_close_now_with_a_confirm(
    client: TestClient, db: Session
) -> None:
    review_session = _ready_session(client, db, code="close-now-offer")
    page = _card(client, review_session, _rae(db, review_session))
    assert "data-close-now" in page and "data-close-now-confirm" in page
    assert "data-open-now" not in page


def test_close_now_then_open_now(client: TestClient, db: Session) -> None:
    review_session = _ready_session(client, db, code="close-now-cycle")
    rae = _rae(db, review_session)
    assert _post(client, review_session, rae, "close-now").status_code == 303
    db.refresh(rae)
    assert rae.closed_early_at is not None
    page = _card(client, review_session, rae)
    assert "data-open-now" in page and "data-closed-early" in page
    assert "data-close-now" not in page
    assert len(_events(db, review_session, "reviewer.closed_early")) == 1

    assert _post(client, review_session, rae, "open-now").status_code == 303
    db.refresh(rae)
    assert rae.closed_early_at is None
    (event,) = _events(db, review_session, "reviewer.reopened")
    assert (event.detail or {}).get("reason") == "open_now"
    assert "data-close-now" in _card(client, review_session, rae)


def test_neither_is_offered_once_the_end_has_passed(client: TestClient, db: Session) -> None:
    review_session = _ready_session(client, db, code="close-now-ended")
    review_session.deadline = datetime.now(UTC) - timedelta(minutes=1)
    db.commit()
    rae = _rae(db, review_session)
    page = _card(client, review_session, rae)
    assert "data-close-now" not in page and "data-open-now" not in page
    refused = _post(client, review_session, rae, "close-now")
    assert "end_error=not_open" in refused.headers["location"]
    db.refresh(rae)
    assert rae.closed_early_at is None


def test_a_later_end_reopens_a_reviewer_closed_early(client: TestClient, db: Session) -> None:
    """Author, 2026-12-05: moving the reviewer's End forward reopens them,
    whether or not they were closed by hand."""
    review_session = _ready_session(client, db, code="close-now-extend")
    rae = _rae(db, review_session)
    _post(client, review_session, rae, "close-now")
    client.post(f"/operator/sessions/{review_session.public_id}/workflow/close")
    later = (datetime.now(UTC) + timedelta(days=2)).strftime("%Y-%m-%d %H:%M")
    client.post(
        f"/operator/sessions/{review_session.public_id}/invitations/reviewers/{rae.id}/end",
        data={"end_at": later},
        follow_redirects=False,
    )
    db.refresh(rae)
    assert rae.end_at is not None and rae.closed_early_at is None
    (event,) = _events(db, review_session, "reviewer.reopened")
    assert (event.detail or {}).get("reason") == "extended"


def test_another_sessions_operator_cannot_reach_close_or_open(
    client: TestClient, db: Session
) -> None:
    mine = _ready_session(client, db, code="close-now-scope-a")
    theirs = _ready_session(client, db, code="close-now-scope-b")
    other = _rae(db, theirs)
    base = f"/operator/sessions/{mine.public_id}/invitations/reviewers/{other.id}"
    for tail in ("/close-now", "/open-now"):
        assert client.post(base + tail).status_code == 404


# --- rung 3: the reviewer side ------------------------------------------------


def _closed_rae(client: TestClient, db: Session, code: str) -> ReviewSession:
    review_session = _ready_session(client, db, code=code)
    _post(client, review_session, _rae(db, review_session), "close-now")
    return review_session


def test_a_reviewer_closed_early_cannot_save_and_others_can(
    client: TestClient, db: Session, make_client, alice: AuthenticatedUser
) -> None:
    review_session = _closed_rae(client, db, "close-now-gate")
    refused = _save(make_client, RAE, db, review_session)
    assert refused.status_code == 403
    assert "Your review was closed on" in refused.text
    assert not _saved(db, review_session, "rae@example.edu")
    assert _save(make_client, SAM, db, review_session).status_code != 403
    assert _saved(db, review_session, "sam@example.edu")

    make_client(alice)
    _post(client, review_session, _rae(db, review_session), "open-now")
    assert _save(make_client, RAE, db, review_session).status_code != 403
    assert _saved(db, review_session, "rae@example.edu")


def test_the_surface_and_me_say_closed(client: TestClient, db: Session, make_client) -> None:
    review_session = _closed_rae(client, db, "close-now-surface")
    rae = make_client(RAE)
    page = rae.get(f"/me/sessions/{review_session.public_id}/1").text
    assert "data-rs-closed-early" in page and "Your review was closed on" in page
    assert '<span class="pill pill-success">Open</span>' not in rae.get("/me").text
    assert '<span class="pill pill-success">Open</span>' in make_client(SAM).get("/me").text


def test_reminders_skip_a_reviewer_closed_early(client: TestClient, db: Session) -> None:
    review_session = _ready_session(client, db, code="close-now-remind")
    before = due_actions._left_to_act_on(db, review_session, "remind")  # pyright: ignore[reportPrivateUsage]  -- the count the bulk send uses
    _post(client, review_session, _rae(db, review_session), "close-now")
    db.refresh(review_session)
    after = due_actions._left_to_act_on(db, review_session, "remind")  # pyright: ignore[reportPrivateUsage]  -- as above
    assert after == before - 1


def test_the_invitations_table_notes_a_close(client: TestClient, db: Session) -> None:
    review_session = _closed_rae(client, db, "close-now-table")
    page = client.get(f"/operator/sessions/{review_session.public_id}/invitations").text
    row = page[page.index("<strong>Rae</strong>") :]
    row = row[: row.index("</tr>")]
    assert "data-closed-early" in row


# --- rung 4: revert's reopen checkbox -----------------------------------------


def _revert(client: TestClient, review_session: ReviewSession, *, reopen: bool):  # noqa: ANN202
    data = {"confirm": "true"}
    if reopen:
        data["reopen_closed_early"] = "true"
    return client.post(
        f"/operator/sessions/{review_session.public_id}/revert",
        data=data,
        follow_redirects=False,
    )


def test_revert_keeps_a_close(client: TestClient, db: Session) -> None:
    """Author, 2026-12-05: a reviewer closed early stays closed."""
    review_session = _closed_rae(client, db, "close-now-revert-keep")
    _revert(client, review_session, reopen=False)
    db.refresh(review_session)
    assert review_session.status == "draft"
    assert _rae(db, review_session).closed_early_at is not None
    assert not _events(db, review_session, "reviewer.reopened")


def test_the_revert_checkbox_reopens(client: TestClient, db: Session) -> None:
    review_session = _closed_rae(client, db, "close-now-revert-reopen")
    _revert(client, review_session, reopen=True)
    db.refresh(review_session)
    assert review_session.status == "draft"
    rae = _rae(db, review_session)
    db.refresh(rae)
    assert rae.closed_early_at is None
    (event,) = _events(db, review_session, "reviewer.reopened")
    assert (event.detail or {}).get("reason") == "revert"


def test_the_checkbox_shows_only_with_a_reviewer_closed_early(
    client: TestClient, db: Session
) -> None:
    review_session = _ready_session(client, db, code="close-now-revert-shown")
    home = client.get(f"/operator/sessions/{review_session.public_id}").text
    assert "data-revert-reopen" not in home
    _post(client, review_session, _rae(db, review_session), "close-now")
    home = client.get(f"/operator/sessions/{review_session.public_id}").text
    assert "data-revert-reopen" in home and "reopen the 1 reviewer closed early" in home
    assert 'form="next-action-pause-form"' in home
    for page in ("reviewers", "instruments"):
        body = client.get(f"/operator/sessions/{review_session.public_id}/{page}").text
        assert "data-revert-reopen" in body, page


# --- cold read (20U): every write path, the extension, the sends ---------------


def test_submit_recall_and_clear_are_refused_when_closed(
    client: TestClient, db: Session, make_client, alice: AuthenticatedUser
) -> None:
    review_session = _ready_session(client, db, code="close-now-paths")
    _submit_rae(make_client, db, review_session)
    make_client(alice)
    _post(client, review_session, _rae(db, review_session), "close-now")
    rae = make_client(RAE)
    base = f"/me/sessions/{review_session.public_id}"
    assert rae.post(f"{base}/recall", follow_redirects=False).status_code in (403, 409)
    assert rae.post(f"{base}/submit", follow_redirects=False).status_code == 403
    cleared = rae.post(
        f"{base}/clear", data=answer_form(db, {"confirm": "true"}), follow_redirects=False
    )
    assert cleared.status_code == 403
    assert _saved(db, review_session, "rae@example.edu")


def test_a_closed_reviewer_in_a_closed_session_is_told_their_close(
    client: TestClient, db: Session, make_client, alice: AuthenticatedUser
) -> None:
    review_session = _closed_rae(client, db, "close-now-expired")
    make_client(alice)
    client.post(f"/operator/sessions/{review_session.public_id}/workflow/close")
    refused = _save(make_client, RAE, db, review_session)
    assert refused.status_code == 403 and "Your review was closed on" in refused.text


def test_a_leftover_extension_does_not_reopen_a_closed_reviewer(
    client: TestClient, db: Session, make_client
) -> None:
    """Cold read (20U): an End left from an earlier run must not show
    Open on /me for a reviewer closed early."""
    review_session = _closed_rae(client, db, "close-now-leftover")
    rae = _rae(db, review_session)
    rae.end_at = datetime.now(UTC) + timedelta(days=3)
    db.commit()
    client.post(f"/operator/sessions/{review_session.public_id}/workflow/close")
    assert '<span class="pill pill-success">Open</span>' not in make_client(RAE).get("/me").text


def test_no_reminder_or_invitation_goes_to_a_closed_reviewer(
    client: TestClient, db: Session
) -> None:
    review_session = _closed_rae(client, db, "close-now-sends")
    rae = _rae(db, review_session)
    invitation = db.execute(select(Invitation).where(Invitation.reviewer_id == rae.id)).scalar_one()
    reminded = client.post(
        f"/operator/sessions/{review_session.public_id}/invitations/{invitation.id}/remind"
    )
    assert reminded.status_code == 409
    sendable = invitations.list_sendable_invitations(db, review_session.id)
    assert rae.id not in {row.reviewer.id for row in sendable}


def test_per_row_send_refuses_a_closed_reviewer(client: TestClient, db: Session) -> None:
    """Codex on #4394: the per-row Send must not bypass the close."""
    review_session = _closed_rae(client, db, "close-now-row-send")
    rae = _rae(db, review_session)
    invitation = db.execute(select(Invitation).where(Invitation.reviewer_id == rae.id)).scalar_one()
    invitation.status = "pending"
    db.commit()
    sent = client.post(
        f"/operator/sessions/{review_session.public_id}/invitations/{invitation.id}/send"
    )
    assert sent.status_code == 409 and "closed" in sent.text


# --- findings L3 (2026-12-23) ---------------------------------------------------------


def test_replacing_the_roster_says_it_reopens_and_merging_keeps_the_close(
    client: TestClient, db: Session
) -> None:
    """A replace deletes and re-adds every reviewer, so the close and a
    reviewer's own End go with the old rows; the confirmation says so. A
    merge keeps the row, and both."""
    review_session = _ready_session(client, db, code="close-now-replace")
    base = f"/operator/sessions/{review_session.public_id}"
    client.post(f"{base}/revert", data={"confirm": "true"}, follow_redirects=False)
    closes = "Replacing the reviewers also reopens the 1 reviewer closed early."
    ends = "Replacing the reviewers also removes the End of their own that 1 reviewer has."
    plain = " ".join(client.get(f"{base}/reviewers").text.split())
    assert "Yes, replace the existing" in plain and "Replacing the reviewers also" not in plain

    rae = _rae(db, review_session)
    rae.closed_early_at = datetime.now(UTC)
    rae.end_at = datetime.now(UTC) + timedelta(days=3)
    db.commit()
    for page in (f"{base}/reviewers", base):
        text = " ".join(client.get(page).text.split())
        assert closes in text and ends in text, page

    roster = b"ReviewerName,ReviewerEmail\nRae Again,rae@example.edu\n"

    def upload(**ticks: str) -> None:
        reply = client.post(
            f"{base}/reviewers/import",
            files={"file": ("r.csv", roster, "text/csv")},
            data=ticks,
            follow_redirects=False,
        )
        assert reply.status_code == 303, reply.text
        db.expire_all()

    upload(merge="true")
    rae = _rae(db, review_session)
    assert rae.name == "Rae Again"
    assert rae.closed_early_at is not None and rae.end_at is not None
    upload(confirm_replace="true", acknowledge_response_loss="true")
    rae = _rae(db, review_session)
    assert rae.closed_early_at is None and rae.end_at is None
