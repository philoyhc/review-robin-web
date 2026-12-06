"""Bulk actions over status groups of reviewers (segment 20T,
`guide/segment_20T_invitations_bulk.md`).

The Invitations table card's Bulk actions block names reviewers by the
table's status groups; the route resolves those groups to reviewer ids
from every row (never one page's) and hands them here. Each action takes
the session lock once, re-reads each reviewer under it, applies the same
rule its one-reviewer form applies (20S's End, 20U's close) and writes
the same per-reviewer event, plus one batch event heading them.

**The selection is the groups at the click**, resolved by the route from
every row of the table. The page posts the count it showed; a reviewer
who left the ticked groups since (most often by submitting) is not acted
on, and the result says how many. **A later own End is never shortened**
by a bulk extension.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Invitation, Reviewer, ReviewSession, User
from app.services import audit, invitations, monitoring
from app.services import reviewer_end as one
from app.services.session_guard import lock_session

#: The four bulk actions, as the route's path names them.
EXTEND = "extend"
REMOVE = "remove"
CLOSE = "close"
OPEN = "open"
ACTIONS = (EXTEND, REMOVE, CLOSE, OPEN)


@dataclass(frozen=True)
class BulkResult:
    """What one bulk action did, for the result notice."""

    action: str
    #: Reviewers the page showed in the ticked groups.
    selected: int
    #: Reviewers acted on.
    done: int
    #: Shown on the page but no longer in the ticked groups at the click,
    #: most often because they submitted.
    left_groups: int = 0
    #: Left alone because there was nothing to do: an End already later
    #: (extend), no extension (remove), already closed (close) or not
    #: closed (open).
    unchanged: int = 0


#: A reviewer's progress pill, as the Invitations status group it puts
#: them in once their invitation has gone out, and *Submitted* whether or
#: not it has (`InvitationsRow.summary_state`, `_groups_now`).
_PILL_GROUP = {"not started": "not_started", "in progress": "in_progress", "submitted": "submitted"}


def _groups_now(db: Session, review_session: ReviewSession) -> dict[int, str | None]:
    """Each reviewer's status group under the lock, by the table's own rule
    (`InvitationsRow.summary_state`): *Submitted* wins, then *Not yet
    invited* (`invitations.is_invited`), then progress.

    The invitations are read again with ``populate_existing``: the route
    loaded them before the lock, and a regenerate since then (back to
    ``pending``) must count (Codex on #4401)."""
    db.execute(
        select(Invitation)
        .where(Invitation.session_id == review_session.id)
        .execution_options(populate_existing=True)
    ).scalars().all()
    outbox = invitations.latest_invitation_outbox_by_reviewer(db, review_session.id)
    out: dict[int, str | None] = {}
    for row in monitoring.per_reviewer_progress(db, review_session):
        group = _PILL_GROUP.get(row.pill_state)
        status = invitations.invitation_email_status(row.invitation, outbox.get(row.reviewer.id))
        reached = invitations.was_reached(row.invitation, row.pill_state)
        if group != "submitted" and not invitations.is_invited(status, reached=reached):
            group = "not_sent"
        out[row.reviewer.id] = group
    return out


def _reviewers(db: Session, review_session: ReviewSession, ids: Sequence[int]) -> list[Reviewer]:
    if not ids:
        return []
    return list(
        db.execute(
            select(Reviewer)
            .where(Reviewer.session_id == review_session.id, Reviewer.id.in_(ids))
            .order_by(Reviewer.id)
            .execution_options(populate_existing=True)
        ).scalars()
    )


def _batch_event(
    db: Session,
    *,
    review_session: ReviewSession,
    user: User,
    event_type: str,
    result: BulkResult,
    groups: Sequence[str],
    correlation_id: str | None,
) -> None:
    audit.write_event(
        db,
        event_type=event_type,
        summary=f"Bulk {result.action}: {result.done} of {result.selected} reviewers",
        actor_user_id=user.id,
        session=review_session,
        payload=audit.counts(
            selected=result.selected,
            done=result.done,
            left_groups=result.left_groups,
            unchanged=result.unchanged,
        ),
        context={"groups": ",".join(groups)},
        correlation_id=correlation_id,
    )


def _phase_refusal(action: str, review_session: ReviewSession, now: datetime) -> str | None:
    if action in (EXTEND, REMOVE):
        return one.end_phase_refusal(review_session, now=now)
    if action in (CLOSE, OPEN):
        return one.NOT_OPEN if one.close_open_refusal(review_session, now=now) else None
    return one.INVALID


def apply(
    db: Session,
    *,
    action: str,
    review_session: ReviewSession,
    members: Mapping[int, str],
    groups: Sequence[str],
    seen: int,
    user: User,
    end_at: datetime | None = None,
    now: datetime | None = None,
    correlation_id: str | None = None,
) -> BulkResult:
    """Run one bulk ``action`` over ``members`` (reviewer id to the
    ticked group they were in at the click); commits. ``seen`` is the
    count the page showed for those groups.

    Under the lock, a reviewer's progress is read again: one whose
    progress has moved them into an unticked group since the click (most
    often by submitting) is left alone and counted (Codex on #4399). The
    group is the table's own (`_groups_now`), read afresh, so the group
    they were in at the click decides nothing.

    Raises :class:`reviewer_end.ReviewerEndRefused`, before anything is
    written, when nothing is ticked, the phase refuses, or (extend) the
    End does."""
    current = now or datetime.now(UTC)
    if not groups:
        raise one.ReviewerEndRefused(one.NO_SELECTION)
    lock_session(db, review_session)
    code = _phase_refusal(action, review_session, current)
    if code is None and action == EXTEND:
        code = one.INVALID if end_at is None else one.check_end(review_session, end_at, now=current)
    if code is not None:
        db.rollback()
        raise one.ReviewerEndRefused(code)

    now_in = _groups_now(db, review_session)
    done = unchanged = moved = 0
    for reviewer in _reviewers(db, review_session, list(members)):
        if now_in.get(reviewer.id) not in groups:
            moved += 1
            continue
        if _apply_one(
            db,
            action=action,
            review_session=review_session,
            reviewer=reviewer,
            user=user,
            end_at=end_at,
            now=current,
            correlation_id=correlation_id,
        ):
            done += 1
        else:
            unchanged += 1
    resolved = len(members)
    result = BulkResult(
        action=action,
        selected=max(seen, resolved),
        done=done,
        left_groups=max(seen - resolved, 0) + moved,
        unchanged=unchanged,
    )
    _batch_event(
        db,
        review_session=review_session,
        user=user,
        event_type={
            EXTEND: "reviewers.end_extended",
            REMOVE: "reviewers.end_cleared",
            CLOSE: "reviewers.closed_early",
            OPEN: "reviewers.reopened",
        }[action],
        result=result,
        groups=groups,
        correlation_id=correlation_id,
    )
    db.commit()
    return result


def _apply_one(
    db: Session,
    *,
    action: str,
    review_session: ReviewSession,
    reviewer: Reviewer,
    user: User,
    end_at: datetime | None,
    now: datetime,
    correlation_id: str | None,
) -> bool:
    """One reviewer's share, under the caller's lock, through the same
    helpers the one-reviewer card uses; whether anything changed."""
    if action == EXTEND:
        new_end = one.as_utc(end_at)
        own = one.as_utc(reviewer.end_at)
        if new_end is None or (own is not None and own >= new_end):
            return False  # never shorten a later own End
        one.extend_locked(
            db,
            review_session=review_session,
            reviewer=reviewer,
            end_at=new_end,
            user=user,
            correlation_id=correlation_id,
        )
        return True
    if action == REMOVE:
        if reviewer.end_at is None:
            return False
        one.clear_locked(
            db,
            review_session=review_session,
            reviewer=reviewer,
            user=user,
            correlation_id=correlation_id,
        )
        return True
    if action == CLOSE:
        if reviewer.closed_early_at is not None:
            return False
        one.close_locked(
            db,
            review_session=review_session,
            reviewer=reviewer,
            user=user,
            now=now,
            correlation_id=correlation_id,
        )
        return True
    if reviewer.closed_early_at is None:  # OPEN
        return False
    one.reopen(
        db,
        review_session=review_session,
        reviewer=reviewer,
        user=user,
        reason="open_now",
        correlation_id=correlation_id,
    )
    return True
