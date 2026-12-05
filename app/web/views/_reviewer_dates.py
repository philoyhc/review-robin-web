"""The Invitation card's dates on the per-reviewer drill-in (segment 20S).

The card shows the session's four dates, read-only, with an *Edit* on End
and *Resend invitation* after it (`guide/segment_20S_reviewer_end.md`).
This adapter gathers what the template needs: the dates, when a session
with no End was closed by hand (only the audit log keeps that), and why
each button is unavailable, if it is. The scaffold rung renders the
buttons inert; later rungs wire them.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import AuditEvent, Invitation, ReviewSession
from app.services import session_lifecycle as lifecycle

#: Why *Resend invitation* is unavailable, as its disabled tooltip.
RESEND_NO_INVITATION = "No invitation has been created for this reviewer"
RESEND_NOT_SENT = "The invitation has not been sent yet"
RESEND_NOT_OPEN = "Available while the session is Activated or Closed"


@dataclass(frozen=True)
class ReviewerDates:
    start: datetime | None
    end: datetime | None
    release_from: datetime | None
    release_until: datetime | None
    #: The session is closed (``expired``), so End reads as ended.
    closed: bool
    #: When the operator's Close session closed it, or ``None`` when End
    #: (or the release) closed it, or it is not closed.
    closed_by_hand_at: datetime | None
    #: ``None`` when End may be edited; otherwise the reason.
    end_edit_refusal: str | None
    #: ``None`` when the invitation may be resent; otherwise the reason.
    resend_refusal: str | None


def _closed_by_hand_at(db: Session, review_session: ReviewSession) -> datetime | None:
    """The time of the latest close, when it was the operator's: the
    ``session.expired`` event carries a ``reason`` only when End or the
    release closed the session (``spec/lifecycle.md`` §2.7). Close session
    stores no date on the session, so this event is the only record."""
    event = db.execute(
        select(AuditEvent)
        .where(
            AuditEvent.session_id == review_session.id,
            AuditEvent.event_type == "session.expired",
        )
        .order_by(AuditEvent.id.desc())
        .limit(1)
    ).scalar_one_or_none()
    if event is None or (event.detail or {}).get("reason"):
        return None
    return event.created_at


def _resend_refusal(review_session: ReviewSession, invitation: Invitation | None) -> str | None:
    if invitation is None:
        return RESEND_NO_INVITATION
    if invitation.sent_at is None:
        return RESEND_NOT_SENT
    if not (lifecycle.is_ready(review_session) or lifecycle.is_expired(review_session)):
        return RESEND_NOT_OPEN
    return None


def reviewer_dates(
    db: Session,
    review_session: ReviewSession,
    invitation: Invitation | None,
    *,
    now: datetime | None = None,
) -> ReviewerDates:
    """The Invitation card's dates block for one reviewer."""
    closed = lifecycle.is_expired(review_session)
    return ReviewerDates(
        start=review_session.scheduled_activate_at,
        end=review_session.deadline,
        release_from=review_session.responses_release_at,
        release_until=review_session.responses_release_until,
        closed=closed,
        closed_by_hand_at=_closed_by_hand_at(db, review_session) if closed else None,
        end_edit_refusal=lifecycle.reviewer_end_refusal(review_session, now=now),
        resend_refusal=_resend_refusal(review_session, invitation),
    )
