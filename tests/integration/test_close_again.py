"""*Close again* (segment 20V): a Draft session that has run returns to
Closed without Prepare, keeping its responses
(`guide/segment_20V_close_from_draft.md`)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.identity import AuthenticatedUser
from app.db.models import AuditEvent, Response, Reviewer, ReviewSession
from app.services import close_again, validation

from .test_reviewer_own_end import _submit_rae
from .test_reviewer_refused_writes import _ready_session


def _reverted_after_close(
    client: TestClient,
    db: Session,
    make_client,  # noqa: ANN001
    alice: AuthenticatedUser,
    code: str,
) -> ReviewSession:
    """Activated, answered by Rae, closed, reverted to Draft, and its End
    moved into the past: the author's stuck session (2026-12-05)."""
    review_session = _ready_session(client, db, code=code)
    _submit_rae(make_client, db, review_session)
    # `make_client` swaps the app's signed-in user; sign Alice back in.
    make_client(alice)
    client.post(f"/operator/sessions/{review_session.public_id}/workflow/close")
    client.post(
        f"/operator/sessions/{review_session.public_id}/revert",
        data={"confirm": "true"},
        follow_redirects=False,
    )
    db.refresh(review_session)
    assert review_session.status == "draft"
    review_session.deadline = datetime.now(UTC) - timedelta(days=1)
    db.commit()
    return review_session


def _close_again(client: TestClient, review_session: ReviewSession):  # noqa: ANN202
    return client.post(
        f"/operator/sessions/{review_session.public_id}/workflow/close-again",
        follow_redirects=False,
    )


def _responses(db: Session, review_session: ReviewSession) -> int:
    rows = db.execute(select(Response)).scalars().all()
    return sum(1 for r in rows if r.assignment.session_id == review_session.id)


def test_a_reverted_session_closes_again_with_its_responses(
    client: TestClient, db: Session, make_client, alice: AuthenticatedUser
) -> None:
    review_session = _reverted_after_close(client, db, make_client, alice, "close-again-ok")
    before = _responses(db, review_session)
    assert before > 0
    home = client.get(f"/operator/sessions/{review_session.public_id}").text
    assert "next-action-close-again-form" in home and "Close<br>again" in home
    assert _close_again(client, review_session).status_code == 303
    db.refresh(review_session)
    assert review_session.status == "expired"
    assert _responses(db, review_session) == before
    event = db.execute(
        select(AuditEvent)
        .where(
            AuditEvent.session_id == review_session.id,
            AuditEvent.event_type == "session.expired",
        )
        .order_by(AuditEvent.id.desc())
        .limit(1)
    ).scalar_one()
    assert (event.detail or {}).get("context", {}).get("from") == "draft"
    assert not (event.detail or {}).get("reason")


def test_prepare_still_refuses_the_past_end(
    client: TestClient, db: Session, make_client, alice: AuthenticatedUser
) -> None:
    """The contrast that makes *Close again* necessary."""
    review_session = _reverted_after_close(client, db, make_client, alice, "close-again-prep")
    body = client.post(f"/operator/sessions/{review_session.public_id}/workflow/prepare").text
    assert "End has passed" in body
    db.refresh(review_session)
    assert review_session.status == "draft"


def test_stale_assignments_refuse_and_say_so(
    client: TestClient, db: Session, make_client, alice: AuthenticatedUser
) -> None:
    review_session = _reverted_after_close(client, db, make_client, alice, "close-again-stale")
    db.add(
        Reviewer(
            session_id=review_session.id,
            email="tom@example.edu",
            name="Tom",
            status="active",
        )
    )
    db.commit()
    refused = _close_again(client, review_session)
    assert "super_error=close_again_blocked" in refused.headers["location"]
    db.refresh(review_session)
    assert review_session.status == "draft"
    # The stale rule is what blocks: its own message leads the list.
    stale = [
        issue.message
        for issue in validation.validate_session_setup(db, review_session)
        if issue.rule_key == close_again.BLOCKING_WARNING
    ]
    assert stale and stale[0] in close_again.blocking_errors(db, review_session)
    page = client.get(refused.headers["location"]).text
    assert "Close again failed" in page
    assert "data-super-failure-first-error" in page


def test_not_offered_on_a_session_that_never_ran(client: TestClient, db: Session) -> None:
    client.post(
        "/operator/sessions",
        data={"name": "Never Ran", "code": "close-again-never"},
        follow_redirects=False,
    )
    review_session = db.execute(
        select(ReviewSession).where(ReviewSession.code == "close-again-never")
    ).scalar_one()
    home = client.get(f"/operator/sessions/{review_session.public_id}").text
    assert "next-action-close-again-form" not in home
    response = _close_again(client, review_session)
    assert response.status_code == 303
    assert "super_error=never_ran" in response.headers["location"]
    db.refresh(review_session)
    assert review_session.status == "draft"


def test_not_offered_once_closed(
    client: TestClient, db: Session, make_client, alice: AuthenticatedUser
) -> None:
    review_session = _reverted_after_close(client, db, make_client, alice, "close-again-twice")
    _close_again(client, review_session)
    response = _close_again(client, review_session)
    assert "super_error=not_draft" in response.headers["location"]
    home = client.get(f"/operator/sessions/{review_session.public_id}").text
    assert "next-action-close-again-form" not in home


def test_warns_first_when_closing_starts_a_release(
    client: TestClient,
    db: Session,
    make_client,  # noqa: ANN001
    alice: AuthenticatedUser,
) -> None:
    """Author, 2026-12-05: a past *Release responses from* means closing
    releases at once, so the button asks first."""
    review_session = _reverted_after_close(client, db, make_client, alice, "close-again-warn")
    home = client.get(f"/operator/sessions/{review_session.public_id}").text
    assert "data-close-again-confirm" not in home
    review_session.responses_release_at = datetime.now(UTC) - timedelta(hours=1)
    db.commit()
    home = client.get(f"/operator/sessions/{review_session.public_id}").text
    assert "data-close-again-confirm" in home
    assert "closing starts the release at once" in home


def test_not_offered_while_the_end_is_ahead(
    client: TestClient,
    db: Session,
    make_client,  # noqa: ANN001
    alice: AuthenticatedUser,
) -> None:
    """Author, 2026-12-05: with the End ahead, Prepare and Activate run
    the session as usual; *Close again* is for a past End, or none."""
    review_session = _reverted_after_close(client, db, make_client, alice, "close-again-ahead")
    review_session.deadline = datetime.now(UTC) + timedelta(days=3)
    db.commit()
    home = client.get(f"/operator/sessions/{review_session.public_id}").text
    assert "next-action-close-again-form" not in home
    assert "super_error=end_ahead" in _close_again(client, review_session).headers["location"]
    review_session.deadline = None
    db.commit()
    home = client.get(f"/operator/sessions/{review_session.public_id}").text
    assert "next-action-close-again-form" in home
