"""Session lifecycle: status enum, readiness, activation, revert, instrument gates.

The operator-controlled lifecycle that gates reviewer write access. The
canonical session status values live here as a Python enum (no DB CHECK
constraint); all five are written (``spec/lifecycle.md``).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import Enum

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import (
    Assignment,
    AuditEvent,
    Instrument,
    Response,
    Reviewer,
    ReviewSession,
    User,
)
from app.json_shapes import json_object
from app.logging_config import get_logger
from app.schemas.validation import Severity, ValidationIssue
from app.services import audit, linked_apps, session_guard, unit_of_work
from app.services.session_guard import LifecycleError
from app.services.session_guard import (
    SessionStateConflict as SessionStateConflict,  # re-exported
)

log = get_logger(__name__)


class SessionStatus(str, Enum):
    """Canonical session lifecycle values.

    9.5A adds ``validated`` between ``draft`` and ``ready``. All five
    values are live: :func:`expire_session` and :func:`archive_session`
    write ``expired`` and ``archived`` respectively. The enum constrains
    the string column at the application layer.

    **Enum vs. display label.** Operators see ``ready`` rendered as
    ``"Activated"`` everywhere in the UI — the enum reads as "ready
    to be activated" but the visible label communicates "currently
    running". The mapping lives in ``app.services.lifecycle_display``
    (Jinja filter ``lifecycle_label``); other values pass through with
    their first letter capitalised. Anything machine-facing (URL
    slugs, query params, API responses, log lines, DB values, CSS
    class names like ``pill-lifecycle-ready``) continues to use the
    raw enum strings. See ``spec/session_home.md`` for the rationale.
    """

    draft = "draft"
    validated = "validated"
    # Display label is "Activated" — see class docstring and
    # ``app.services.lifecycle_display``.
    ready = "ready"
    expired = "expired"
    archived = "archived"


def is_ready(review_session: ReviewSession) -> bool:
    return review_session.status == SessionStatus.ready.value


def is_draft(review_session: ReviewSession) -> bool:
    return review_session.status == SessionStatus.draft.value


def is_validated(review_session: ReviewSession) -> bool:
    return review_session.status == SessionStatus.validated.value


def is_expired(review_session: ReviewSession) -> bool:
    return review_session.status == SessionStatus.expired.value


def is_archived(review_session: ReviewSession) -> bool:
    return review_session.status == SessionStatus.archived.value


def can_archive(review_session: ReviewSession) -> bool:
    """Archivable = any **non-activated**, non-archived session (draft /
    validated / expired). An activated (``ready``) session must be paused
    first; an already-archived one is a no-op. Shared gate for the lobby
    "Purge and archive" and the Extract data page's Archive card (18R —
    archive harmonization)."""
    return not is_ready(review_session) and not is_archived(review_session)


def _as_utc(value: datetime | None) -> datetime | None:
    """Normalise a stored datetime to UTC-aware. SQLite's
    ``DateTime(timezone=True)`` column round-trips can read
    back naive in some refresh paths; the predicates below want
    a comparable tz-aware value. Naive values are assumed UTC
    (matches the project's "store everything in UTC" convention)."""
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value


def is_ongoing(review_session: ReviewSession, *, now: datetime | None = None) -> bool:
    """The ``while_ongoing`` visibility window: the session is open and
    its end (:func:`review_end`: End, or with no End, Release from), if
    set, has not passed (author, 2026-11-04, segment 14E).

    Visibility exists only in two windows, while ongoing (Start to End)
    and the release window. End closes the session (``observe_deadline``),
    but that runs on the clock's next pass or a reviewer's request; this
    check makes the window end at End itself, on every page, and also for
    a session whose End passed before End closed sessions."""
    if not is_ready(review_session):
        return False
    current = now or datetime.now(UTC)
    end = review_end(review_session)
    return end is None or current < end


def review_end(review_session: ReviewSession) -> datetime | None:
    """When the review ends: End, or with no End set, Release responses
    from (author, 2026-11-04, segment 14E): a release that starts closes
    the review. Everything End governs follows it: the ongoing window,
    the accept gate (:func:`deadline_has_passed`) and the close
    (:func:`observe_deadline`). ``None``: no End and no release, so the
    review runs until the operator closes it."""
    deadline = _as_utc(review_session.deadline)
    if deadline is not None:
        return deadline
    return _as_utc(review_session.responses_release_at)


def is_response_release_window_open(
    review_session: ReviewSession, *, now: datetime | None = None
) -> bool:
    """Predicate for the after-release visibility window.

    Returns True when the operator-set release window is currently
    open — ``responses_release_at`` is set and reached, and either
    ``responses_release_until`` is NULL (open-ended) or hasn't yet
    arrived. Mirrors the predicate spelled out in
    ``spec/visibility_policy.md`` §3.2 and the resolver predicate
    in ``guide/archive/participant_model_upgrade.md`` §3.3.

    Anchor-null inertness: a saved ``responses_release_until``
    with no anchor reads as "not open yet" — the release-window
    doesn't open until the operator sets the anchor.

    **The session must be ``expired``** (Segment 19F PR 2a, author
    2026-09-07). The two visibility windows mean literally "as data is
    coming in" (``while_ongoing``, ``ready`` and before End, :func:`is_ongoing`) and "after the
    review has
    closed" (``after_release`` = ``expired``); responses are released
    *because the session is over*. That was already the Workflow card's
    rule — it gates both Release and Stop-release on ``is_expired`` and
    says so in a comment — but the predicate itself checked only the
    anchors, so every path that sets them without the button opened the
    window in a state the UI would never offer:

    * an anchor **backdated** on Session Edit or Quick Setup, where
      ``parse_and_validate_responses_release_at`` deliberately applies no
      lead-time floor, opened the window on a ``draft`` session; and
    * ``revert_session_to_draft`` (``expired`` → ``draft``) does **not**
      clear the anchor, so a session the operator withdrew kept showing
      released responses to every non-operator audience.

    The second is the one that motivated the change: an operator who
    reverts to draft believes the session has been withdrawn, back to
    before activation. The anchor is left in place and simply goes inert
    — re-closing the session re-opens the window on the schedule they
    originally set, which is what "release at time T" should mean.

    **Never on a linked session** (segment 23E): its application shows
    results in Review Robin's place, so no after-release grant resolves,
    whatever the anchors say.
    """
    if not is_expired(review_session) or linked_apps.locks(
        review_session, linked_apps.Lock.RELEASE
    ):
        return False
    anchor = _as_utc(review_session.responses_release_at)
    if anchor is None:
        return False
    if now is None:
        now = datetime.now(UTC)
    if now < anchor:
        return False
    close = _as_utc(review_session.responses_release_until)
    return not (close is not None and now >= close)


def is_editable(review_session: ReviewSession) -> bool:
    """True when setup-mutating routes are allowed (``draft`` or ``validated``)."""
    return is_draft(review_session) or is_validated(review_session)


def require_editable(db: Session, review_session: ReviewSession) -> ReviewSession:
    """Lock + re-read the session, refuse unless :func:`is_editable`.

    The setup services' gate (findings Bc4): decided on the committed
    status, so a save cannot land on a session that went ``ready``
    after the request loaded it."""
    return session_guard.require_state(
        db,
        review_session,
        is_editable,
        code="not_editable",
        message="Session is {status}; revert to draft to edit",
    )


def require_not_archived(
    db: Session,
    review_session: ReviewSession,
    *,
    message: str = "Session is archived; observer edits are not allowed.",
) -> ReviewSession:
    """Lock + re-read, refuse an ``archived`` session — the Observers
    roster's gate, which stays open while the session runs, and the
    email template editor's (findings O2)."""
    return session_guard.require_state(
        db,
        review_session,
        lambda locked: not is_archived(locked),
        code="archived",
        message=message,
    )


def require_not_ready(db: Session, review_session: ReviewSession) -> ReviewSession:
    """Lock + re-read, refuse a ``ready`` session — Session Home's
    Delete Data and Delete session gate (rulings C7 = G7)."""
    return session_guard.require_state(
        db,
        review_session,
        lambda locked: not is_ready(locked),
        code="session_ready",
        message="Session is {status}; revert to draft first to delete.",
    )


def require_validated_or_ready(db: Session, review_session: ReviewSession) -> ReviewSession:
    """Lock + re-read, refuse unless ``validated`` or ``ready`` — the
    invitation Send and Regenerate gate, bulk and per-row (findings Bc5;
    per-row since 14F follow-up 1)."""
    return session_guard.require_state(
        db,
        review_session,
        lambda locked: is_validated(locked) or is_ready(locked),
        code="not_prepared",
        message=(
            "Invitations can only be issued once the session has been "
            "prepared (validated or ready)."
        ),
    )


def require_ready(db: Session, review_session: ReviewSession) -> ReviewSession:
    """Lock + re-read, refuse unless ``ready`` — the reminders' gate
    (findings Bc5)."""
    return session_guard.require_state(
        db,
        review_session,
        is_ready,
        code="not_ready",
        message="This action is available only once the session is Activated.",
    )


def require_accepting_responses(
    db: Session, review_session: ReviewSession, reviewer: Reviewer | None = None
) -> ReviewSession:
    """Lock + re-read, refuse unless ``ready`` and before its deadline —
    the reviewer's Save, Submit, Clear and Recall gate (findings L3), so
    a write cannot land on a session closed or reverted since the
    route's own check. The instruments' ``accepting_responses`` flags
    are not re-read: every change to them comes with a status change
    or with the deadline passing, both of which this checks.

    The lock is shared: a transition waits for the write to commit, but
    reviewers saving at once do not queue behind each other. The writes
    neither update the session row nor lock it again."""

    def accepts(locked: ReviewSession) -> bool:
        if reviewer is not None:
            # Re-read under the lock: an operator may have moved this
            # reviewer's End (segment 20S) or closed them (20U) since the
            # request loaded it.
            db.refresh(reviewer)
            if reviewer_closed_early(reviewer):
                return False
        if is_ready(locked) and not deadline_has_passed(locked):
            return True
        return reviewer is not None and reviewer_end_open(locked, reviewer)

    return session_guard.require_state(
        db,
        review_session,
        accepts,
        code="not_accepting_responses",
        message="This review is no longer accepting responses.",
        shared=True,
    )


@dataclass
class ReadinessReport:
    """Activation gate input split by severity."""

    errors: list[ValidationIssue] = field(default_factory=list[ValidationIssue])
    warnings: list[ValidationIssue] = field(default_factory=list[ValidationIssue])
    info: list[ValidationIssue] = field(default_factory=list[ValidationIssue])

    @property
    def can_activate(self) -> bool:
        return not self.errors

    @property
    def has_non_blocking_findings(self) -> bool:
        """True iff there are warnings that require operator
        acknowledgment to activate. Info-severity issues are advisory
        only and don't trigger the acknowledgment ceremony — they were
        unused before Segment 11G PR B added the first info rule
        (``email_template.no_help_contact``)."""
        return bool(self.warnings)


def build_readiness_report(issues: list[ValidationIssue]) -> ReadinessReport:
    report = ReadinessReport()
    for issue in issues:
        if issue.severity is Severity.error:
            report.errors.append(issue)
        elif issue.severity is Severity.warning:
            report.warnings.append(issue)
        else:
            report.info.append(issue)
    return report


# --------------------------------------------------------------------------- #
# Activation / revert
# --------------------------------------------------------------------------- #


def mark_validated(
    db: Session,
    *,
    review_session: ReviewSession,
    user: User,
    report: ReadinessReport,
    correlation_id: str | None = None,
) -> ReviewSession:
    """Flip ``draft → validated`` when the readiness report has no errors.

    Idempotent: a no-op when the session is already ``validated``. Raises
    ``LifecycleError`` if the session is not in ``draft``/``validated`` or
    if the report still has blocking errors. D3: warnings are implicitly
    acknowledged at the moment of transition.
    """
    session_guard.lock_session(db, review_session)
    if is_validated(review_session):
        return review_session
    if not is_draft(review_session):
        raise LifecycleError(
            f"Session is {review_session.status}, can only mark validated from draft",
            code="not_draft",
        )
    if not report.can_activate:
        raise LifecycleError(
            f"Cannot mark validated: {len(report.errors)} blocking error(s)",
            code="has_errors",
        )

    review_session.status = SessionStatus.validated.value
    db.flush()
    audit.write_event(
        db,
        event_type="session.validated",
        summary=f"Session {review_session.code} marked validated",
        actor_user_id=user.id,
        session=review_session,
        payload=audit.counts(
            warnings=len(report.warnings),
            info=len(report.info),
        ),
        correlation_id=correlation_id,
    )
    db.commit()
    db.refresh(review_session)
    return review_session


def invalidate_if_validated(
    db: Session,
    *,
    review_session: ReviewSession,
    user: User | None,
    reason: str,
    correlation_id: str | None = None,
) -> None:
    """Idempotent ``validated → draft`` flip used by setup-mutating services.

    No-op for any other status (``draft``, ``ready``, ``expired``,
    ``archived``). Mutating services call this at their entry point so
    the ``validated → draft`` invariant is enforced where the mutation
    happens, not where the request happens — a route that forgets to
    wrap its service call no longer silently breaks the invariant.

    Takes no lock of its own (findings Bc4): it is called from inside
    setup services, many reached from async handlers, so a caller that
    needs the status decided as committed takes the session lock first
    (``require_editable``). Nor does it commit: the flip lands with the
    caller's own commit, so the lock that caller took holds from its
    gate through the edit — a commit here would release it, and another
    request could archive or re-validate the session before the edit
    lands (Codex on #2882). If the caller fails after this and nothing
    commits the transaction, the flip goes with the edit; a caller that
    catches the failure and commits anyway commits the flip too.
    """
    if is_validated(review_session):
        _flip_to_draft(
            db,
            review_session=review_session,
            user=user,
            reason=reason,
            correlation_id=correlation_id,
        )


def _flip_to_draft(
    db: Session,
    *,
    review_session: ReviewSession,
    user: User | None,
    reason: str,
    correlation_id: str | None,
) -> None:
    """``validated → draft`` and its audit row, flushed, not committed."""
    review_session.status = SessionStatus.draft.value
    db.flush()
    audit.write_event(
        db,
        event_type="session.invalidated",
        summary=f"Session {review_session.code} invalidated ({reason})",
        # A caller with no actor (a service called from a test or a
        # script) records the flip unattributed rather than failing.
        actor_user_id=user.id if user is not None else None,
        session=review_session,
        reason=reason,
        correlation_id=correlation_id,
    )


def invalidate_session(
    db: Session,
    *,
    review_session: ReviewSession,
    user: User,
    reason: str,
    correlation_id: str | None = None,
) -> ReviewSession:
    """Flip ``validated → draft`` and commit it: the operator's explicit
    Revert (``operator_revert``). A setup edit flips through
    :func:`invalidate_if_validated`, which leaves the commit to the edit.

    No-op if the session is already ``draft``. Raises ``LifecycleError``
    from any status but ``validated``; ``operator_revert`` sends those to
    ``revert_session_to_draft`` instead, so it never reaches the raise.
    """
    if is_draft(review_session):
        return review_session
    if not is_validated(review_session):
        raise LifecycleError(
            f"Session is {review_session.status}, can only invalidate from validated",
            code="not_validated",
        )

    _flip_to_draft(
        db,
        review_session=review_session,
        user=user,
        reason=reason,
        correlation_id=correlation_id,
    )
    unit_of_work.commit(db)
    db.refresh(review_session)
    return review_session


def activate_session(
    db: Session,
    *,
    review_session: ReviewSession,
    user: User | None,
    report: ReadinessReport,
    acknowledge_warnings: bool,
    correlation_id: str | None = None,
    trigger: str = "operator",
) -> ReviewSession:
    """Flip session to ``ready`` and open every instrument.

    Requires the session to be in ``validated``. Raises ``LifecycleError``
    if the readiness report has errors, or if it has warnings/info and the
    operator did not pass ``acknowledge_warnings``.

    ``user`` is the operator who clicked Activate; pass ``None`` when
    the call comes from the Segment 18G scheduled-activation trigger
    (``actor_user_id`` on the audit event matches the
    ``observe_deadline`` convention). ``trigger`` flows into
    ``context.trigger`` on the ``session.activated`` audit event so
    operator-vs-scheduled provenance is visible in the log.

    On success the function also **clears**
    ``scheduled_activate_at`` in the same transaction — the Part 1
    "manual-activate consumes the schedule" / "scheduled-trigger
    consumes the schedule" rule. Either way, once the session is
    ``ready`` the schedule has done its job.
    """
    session_guard.lock_session(db, review_session)
    if not is_validated(review_session):
        raise LifecycleError(
            f"Session is {review_session.status}, can only activate from validated",
            code="not_validated",
        )
    if not report.can_activate:
        raise LifecycleError(
            f"Cannot activate: {len(report.errors)} blocking error(s)",
            code="has_errors",
        )
    if report.has_non_blocking_findings and not acknowledge_warnings:
        raise LifecycleError(
            "Activation requires acknowledging warnings",
            code="needs_acknowledge",
        )

    prev_status = review_session.status
    review_session.status = SessionStatus.ready.value
    # First-activation stamp (17B Phase 2 PR A). Lights up the
    # **Start** column on the reviewer lobby. Idempotent on
    # subsequent re-activations — the column records the
    # *first* time this session went live; later revert + re-
    # activate cycles don't overwrite it.
    if review_session.activated_at is None:
        review_session.activated_at = datetime.now(UTC)
    # Consume the scheduled-activation column (Segment 18G Part 1).
    # Whether activation fired via the scheduled trigger or via a
    # manual click during the window, the schedule has done its job.
    review_session.scheduled_activate_at = None
    instruments = list(
        db.execute(select(Instrument).where(Instrument.session_id == review_session.id)).scalars()
    )
    for instrument in instruments:
        # Wave 5 PR 5.3 — every instrument flips to accepting on
        # activate. One with no stored Band 1 rule (all links All)
        # evaluates as the synthetic Full Matrix (Wave 4 PR 1).
        instrument.accepting_responses = True
        instrument.deadline_closed_at = None
    db.flush()

    audit.write_event(
        db,
        event_type="session.activated",
        summary=f"Session {review_session.code} activated",
        actor_user_id=user.id if user is not None else None,
        session=review_session,
        payload=audit.counts(
            warnings=len(report.warnings),
            info=len(report.info),
            instruments=len(instruments),
        ),
        context={
            "prev_status": prev_status,
            "override_warnings": bool(report.has_non_blocking_findings),
            "trigger": trigger,
        },
        correlation_id=correlation_id,
    )
    db.commit()
    db.refresh(review_session)
    log.info(
        "session activated",
        extra={
            "session_id": review_session.id,
            "code": review_session.code,
            "instruments": len(instruments),
            "override_warnings": bool(report.has_non_blocking_findings),
            "trigger": trigger,
            "correlation_id": correlation_id,
        },
    )
    return review_session


def expire_session(
    db: Session,
    *,
    review_session: ReviewSession,
    user: User,
    correlation_id: str | None = None,
) -> ReviewSession:
    """Flip ``ready → expired`` and close every instrument.

    The operator's "Close session" button on the Workflow card.
    Responses are preserved (drafts + submitted); whether reviewers
    can still read them is the visibility policy's call
    (``visibility_policies.reviewer_sees_own_responses``). From ``expired`` the
    operator can Revert to draft (see :func:`revert_session_to_draft`)
    to reopen the session for editing.
    """
    session_guard.lock_session(db, review_session)
    if not is_ready(review_session):
        raise LifecycleError(
            f"Session is {review_session.status}, can only expire from ready",
            code="not_ready",
        )
    return close_locked(db, review_session=review_session, user=user, correlation_id=correlation_id)


def close_locked(
    db: Session,
    *,
    review_session: ReviewSession,
    user: User,
    correlation_id: str | None = None,
    context: dict[str, str] | None = None,
) -> ReviewSession:
    """Move the session to ``expired`` and close every instrument; commits.

    The caller holds the session lock and has checked the starting
    state: :func:`expire_session` from ``ready``, and *Close again*
    from ``draft`` (segment 20V, ``app/services/close_again.py``, which
    passes ``context={"from": "draft"}``). The event carries no
    ``reason``, so it reads as a close by hand."""
    instruments = list(
        db.execute(select(Instrument).where(Instrument.session_id == review_session.id)).scalars()
    )
    closed_instrument_ids: list[int] = []
    for instrument in instruments:
        if instrument.accepting_responses:
            closed_instrument_ids.append(instrument.id)
        instrument.accepting_responses = False
    review_session.status = SessionStatus.expired.value
    db.flush()

    audit.write_event(
        db,
        event_type="session.expired",
        summary=f"Session {review_session.code} closed (expired)",
        actor_user_id=user.id,
        session=review_session,
        payload=audit.counts(
            closed_instruments=len(closed_instrument_ids),
        ),
        context=context,
        correlation_id=correlation_id,
    )
    db.commit()
    db.refresh(review_session)
    return review_session


def revert_session_to_draft(
    db: Session,
    *,
    review_session: ReviewSession,
    user: User,
    confirm: bool,
    correlation_id: str | None = None,
    reopen_closed_early: bool = False,
) -> ReviewSession:
    """Flip ready→draft (or expired→draft), close all instruments,
    preserve responses. Reviewers closed with *Close now* stay closed
    unless ``reopen_closed_early`` (the confirmation's checkbox, segment
    20U), which clears every ``closed_early_at`` in the same commit.

    Accepts both ``ready`` and ``expired`` as the starting state:
    from ``ready`` it's the live "Revert to draft" action mid-
    session; from ``expired`` it's the recovery path after the
    operator closed the session and wants to reopen it for
    editing. Both transitions preserve every ``Response`` row
    (drafts + submitted) so the operator's choice of "close
    session" / "revert" never destroys reviewer work — only
    Generate's reconcile drop ever does.
    """
    session_guard.lock_session(db, review_session)
    if not (is_ready(review_session) or is_expired(review_session)):
        raise LifecycleError(
            f"Session is {review_session.status}, can only revert from ready or expired",
            code="not_ready",
        )
    if not confirm:
        raise LifecycleError(
            "Revert requires the confirm checkbox",
            code="needs_confirm",
        )

    instruments = list(
        db.execute(select(Instrument).where(Instrument.session_id == review_session.id)).scalars()
    )
    closed_instrument_ids: list[int] = []
    for instrument in instruments:
        if instrument.accepting_responses:
            closed_instrument_ids.append(instrument.id)
        instrument.accepting_responses = False

    response_count = len(
        list(
            db.execute(
                select(Response.id)
                .join(Assignment, Assignment.id == Response.assignment_id)
                .where(Assignment.session_id == review_session.id)
            ).scalars()
        )
    )
    review_session.status = SessionStatus.draft.value
    reopened = (
        _reopen_closed_early(db, review_session, user=user, correlation_id=correlation_id)
        if reopen_closed_early
        else 0
    )
    db.flush()

    audit.write_event(
        db,
        event_type="session.reverted_to_draft",
        summary=f"Session {review_session.code} reverted to draft",
        actor_user_id=user.id,
        session=review_session,
        payload=audit.counts(
            closed_instruments=len(closed_instrument_ids),
            responses_at_revert=response_count,
            reopened_reviewers=reopened,
        ),
        correlation_id=correlation_id,
    )
    db.commit()
    db.refresh(review_session)
    return review_session


def _reopen_closed_early(
    db: Session,
    review_session: ReviewSession,
    *,
    user: User,
    correlation_id: str | None,
) -> int:
    """Clear every reviewer's ``closed_early_at`` (segment 20U), one
    ``reviewer.reopened`` each with ``reason="revert"``; the count."""
    closed = list(
        db.execute(
            select(Reviewer).where(
                Reviewer.session_id == review_session.id,
                Reviewer.closed_early_at.is_not(None),
            )
        ).scalars()
    )
    for reviewer in closed:
        removed = _as_utc(reviewer.closed_early_at)
        reviewer.closed_early_at = None
        audit.write_event(
            db,
            event_type="reviewer.reopened",
            summary=f"Reviewer {reviewer.email} reopened at revert",
            actor_user_id=user.id,
            session=review_session,
            payload=audit.snapshot({"closed_early_at": removed.isoformat() if removed else None}),
            reason="revert",
            refs={"reviewer_id": reviewer.id},
            correlation_id=correlation_id,
        )
    return len(closed)


def operator_revert(
    db: Session,
    *,
    review_session: ReviewSession,
    user: User,
    confirm: bool,
    correlation_id: str | None = None,
    reopen_closed_early: bool = False,
) -> ReviewSession:
    """Session Home's Revert to draft: ``validated → draft`` by
    invalidation, ``ready`` / ``expired → draft`` by
    :func:`revert_session_to_draft`.

    Which of the two applies is decided on the row re-read under the
    session lock (findings Bc4): a scheduled activation that committed
    after the request loaded ``validated`` takes the ``ready`` path —
    its confirm and its instrument close — rather than having ``draft``
    written over it."""
    session_guard.lock_session(db, review_session)
    if is_validated(review_session):
        return invalidate_session(
            db,
            review_session=review_session,
            user=user,
            reason="operator_revert",
            correlation_id=correlation_id,
        )
    return revert_session_to_draft(
        db,
        review_session=review_session,
        user=user,
        confirm=confirm,
        correlation_id=correlation_id,
        reopen_closed_early=reopen_closed_early,
    )


def release_responses_now(
    db: Session,
    *,
    review_session: ReviewSession,
    user: User,
    correlation_id: str | None = None,
) -> ReviewSession:
    """Force the response-release window open by stamping
    ``responses_release_at = now()`` and clearing any prior
    ``responses_release_until`` close-stamp.

    The "Release responses" button on the Workflow card calls
    this. It's a manual override on the schedule the operator
    set during edit — useful when an operator wants to publish
    results ahead of the scheduled release time, or when they
    previously stopped a release and want to re-open it.

    Emits ``session.responses_released`` with a snapshot of the
    new ``responses_release_at`` + a ``cleared_until`` flag when
    the prior close-stamp was non-null. The session lifecycle
    state isn't changed by this call.

    **They are no longer orthogonal, though** (19F PR 2a): the
    window this stamps only *opens* while the session is
    ``expired``, so it refuses any other state (``not_expired``):
    on a ``ready`` session with no End, a stamped Release-from would
    become the review's end and close the session at the next
    observation (findings 2026-11-20 corpus B5). The Workflow card
    offers the button only on an expired session.
    """
    session_guard.require_state(
        db,
        review_session,
        lambda locked: not is_archived(locked),
        code="archived",
        message="Archived sessions can't have responses released.",
    )
    session_guard.require_state(
        db,
        review_session,
        lambda locked: not linked_apps.locks(locked, linked_apps.Lock.RELEASE),
        code="linked",
        message=linked_apps.off_message(review_session, "Release"),
    )
    session_guard.require_state(
        db,
        review_session,
        is_expired,
        code="not_expired",
        message="Responses can be released only once the session is closed.",
    )
    now = datetime.now(UTC)
    cleared_until = review_session.responses_release_until is not None
    review_session.responses_release_at = now
    review_session.responses_release_until = None
    db.flush()
    audit.write_event(
        db,
        event_type="session.responses_released",
        summary=(f"Session {review_session.code} responses released ({now.isoformat()})"),
        actor_user_id=user.id,
        session=review_session,
        payload=audit.snapshot(
            {
                "responses_release_at": now.isoformat(),
                "cleared_until": cleared_until,
            }
        ),
        correlation_id=correlation_id,
    )
    db.commit()
    db.refresh(review_session)
    return review_session


def stop_responses_release(
    db: Session,
    *,
    review_session: ReviewSession,
    user: User,
    correlation_id: str | None = None,
) -> ReviewSession:
    """Close the response-release window by stamping
    ``responses_release_until = now()``.

    The "Stop releasing" button on the Workflow card
    calls this. Mirrors the release flow: the operator picks
    the close moment manually, overriding any scheduled
    ``responses_release_until``. Idempotent — a session whose
    window is already closed gets a fresh stamp on the close
    column but the audit log records each press.

    Emits ``session.responses_release_stopped`` with the new
    close-stamp. Only on an ``expired`` session (``not_expired``
    otherwise), as :func:`release_responses_now`: a stamp before the
    close would block a release scheduled for later.
    """
    session_guard.require_state(
        db,
        review_session,
        lambda locked: not is_archived(locked),
        code="archived",
        message="Archived sessions can't have releases stopped.",
    )
    session_guard.require_state(
        db,
        review_session,
        lambda locked: not linked_apps.locks(locked, linked_apps.Lock.RELEASE),
        code="linked",
        message=linked_apps.off_message(review_session, "Release"),
    )
    session_guard.require_state(
        db,
        review_session,
        is_expired,
        code="not_expired",
        message="A release can be stopped only once the session is closed.",
    )
    now = datetime.now(UTC)
    review_session.responses_release_until = now
    db.flush()
    audit.write_event(
        db,
        event_type="session.responses_release_stopped",
        summary=(f"Session {review_session.code} response release stopped ({now.isoformat()})"),
        actor_user_id=user.id,
        session=review_session,
        payload=audit.snapshot({"responses_release_until": now.isoformat()}),
        correlation_id=correlation_id,
    )
    db.commit()
    db.refresh(review_session)
    return review_session


def archive_session(
    db: Session,
    *,
    review_session: ReviewSession,
    user: User,
    correlation_id: str | None = None,
) -> ReviewSession:
    """Flip any non-archived session into ``archived`` — file it
    out of the active lobby.

    Clears every instrument's ``accepting_responses``, as every other
    exit from ``ready`` does. Archiving is reversible (see ``unarchive_session``) and
    deletes no data. Accepts any starting state except
    ``archived`` itself; the audit event records the actual
    from-state so the round-trip is reconstructible. The lobby's
    "Purge and archive" and the Extract data page's Archive card
    reach it through ``session_purge.purge_and_archive``, which
    first refuses any session ``can_archive`` rejects; the
    workflow card's "Archive session" route calls it directly.
    """
    session_guard.lock_session(db, review_session)
    if is_archived(review_session):
        raise LifecycleError(
            f"Session is already {review_session.status}",
            code="already_archived",
        )
    from_status = review_session.status
    # Archive is an exit from ``ready`` like Close and Revert, so it
    # closes every instrument too (findings L5); unarchive then lands
    # in ``draft`` with nothing accepting.
    for instrument in db.execute(
        select(Instrument).where(Instrument.session_id == review_session.id)
    ).scalars():
        instrument.accepting_responses = False
    review_session.status = SessionStatus.archived.value
    db.flush()
    audit.write_event(
        db,
        event_type="session.archived",
        summary=f"Session {review_session.code} archived",
        actor_user_id=user.id,
        session=review_session,
        payload=audit.changes({"status": [from_status, SessionStatus.archived.value]}),
        correlation_id=correlation_id,
    )
    unit_of_work.commit(db)
    db.refresh(review_session)
    return review_session


def unarchive_session(
    db: Session,
    *,
    review_session: ReviewSession,
    user: User,
    correlation_id: str | None = None,
) -> ReviewSession:
    """Flip ``archived → draft`` — restore an archived session to the
    active lobby. Raises ``LifecycleError`` if not archived."""
    session_guard.lock_session(db, review_session)
    if review_session.status != SessionStatus.archived.value:
        raise LifecycleError(
            f"Session is {review_session.status}, can only unarchive from archived",
            code="not_archived",
        )
    review_session.status = SessionStatus.draft.value
    db.flush()
    audit.write_event(
        db,
        event_type="session.unarchived",
        summary=f"Session {review_session.code} unarchived",
        actor_user_id=user.id,
        session=review_session,
        payload=audit.changes({"status": ["archived", "draft"]}),
        correlation_id=correlation_id,
    )
    db.commit()
    db.refresh(review_session)
    return review_session


# --------------------------------------------------------------------------- #
# Per-instrument controls
# --------------------------------------------------------------------------- #
# Accepting is session-wide, so there is no per-instrument open or close:
# ``activate_session`` opens every instrument, and ``observe_deadline``,
# Close session (``expire_session``), Revert and Archive close them all.
# ``open_instrument`` / ``close_instrument`` were removed with their routes
# on 2026-10-01.


# --------------------------------------------------------------------------- #
# Acceptance predicate + lazy deadline observer
# --------------------------------------------------------------------------- #


def _aware(value: datetime) -> datetime:
    """Treat naive datetimes as UTC for comparison (SQLite-stored timestamps)."""
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value


def deadline_has_passed(review_session: ReviewSession, *, now: datetime | None = None) -> bool:
    """Whether the review's end (:func:`review_end`: End, or with no End,
    Release from) is set and behind us. With neither set it never
    passes."""
    end = review_end(review_session)
    if end is None:
        return False
    current = now or datetime.now(UTC)
    return current >= end


#: Why a reviewer's own End cannot be edited (segment 20S), shown as the
#: disabled Edit's tooltip on the drill-in's Invitation card.
REVIEWER_END_NOT_CLOSED = "Available once the session has ended, until responses are released"
REVIEWER_END_RELEASED = "Responses have been released"
REVIEWER_END_ARCHIVED = "The session is archived"


def reviewer_end_refusal(
    review_session: ReviewSession, *, now: datetime | None = None
) -> str | None:
    """Why a reviewer's own End cannot be set now, or ``None`` when it can
    (segment 20S, author 2026-12-05): the session is closed (``expired``,
    by its End or by Close session) and responses are not yet releasing,
    so *Release responses from* is unset or still ahead. An archived
    session is not ``expired``, so it refuses with the first reason."""
    if is_archived(review_session):
        return REVIEWER_END_ARCHIVED
    if not is_expired(review_session):
        return REVIEWER_END_NOT_CLOSED
    release = _as_utc(review_session.responses_release_at)
    current = now or datetime.now(UTC)
    if release is not None and current >= release:
        return REVIEWER_END_RELEASED
    return None


def reviewer_end_applies(
    review_session: ReviewSession, reviewer: Reviewer | None
) -> datetime | None:
    """The reviewer's own End as it counts (segment 20S), or ``None``:
    set, later than the session's End (one left over from an earlier
    run, before a later End, does not count), and capped at *Release
    responses from*, since a release that starts ends every extension.
    Reads ``end_at`` with ``getattr`` for the previews' stand-in."""
    own = _as_utc(getattr(reviewer, "end_at", None))
    if own is None or reviewer_closed_early(reviewer):
        # A reviewer closed with *Close now* has no running End (segment
        # 20U): an End left from an earlier run must not reopen them on
        # /me, the read-back, the table or `$deadline` (cold read, 20U).
        return None
    end = _as_utc(review_session.deadline)
    if end is not None and own <= end:
        return None
    release = _as_utc(review_session.responses_release_at)
    return min(own, release) if release is not None else own


def reviewer_closed_early(reviewer: Reviewer | None) -> bool:
    """Whether an operator's *Close now* (segment 20U) has closed the
    session for ``reviewer`` alone. Reads ``closed_early_at`` with
    ``getattr`` for the previews' stand-in."""
    return getattr(reviewer, "closed_early_at", None) is not None


def reviewer_end_open(
    review_session: ReviewSession,
    reviewer: Reviewer | None,
    *,
    now: datetime | None = None,
) -> bool:
    """Whether ``reviewer``'s own End (segment 20S) keeps the closed
    session open for them alone: the session is ``expired`` and their
    End, as it counts (:func:`reviewer_end_applies`), is still ahead.
    Revert and archive leave the column, so it applies again only once
    the session is closed again."""
    if not is_expired(review_session):
        return False
    own = reviewer_end_applies(review_session, reviewer)
    return own is not None and (now or datetime.now(UTC)) < own


def recall_allowed(
    review_session: ReviewSession,
    *,
    now: datetime | None = None,
    reviewer: Reviewer | None = None,
) -> bool:
    """Whether a reviewer may recall their submission: the session is
    ``ready`` and its deadline hasn't passed. Past either, the form a
    recall lands on is read-only and Submit is refused (participant
    audit M1). The summary's button and the Recall route both read
    this. A reviewer whose own End is running may recall too (segment
    20S); one closed with *Close now* may not (20U)."""
    if reviewer_closed_early(reviewer):
        return False
    if reviewer_end_open(review_session, reviewer, now=now):
        return True
    return is_ready(review_session) and not deadline_has_passed(review_session, now=now)


def session_accepts_responses(
    review_session: ReviewSession,
    instrument: Instrument,
    *,
    now: datetime | None = None,
    reviewer: Reviewer | None = None,
) -> bool:
    """Whether ``instrument`` takes writes now. A reviewer whose own End
    is running writes to it in the closed session (segment 20S): the
    instruments' flags are session-wide, so the close that cleared them
    does not speak for that reviewer (``spec/lifecycle.md`` §4). One an
    operator closed with *Close now* writes to nothing (segment 20U)."""
    if reviewer_closed_early(reviewer):
        return False
    if reviewer_end_open(review_session, reviewer, now=now):
        return True
    if not is_ready(review_session):
        return False
    if not instrument.accepting_responses:
        return False
    return not deadline_has_passed(review_session, now=now)


def session_status_for_reviewer(
    db: Session,
    *,
    reviewer: Reviewer,
    review_session: ReviewSession,
    now: datetime | None = None,
) -> str:
    """One reviewer's view of one session — ``"not opened"`` /
    ``"open"`` / ``"closed"`` (Segment 17B Phase 2 PR A). No longer a
    displayed label: ``/me`` shows ``views.participant_session_status``
    (participant audit M6). This decides whether the reviewer's link
    is live (``!= "not opened"``).

    A non-mutating peek at the session's state. Does not call
    :func:`observe_deadline`; the deadline check flows through
    :func:`session_accepts_responses` directly, so a past
    deadline reads as ``closed`` even on instruments whose
    ``accepting_responses=True`` flag hasn't been flipped yet.

    The post-Close-session ``expired`` state reports as
    ``"closed"`` (not ``"not opened"``) so the reviewer
    dashboard keeps the link to the session live — without that,
    reviewers couldn't reach ``/summary`` or the read-only surface
    after the operator closed the session.

    State → return value mapping:

    =================  =================================
    Lifecycle state    Returns
    =================  =================================
    ``draft``          ``"not opened"``
    ``validated``      ``"not opened"``
    ``archived``       ``"not opened"`` (by design — archive
                       retires a session out of reviewer reach;
                       the dashboard hides its link)
    ``expired``        ``"closed"``
    ``ready``          ``"open"`` if any instrument is
                       accepting + before deadline + the
                       reviewer has ≥1 active assignment
                       and is not closed early (20U),
                       else ``"closed"``
    =================  =================================
    """
    if is_expired(review_session):
        return "closed"
    if not is_ready(review_session):
        return "not opened"
    assignment_rows = db.execute(
        select(Assignment).where(
            Assignment.session_id == review_session.id,
            Assignment.reviewer_id == reviewer.id,
            Assignment.include.is_(True),
        )
    ).scalars()
    instrument_ids = {a.instrument_id for a in assignment_rows}
    if not instrument_ids:
        # Reviewer has no active assignments on this session.
        # Treat as closed from their POV — there is nothing to
        # open.
        return "closed"
    instruments = db.execute(select(Instrument).where(Instrument.id.in_(instrument_ids))).scalars()
    for instrument in instruments:
        if session_accepts_responses(review_session, instrument, now=now, reviewer=reviewer):
            return "open"
    return "closed"


def _reopen_while_live(
    db: Session,
    review_session: ReviewSession,
    *,
    correlation_id: str | None,
) -> None:
    """Reopen any instrument a live session left closed.

    Only for a ``ready`` session before its deadline (the caller checks
    the deadline): every other state either has no accepting at all or
    closes it session-wide. Emits ``instrument.opened`` with
    ``reason="session_wide"`` per instrument reopened, so the heal is on
    the audit log. A no-op once no session carries a split.
    """
    if not is_ready(review_session):
        return

    def _closed(*, fresh: bool = False) -> list[Instrument]:
        query = select(Instrument).where(
            Instrument.session_id == review_session.id,
            Instrument.accepting_responses.is_(False),
        )
        if fresh:
            # After the lock (which flushed first): re-read rows loaded
            # earlier, which may be stale.
            query = query.execution_options(populate_existing=True)
        return list(db.execute(query).scalars())

    if not _closed():
        return
    # Something to heal: lock and decide again, so a Close session that
    # committed since this request loaded the row is not undone
    # (findings Bc4). Unlocked until then: this runs on every reviewer
    # request and almost always has nothing to do.
    session_guard.lock_session(db, review_session)
    if not is_ready(review_session):
        db.commit()  # Release the lock (findings N5).
        return
    closed = _closed(fresh=True)
    # Imported here, not at module level: the instruments package
    # imports this module.
    from app.services.instruments import _instrument_label

    for instrument in closed:
        instrument.accepting_responses = True
        instrument.deadline_closed_at = None
        audit.write_event(
            db,
            event_type="instrument.opened",
            summary=(
                f"Instrument {_instrument_label(instrument)} reopened (accepting is session-wide)"
            ),
            actor_user_id=None,
            session=review_session,
            refs={"instrument_id": instrument.id},
            reason="session_wide",
            correlation_id=correlation_id,
        )
    db.flush()
    db.commit()


def _expire_at_end(
    db: Session,
    review_session: ReviewSession,
    *,
    closed: int,
    correlation_id: str | None,
) -> None:
    """End closes the session (author, 2026-11-04, segment 14E): the same
    ``ready → expired`` as the operator's Close session, so a release
    window set beforehand opens unattended. No actor; ``reason="deadline"``
    for End, ``"release"`` when no End and Release from ended it. The
    caller holds the session lock and commits."""
    if not is_ready(review_session):
        return
    review_session.status = SessionStatus.expired.value
    by_end = review_session.deadline is not None
    audit.write_event(
        db,
        event_type="session.expired",
        summary=(
            f"Session {review_session.code} closed "
            + ("(End reached)" if by_end else "(release started)")
        ),
        actor_user_id=None,
        session=review_session,
        payload=audit.counts(closed_instruments=closed),
        reason="deadline" if by_end else "release",
        context=_end_context(review_session),
        correlation_id=correlation_id,
    )


def _end_context(review_session: ReviewSession) -> dict[str, str]:
    """The moment that ended the review, under its own name."""
    if review_session.deadline is not None:
        return {"deadline": _aware(review_session.deadline).isoformat()}
    end = review_end(review_session)
    # Called once the review has ended, so it has an end.
    assert end is not None
    return {"release_at": end.isoformat()}


def closed_at_deadline(db: Session, review_session: ReviewSession) -> bool:
    """Whether the review's end (End, or with no End, Release from) closed
    this session's instruments (``deadline_closed_at`` set), as against the
    operator's Close session before it, which does not stamp it. The
    refused-write notice names the deadline only for a real End."""
    return (
        db.execute(
            select(Instrument.id)
            .where(
                Instrument.session_id == review_session.id,
                Instrument.deadline_closed_at.is_not(None),
            )
            .limit(1)
        ).first()
        is not None
    )


def _deadline_already_recorded(db: Session, review_session: ReviewSession) -> bool:
    """Whether ``session.deadline_reached`` already stands for the
    session's current End, its ``context.deadline`` compared as an
    instant."""
    deadline = review_session.deadline
    if deadline is None:
        return False
    target = deadline if deadline.tzinfo else deadline.replace(tzinfo=UTC)
    rows = db.execute(
        select(AuditEvent.detail).where(
            AuditEvent.session_id == review_session.id,
            AuditEvent.event_type == "session.deadline_reached",
        )
    ).scalars()
    for detail in rows:
        envelope = json_object(detail)
        context = json_object(envelope.get("context")) if envelope is not None else None
        raw = context.get("deadline") if context is not None else None
        if not isinstance(raw, str):
            continue
        try:
            recorded = datetime.fromisoformat(raw)
        except ValueError:
            continue
        if (recorded if recorded.tzinfo else recorded.replace(tzinfo=UTC)) == target:
            return True
    return False


def _write_deadline_reached(
    db: Session, review_session: ReviewSession, *, correlation_id: str | None
) -> None:
    """One ``session.deadline_reached`` per crossing (segment 14E), with
    the submitted count as it stands at the deadline, which a later report
    quotes (14C Item 2's "Deadline reached"). Written by whichever close
    the End's crossing runs, including the one whose instruments were
    already shut (findings L4). A release that ends a review with no End
    is not a deadline, so nothing is written then."""
    if review_session.deadline is None:
        return
    # Once per crossing, whoever wrote it: before End closed sessions
    # (segment 14E) the close of the instruments wrote it and left the
    # session ready, so a legacy session reaching the already-shut branch
    # may hold it already; its count at the time stands (Codex on #3672).
    if _deadline_already_recorded(db, review_session):
        return
    from app.services import monitoring

    progress = monitoring.summary_counts(db, review_session)
    audit.write_event(
        db,
        event_type="session.deadline_reached",
        summary=(
            f"Deadline reached: {progress.submitted} of {progress.assigned} reviewers submitted"
        ),
        actor_user_id=None,
        session=review_session,
        payload=audit.counts(submitted=progress.submitted, assigned=progress.assigned),
        # Spelled as the instruments' close spells it (findings N7).
        context=_end_context(review_session),
        correlation_id=correlation_id,
    )


def observe_deadline(
    db: Session,
    review_session: ReviewSession,
    *,
    now: datetime | None = None,
    correlation_id: str | None = None,
) -> int:
    """Lazy close at the review's end. Idempotent.

    The end is End, or with no End, Release from (:func:`review_end`;
    segment 14E). Past it, this closes a ``ready`` session's instruments
    and the session (``ready → expired``, :func:`_expire_at_end`), once
    per crossing, also for a session whose instruments an earlier request
    already shut. Any other state closes nothing.

    Closes any instruments still ``accepting_responses`` once the review's
    end has passed and stamps ``deadline_closed_at``. Emits one
    ``instrument.closed`` per transition, ``reason=deadline`` (or
    ``release`` with no End).
    Returns the number of instruments closed by this call.

    ``correlation_id`` is the request-scoped UUID minted by the
    ``request_correlation_id`` dependency; threading it through here is
    the only way to trace which reviewer's GET (or operator's GET)
    tripped the close, since the close itself runs anonymously
    (``actor_user_id=None``).

    **Before the deadline it heals the other way.** Accepting is
    session-wide, so a ``ready`` session before its deadline has every
    instrument open. One left closed by the retired per-instrument Close
    would otherwise block every reviewer write with no control to reopen
    it, so it is reopened here, on the same requests that would have hit
    the gate (see :func:`_reopen_while_live`).
    """
    current = now or datetime.now(UTC)
    if not deadline_has_passed(review_session, now=current):
        _reopen_while_live(db, review_session, correlation_id=correlation_id)
        return 0
    # Only a ``ready`` session has a review to end. Closing another's
    # instruments would record a deadline with no ``ready → expired``
    # (findings 2026-11-20 corpus B2): one in setup has not opened, and an
    # expired or archived one was closed already. The clock's pass guards
    # the same way.
    if not is_ready(review_session):
        return 0

    def _open(*, fresh: bool = False) -> list[Instrument]:
        query = select(Instrument).where(
            Instrument.session_id == review_session.id,
            Instrument.accepting_responses.is_(True),
            Instrument.deadline_closed_at.is_(None),
        )
        if fresh:
            # After the lock (which flushed first): re-read rows loaded
            # earlier, which may be stale.
            query = query.execution_options(populate_existing=True)
        return list(db.execute(query).scalars())

    if not _open():
        # Nothing left to close: an End that passed before End closed
        # sessions (segment 14E), whose instruments a reviewer's request
        # already shut. The session still closes, once.
        if is_ready(review_session):
            session_guard.lock_session(db, review_session)
            if is_ready(review_session) and deadline_has_passed(review_session, now=current):
                # The crossing's record all the same (findings L4, author
                # 2026-11-06): every End that closes the session writes it.
                _write_deadline_reached(db, review_session, correlation_id=correlation_id)
                _expire_at_end(db, review_session, closed=0, correlation_id=correlation_id)
                db.flush()
            # Written or not, end the transaction and so the lock, which
            # would otherwise be held through this request's page render
            # (findings N5).
            db.commit()
        return 0
    # Lock and decide again before closing, so two requests tripping the
    # same deadline close each instrument (and audit it) once, and an End
    # cleared or moved later since this request loaded the row closes
    # nothing (findings Bc4). The async reviewer writes reach this through
    # the threadpool (their gate and their error re-render), so the wait
    # for a held lock stalls only this request.
    session_guard.lock_session(db, review_session)
    if not deadline_has_passed(review_session, now=current) or not is_ready(review_session):
        db.commit()  # Release the lock (findings N5).
        return 0
    instruments = _open(fresh=True)
    if not instruments:
        # A racer closed them first; it also closed the session.
        db.commit()  # Release the lock (findings N5).
        return 0

    closed = 0
    # Imported here, not at module level: the instruments package
    # imports this module.
    from app.services.instruments import _instrument_label

    # With no End, a release ended the review: named so, as on the
    # session's own event (segment 14E).
    by_end = review_session.deadline is not None
    for instrument in instruments:
        instrument.accepting_responses = False
        instrument.deadline_closed_at = current
        audit.write_event(
            db,
            event_type="instrument.closed",
            summary=(
                f"Instrument {_instrument_label(instrument)} closed "
                + ("(deadline)" if by_end else "(release started)")
            ),
            actor_user_id=None,
            session=review_session,
            refs={"instrument_id": instrument.id},
            reason="deadline" if by_end else "release",
            context=_end_context(review_session),
            correlation_id=correlation_id,
        )
        closed += 1
    _write_deadline_reached(db, review_session, correlation_id=correlation_id)
    _expire_at_end(db, review_session, closed=closed, correlation_id=correlation_id)
    db.flush()
    db.commit()
    return closed


# --------------------------------------------------------------------------- #
# Helpers used by edit-lock + ack flows
# --------------------------------------------------------------------------- #


def session_has_responses(db: Session, review_session: ReviewSession) -> bool:
    """True iff any Response row exists under any of this session's assignments."""
    row = db.execute(
        select(Response.id)
        .join(Assignment, Assignment.id == Response.assignment_id)
        .where(Assignment.session_id == review_session.id)
        .limit(1)
    ).first()
    return row is not None


def session_response_count(db: Session, review_session: ReviewSession) -> int:
    """How many ``Response`` rows sit under this session's assignments.

    ``session_has_responses`` answers the yes/no a gate needs;
    ``delete-all`` also has to *say* what it will destroy, and a count
    is what makes that sentence true rather than categorical
    (Segment 19I Item 3).
    """
    return int(
        db.execute(
            select(func.count())
            .select_from(Response)
            .join(Assignment, Assignment.id == Response.assignment_id)
            .where(Assignment.session_id == review_session.id)
        ).scalar_one()
    )


__all__ = [
    "SessionStatus",
    "ReadinessReport",
    "LifecycleError",
    "is_draft",
    "is_ready",
    "is_validated",
    "is_expired",
    "is_archived",
    "can_archive",
    "is_editable",
    "build_readiness_report",
    "mark_validated",
    "invalidate_if_validated",
    "invalidate_session",
    "activate_session",
    "expire_session",
    "revert_session_to_draft",
    "archive_session",
    "release_responses_now",
    "stop_responses_release",
    "unarchive_session",
    "session_accepts_responses",
    "observe_deadline",
    "session_has_responses",
    "session_response_count",
]
