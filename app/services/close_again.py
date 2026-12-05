"""*Close again*: a Draft session that has run returns to Closed
(segment 20V, `guide/segment_20V_close_from_draft.md`).

An operator who reverts a Closed session to Draft and then wants it
closed again cannot go through Prepare once the End has passed: the
``session.end_passed`` rule refuses, since activating would close the
session at once (segment 14E). *Close again* moves it ``draft →
expired`` directly. It keeps every response, invitation and reviewer's
own End, sends nothing, and does not regenerate, because Generate's
reconcile can drop responses.

It is offered only to a session that has run before: ``activated_at`` is
stamped on first activation and revert leaves it. It refuses on any
validation error but the past End, and on the stale-assignments
warning, since only Prepare regenerates.
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.db.models import ReviewSession, User
from app.services import session_lifecycle as lifecycle
from app.services import validation
from app.services.session_guard import LifecycleError, lock_session

#: The validation rule *Close again* skips: a past End is why the
#: session cannot go through Prepare, and here it is meant to close.
SKIPPED_RULE = "session.end_passed"

#: A warning on Prepare, but blocking here: only Prepare regenerates,
#: and closing on assignments the setup no longer gives would leave the
#: closed session's rows out of step with its rosters.
BLOCKING_WARNING = "instruments.stale_generated"

NOT_DRAFT = "not_draft"
NEVER_RAN = "never_ran"
END_AHEAD = "end_ahead"
#: Its own code, not Prepare's ``has_errors``: the card's fallback
#: sentence and its link must not point at the Validate page, which lists
#: the past End this action ignores (cold read, 20V rung 3).
BLOCKED = "close_again_blocked"


def offered(review_session: ReviewSession) -> bool:
    """Whether the Workflow card offers *Close again*: the session is in
    Draft, has been activated before, and its review's end is not ahead.

    An end ahead means Prepare and Activate run it until then, as any
    session; *Close again* is for the one Prepare refuses (End passed)
    or that has no end to close it (closed by hand) (author, 2026-12-05)."""
    if not lifecycle.is_draft(review_session) or review_session.activated_at is None:
        return False
    return lifecycle.review_end(review_session) is None or lifecycle.deadline_has_passed(
        review_session
    )


#: The browser confirm *Close again* asks for when closing would start a
#: release at once (author, 2026-12-05).
RELEASE_WARNING = (
    "Release responses from has already passed, so closing starts the "
    "release at once: reviewees and observers will see results now. "
    "Close again?"
)


def releases_at_once(review_session: ReviewSession) -> bool:
    """Whether closing now would open the release window straight away:
    *Release responses from* has passed and *until*, if set, has not."""
    release = review_session.responses_release_at
    if release is None:
        return False
    now = datetime.now(UTC)
    release = release if release.tzinfo else release.replace(tzinfo=UTC)
    until = review_session.responses_release_until
    if until is not None:
        until = until if until.tzinfo else until.replace(tzinfo=UTC)
        if now >= until:
            return False
    return now >= release


def blocking_errors(db: Session, review_session: ReviewSession) -> list[str]:
    """What stops *Close again*, as messages the card can quote: every
    validation error except the past End, then the stale-assignments
    warning."""
    report = lifecycle.build_readiness_report(validation.validate_session_setup(db, review_session))
    errors = [issue.message for issue in report.errors if issue.rule_key != SKIPPED_RULE]
    errors += [issue.message for issue in report.warnings if issue.rule_key == BLOCKING_WARNING]
    return errors


def close_from_draft(
    db: Session,
    *,
    review_session: ReviewSession,
    user: User,
    correlation_id: str | None = None,
) -> ReviewSession:
    """Move a Draft session that has run to Closed; commits.

    Raises :class:`LifecycleError` with code ``not_draft``,
    ``never_ran`` or ``close_again_blocked``; the checks are re-read under the
    session lock."""
    lock_session(db, review_session)
    if not lifecycle.is_draft(review_session):
        db.rollback()
        raise LifecycleError(
            f"Session is {review_session.status}; Close again needs Draft", code=NOT_DRAFT
        )
    if review_session.activated_at is None:
        db.rollback()
        raise LifecycleError("Session has never been activated", code=NEVER_RAN)
    if not offered(review_session):
        db.rollback()
        raise LifecycleError("The session's end is still ahead", code=END_AHEAD)
    errors = blocking_errors(db, review_session)
    if errors:
        db.rollback()
        raise LifecycleError(errors[0], code=BLOCKED)
    return lifecycle.close_locked(
        db,
        review_session=review_session,
        user=user,
        correlation_id=correlation_id,
        context={"from": "draft"},
    )
