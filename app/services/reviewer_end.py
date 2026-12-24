"""A reviewer's own End (segment 20S, `guide/segment_20S_reviewer_end.md`).

Once a session has closed (``expired``: its End passed, or the operator
pressed Close session) and before responses release, an operator sets one
reviewer's End. Until it that reviewer alone saves and submits; the
session stays closed for everyone else (the write gate's branch lands at
rung 5). A session closed by hand with no End gains none: the reviewer's
End is then compared with now, so an extension reopens the session for
that reviewer, with a deadline (author, 2026-12-05).

Set and removal are audited (``reviewer.end_extended``,
``reviewer.end_cleared``). Revert to draft and archive keep the column:
it applies again after the next close (author, 2026-12-05).
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.db.models import Reviewer, ReviewSession, User
from app.services import audit
from app.services import session_lifecycle as lifecycle
from app.services.session_guard import lock_session

#: A refusal's machine code, carried back to the card in the query string
#: and turned into its sentence by :data:`MESSAGES`.
NOT_CLOSED = "not_closed"
ARCHIVED = "archived"
RELEASED = "released"
NOT_LATER = "not_later"
NOT_BEFORE_RELEASE = "not_before_release"
INVALID = "invalid"
NOT_SET = "not_set"
#: Segment 20U: *Close now* / *Open now* refusals.
NOT_OPEN = "not_open"
ALREADY_CLOSED = "already_closed"
NOT_CLOSED_EARLY = "not_closed_early"
#: Segment 20T: a bulk action with no group ticked.
NO_SELECTION = "no_selection"

#: Why *Close now* / *Open now* are unavailable: only while the session is
#: Activated and before its end (author, 2026-12-05).
CLOSE_OPEN_NOT_OPEN = "Available while the session is Activated, before its End"

MESSAGES: dict[str, str] = {
    NOT_CLOSED: lifecycle.REVIEWER_END_NOT_CLOSED,
    ARCHIVED: lifecycle.REVIEWER_END_ARCHIVED,
    RELEASED: lifecycle.REVIEWER_END_RELEASED,
    NOT_LATER: "The reviewer's End must be later than now, and than the session's End.",
    NOT_BEFORE_RELEASE: "The reviewer's End must be before responses are released.",
    INVALID: "Enter a date and a 24-hour time, for example 2026-12-08 17:00.",
    NOT_SET: "This reviewer has no End of their own to remove.",
    NOT_OPEN: CLOSE_OPEN_NOT_OPEN + ".",
    ALREADY_CLOSED: "This reviewer is already closed.",
    NOT_CLOSED_EARLY: "This reviewer is not closed.",
    NO_SELECTION: "Tick at least one group.",
}


class ReviewerEndRefused(Exception):
    """A set or removal the rules refuse; ``code`` keys :data:`MESSAGES`."""

    def __init__(self, code: str) -> None:
        super().__init__(MESSAGES[code])
        self.code = code


def as_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


def iso(value: datetime | None) -> str | None:
    utc = as_utc(value)
    return utc.isoformat() if utc is not None else None


def end_phase_refusal(review_session: ReviewSession, *, now: datetime | None = None) -> str | None:
    """The refusal code when a reviewer's own End cannot be set or
    removed in the session's phase, or ``None``. Every refusal the
    lifecycle names maps to a code; one it adds later refuses as not
    closed rather than slipping through (Codex on #4382)."""
    refusal = lifecycle.reviewer_end_refusal(review_session, now=now)
    if refusal is None:
        return None
    return {
        lifecycle.REVIEWER_END_RELEASED: RELEASED,
        lifecycle.REVIEWER_END_ARCHIVED: ARCHIVED,
    }.get(refusal, NOT_CLOSED)


def check_end(
    review_session: ReviewSession, end_at: datetime, *, now: datetime | None = None
) -> str | None:
    """The refusal code for setting ``end_at`` now, or ``None``.

    The session must be closed and not releasing
    (:func:`session_lifecycle.reviewer_end_refusal`); the new End must be
    later than now and than the session's End, if it has one, and, when
    *Release responses from* is set, before it."""
    current = now or datetime.now(UTC)
    code = end_phase_refusal(review_session, now=current)
    if code is not None:
        return code
    end = end_at if end_at.tzinfo is not None else end_at.replace(tzinfo=UTC)
    session_end = as_utc(review_session.deadline)
    # Later than now as well as the session's End: an End already past
    # would be stored, reported as an extension, and reopen nothing
    # (findings L4, 2026-12-23).
    if end <= current or (session_end is not None and end <= session_end):
        return NOT_LATER
    release = as_utc(review_session.responses_release_at)
    if release is not None and end >= release:
        return NOT_BEFORE_RELEASE
    return None


def set_end(
    db: Session,
    *,
    review_session: ReviewSession,
    reviewer: Reviewer,
    end_at: datetime,
    user: User,
    now: datetime | None = None,
    correlation_id: str | None = None,
) -> None:
    """Set ``reviewer``'s own End, under the session lock; commits.

    Raises :class:`ReviewerEndRefused` when :func:`check_end` refuses."""
    lock_session(db, review_session)
    # Re-read under the lock: a concurrent save may have changed it since
    # this request loaded the reviewer (Codex on #4380).
    db.refresh(reviewer)
    code = check_end(review_session, end_at, now=now)
    if code is not None:
        db.rollback()
        raise ReviewerEndRefused(code)
    extend_locked(
        db,
        review_session=review_session,
        reviewer=reviewer,
        end_at=end_at,
        user=user,
        correlation_id=correlation_id,
    )
    db.commit()


def extend_locked(
    db: Session,
    *,
    review_session: ReviewSession,
    reviewer: Reviewer,
    end_at: datetime,
    user: User,
    correlation_id: str | None = None,
) -> None:
    """Set the End and write ``reviewer.end_extended``; the caller holds
    the lock, has checked the rule and commits. Shared by the card and
    the bulk action (segment 20T), so the history reads the same."""
    before = iso(reviewer.end_at)
    reviewer.end_at = as_utc(end_at)
    if reviewer.closed_early_at is not None:
        # Moving their End forward reopens a reviewer closed early
        # (segment 20U, author 2026-12-05).
        reopen(
            db,
            review_session=review_session,
            reviewer=reviewer,
            user=user,
            reason="extended",
            correlation_id=correlation_id,
        )
    audit.write_event(
        db,
        event_type="reviewer.end_extended",
        summary=f"Reviewer {reviewer.email}'s End set to {iso(end_at)}",
        actor_user_id=user.id,
        session=review_session,
        payload=audit.changes({"end_at": [before, iso(end_at)]}),
        refs={"reviewer_id": reviewer.id},
        correlation_id=correlation_id,
    )


def clear_end(
    db: Session,
    *,
    review_session: ReviewSession,
    reviewer: Reviewer,
    user: User,
    correlation_id: str | None = None,
) -> None:
    """Remove ``reviewer``'s own End, under the session lock; commits.

    Allowed whenever one is set: removing never reopens anything."""
    lock_session(db, review_session)
    db.refresh(reviewer)
    if reviewer.end_at is None:
        db.rollback()
        raise ReviewerEndRefused(NOT_SET)
    clear_locked(
        db,
        review_session=review_session,
        reviewer=reviewer,
        user=user,
        correlation_id=correlation_id,
    )
    db.commit()


def clear_locked(
    db: Session,
    *,
    review_session: ReviewSession,
    reviewer: Reviewer,
    user: User,
    correlation_id: str | None = None,
) -> None:
    """Remove the End and write ``reviewer.end_cleared``; the caller
    holds the lock and commits."""
    removed = iso(reviewer.end_at)
    reviewer.end_at = None
    audit.write_event(
        db,
        event_type="reviewer.end_cleared",
        summary=f"Reviewer {reviewer.email}'s own End removed",
        actor_user_id=user.id,
        session=review_session,
        payload=audit.snapshot({"end_at": removed}),
        refs={"reviewer_id": reviewer.id},
        correlation_id=correlation_id,
    )


# --- Segment 20U: Close now / Open now -------------------------------------


def close_open_refusal(review_session: ReviewSession, *, now: datetime | None = None) -> str | None:
    """Why *Close now* and *Open now* are unavailable, or ``None``: they
    are offered only while the session is Activated (``ready``) and its
    review's end has not passed (author, 2026-12-05)."""
    if not lifecycle.is_ready(review_session) or lifecycle.deadline_has_passed(
        review_session, now=now
    ):
        return CLOSE_OPEN_NOT_OPEN
    return None


def close_now(
    db: Session,
    *,
    review_session: ReviewSession,
    reviewer: Reviewer,
    user: User,
    correlation_id: str | None = None,
) -> None:
    """Close the session for ``reviewer`` alone, now; commits."""
    lock_session(db, review_session)
    db.refresh(reviewer)
    if close_open_refusal(review_session) is not None:
        db.rollback()
        raise ReviewerEndRefused(NOT_OPEN)
    if reviewer.closed_early_at is not None:
        db.rollback()
        raise ReviewerEndRefused(ALREADY_CLOSED)
    close_locked(
        db,
        review_session=review_session,
        reviewer=reviewer,
        user=user,
        correlation_id=correlation_id,
    )
    db.commit()


def close_locked(
    db: Session,
    *,
    review_session: ReviewSession,
    reviewer: Reviewer,
    user: User,
    now: datetime | None = None,
    correlation_id: str | None = None,
) -> None:
    """Stamp ``closed_early_at`` and write ``reviewer.closed_early``; the
    caller holds the lock and commits."""
    reviewer.closed_early_at = now or datetime.now(UTC)
    audit.write_event(
        db,
        event_type="reviewer.closed_early",
        summary=f"Reviewer {reviewer.email} closed early",
        actor_user_id=user.id,
        session=review_session,
        payload=audit.snapshot({"closed_early_at": iso(reviewer.closed_early_at)}),
        refs={"reviewer_id": reviewer.id},
        correlation_id=correlation_id,
    )


def open_now(
    db: Session,
    *,
    review_session: ReviewSession,
    reviewer: Reviewer,
    user: User,
    correlation_id: str | None = None,
) -> None:
    """Reopen a reviewer closed with *Close now*; commits."""
    lock_session(db, review_session)
    db.refresh(reviewer)
    if close_open_refusal(review_session) is not None:
        db.rollback()
        raise ReviewerEndRefused(NOT_OPEN)
    if reviewer.closed_early_at is None:
        db.rollback()
        raise ReviewerEndRefused(NOT_CLOSED_EARLY)
    reopen(
        db,
        review_session=review_session,
        reviewer=reviewer,
        user=user,
        reason="open_now",
        correlation_id=correlation_id,
    )
    db.commit()


def reopen(
    db: Session,
    *,
    review_session: ReviewSession,
    reviewer: Reviewer,
    user: User,
    reason: str,
    correlation_id: str | None = None,
) -> None:
    """Clear ``closed_early_at`` and write ``reviewer.reopened``; the
    caller holds the lock and commits. ``reason`` is ``open_now``,
    ``extended`` or ``revert``."""
    removed = iso(reviewer.closed_early_at)
    reviewer.closed_early_at = None
    audit.write_event(
        db,
        event_type="reviewer.reopened",
        summary=f"Reviewer {reviewer.email} reopened",
        actor_user_id=user.id,
        session=review_session,
        payload=audit.snapshot({"closed_early_at": removed}),
        reason=reason,
        refs={"reviewer_id": reviewer.id},
        correlation_id=correlation_id,
    )
