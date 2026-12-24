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
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import InstrumentedAttribute, Session, object_session

from app.db.models import AuditEvent, Invitation, Reviewer, ReviewSession
from app.services import invitations, reviewer_end
from app.services import session_lifecycle as lifecycle

#: Why *Resend invitation* is unavailable, as its disabled tooltip.
RESEND_NO_INVITATION = "No invitation has been created for this reviewer"
RESEND_NOT_SENT = "The invitation has not been sent yet"
RESEND_NOT_OPEN = "Available while the session is Activated or Closed"
RESEND_NOT_ELIGIBLE = "This reviewer is inactive or has no included assignment"
RESEND_CLOSED_EARLY = "This reviewer is closed; open them again first"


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
    #: The reviewer's own End (segment 20S rung 3), or ``None``.
    reviewer_end: datetime | None = None
    #: Their own End has passed, or responses have started releasing,
    #: which ends every extension.
    reviewer_end_passed: bool = False
    #: Segment 20U: when *Close now* closed the session for this reviewer.
    closed_early_at: datetime | None = None
    #: ``None`` when *Close now* / *Open now* are offered; otherwise why not.
    close_open_refusal: str | None = None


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


def _resend_refusal(
    db: Session,
    review_session: ReviewSession,
    invitation: Invitation | None,
    reviewer: Reviewer | None,
) -> str | None:
    if invitation is None:
        return RESEND_NO_INVITATION
    if invitation.sent_at is None:
        return RESEND_NOT_SENT
    if not (lifecycle.is_ready(review_session) or lifecycle.is_expired(review_session)):
        return RESEND_NOT_OPEN
    if lifecycle.reviewer_closed_early(reviewer):
        return RESEND_CLOSED_EARLY  # segment 20U
    if reviewer is not None and not invitations.is_reviewer_eligible_for_invitation(
        db, session_id=review_session.id, reviewer_id=reviewer.id
    ):
        return RESEND_NOT_ELIGIBLE
    return None


def reviewer_dates(
    db: Session,
    review_session: ReviewSession,
    invitation: Invitation | None,
    reviewer: Reviewer | None = None,
    *,
    now: datetime | None = None,
) -> ReviewerDates:
    """The Invitation card's dates block for one reviewer."""
    current = now or datetime.now(UTC)
    closed = lifecycle.is_expired(review_session)
    own_end = lifecycle.reviewer_end_applies(review_session, reviewer)
    own_end_passed = own_end is not None and current >= own_end
    return ReviewerDates(
        start=review_session.scheduled_activate_at,
        end=review_session.deadline,
        release_from=review_session.responses_release_at,
        release_until=review_session.responses_release_until,
        closed=closed,
        closed_by_hand_at=_closed_by_hand_at(db, review_session) if closed else None,
        end_edit_refusal=lifecycle.reviewer_end_refusal(review_session, now=current),
        resend_refusal=_resend_refusal(db, review_session, invitation, reviewer),
        reviewer_end=own_end,
        reviewer_end_passed=own_end_passed,
        closed_early_at=getattr(reviewer, "closed_early_at", None),
        close_open_refusal=reviewer_end.close_open_refusal(review_session, now=current),
    )


def running_own_ends(
    review_session: ReviewSession, reviewers: list[Reviewer]
) -> dict[int, datetime]:
    """Reviewers whose own End is running, by id, with the End as it
    counts (segment 20S): the Invitations table's "until" note."""
    found: dict[int, datetime] = {}
    for reviewer in reviewers:
        own = lifecycle.reviewer_end_applies(review_session, reviewer)
        if own is not None and lifecycle.reviewer_end_open(review_session, reviewer):
            found[reviewer.id] = own
    return found


def closed_early_count(review_session: ReviewSession) -> int:
    """How many reviewers *Close now* has closed (segment 20U): the
    revert confirmation's *Also reopen the N reviewers closed early*."""
    return _count_with(review_session, Reviewer.closed_early_at)


def own_end_count(review_session: ReviewSession) -> int:
    """How many reviewers have an End of their own (segment 20S), which
    replacing the roster removes (findings L3, 2026-12-23)."""
    return _count_with(review_session, Reviewer.end_at)


def _count_with(
    review_session: ReviewSession, column: InstrumentedAttribute[datetime | None]
) -> int:
    db = object_session(review_session)
    if db is None:
        return 0
    return (
        db.scalar(
            select(func.count())
            .select_from(Reviewer)
            .where(
                Reviewer.session_id == review_session.id,
                column.is_not(None),
            )
        )
        or 0
    )
