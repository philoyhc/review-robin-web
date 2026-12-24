"""Invitation generation, token handling, and dev-mode email outbox.

Segment 9.2 ships per-reviewer invitation tokens that route through the
existing Easy Auth sign-in. Tokens are hashed with sha256 in the DB; the
raw token is shown to the operator at outbox-write time and stored in
the outbox row body for re-copy. No transport sends yet: outbox rows stay
``queued`` and are visible on a per-session operator page.
"""

from __future__ import annotations

import hashlib
import re
import secrets
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import or_, select, update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.db.models import (
    Assignment,
    EmailOutbox,
    Invitation,
    Response,
    Reviewer,
    ReviewSession,
    User,
)
from app.logging_config import get_logger
from app.services import audit, directory_accounts, email_send, email_templates, linked_apps
from app.services import session_lifecycle as lifecycle
from app.services.session_guard import lock_session

log = get_logger(__name__)


INVITATION_KIND = "invitation"
#: The ``correlation_id`` prefixes of the outbox rows the scheduled passes
#: queue, which only the clock's dispatch sends (14G Item 2): the invite
#: pass's marker, and the reminder pass's per-reviewer dedupe key.
SCHEDULED_INVITE_PREFIX = "scheduled-invite:"
SCHEDULED_REMINDER_PREFIX = "scheduled-reminder:"
#: The reminder pass's key before 14G Item 2: rows carrying it were queued
#: by earlier page-view passes and are backlog, never sent by the clock,
#: but still read as "already reminded" (Codex on #4408).
LEGACY_REMINDER_PREFIX = "reminder:"


def reviewer_still_eligible(db: Session, session_id: int, reviewer_id: int) -> bool:
    """Whether a reviewer is still one an invitation goes to: active, with
    an included assignment (`_assigned_active_reviewer_ids`'s test)."""
    return reviewer_id in _assigned_active_reviewer_ids(db, session_id)


def latest_invitation_outbox_by_reviewer(db: Session, session_id: int) -> dict[int, EmailOutbox]:
    """One latest ``kind="invitation"`` outbox row per reviewer (by
    created_at, then id, descending). Feeds the Invitations table's Email
    Status column and the bulk actions' re-read (segment 20T)."""
    rows = db.execute(
        select(EmailOutbox)
        .where(
            EmailOutbox.session_id == session_id,
            EmailOutbox.kind == INVITATION_KIND,
            EmailOutbox.reviewer_id.is_not(None),
        )
        .order_by(EmailOutbox.created_at.desc(), EmailOutbox.id.desc())
        # Fresh statuses even when the rows are already loaded: the bulk
        # actions re-read under the session lock (Codex on #4401).
        .execution_options(populate_existing=True)
    ).scalars()
    out: dict[int, EmailOutbox] = {}
    for row in rows:
        rid = row.reviewer_id
        if rid is not None and rid not in out:
            out[rid] = row
    return out


def is_invited(email_status: str, *, reached: bool) -> bool:
    """Whether a reviewer counts as invited for the Invitations status
    groups, from their invitation email's status
    (`invitation_email_status`).

    ``not sent`` is never invited, whatever the reviewer has done
    (author, 2026-12-05). ``failed`` is not invited unless the reviewer
    was ``reached`` anyway, by opening the invitation or starting, so a
    failed *resend* doesn't demote them (author, 2026-12-06). ``queued``,
    ``sending`` and ``sent`` are invited."""
    if email_status == "not sent":
        return False
    if email_status == "failed":
        return reached
    return True


def was_reached(invitation: Invitation | None, progress_state: str) -> bool:
    """Whether a reviewer has shown the invitation reached them: they
    opened it, or their progress is past ``not started``."""
    opened = invitation is not None and invitation.opened_at is not None
    return opened or progress_state != "not started"


def invitation_email_status(invitation: Invitation | None, outbox_row: EmailOutbox | None) -> str:
    """The invitation email's status as the Invitations table shows it:
    the latest outbox row's status, or ``"not sent"``.

    A regenerate resets the invitation to ``pending`` and clears its
    ``sent_at`` but leaves the old token's outbox row, so the invitation's
    own state gates what the outbox says (findings O2), the same split the
    reviewer detail's Invitation card makes."""
    if outbox_row is None or invitation is None or invitation.status == "pending":
        return "not sent"
    return outbox_row.status


# ``email_outbox.subject`` is ``String(255)``; Postgres refuses a longer
# value, and a long session name can push a rendered subject past it,
# so every outbox writer cuts the subject to fit.
_SUBJECT_MAX = 255


def detach_outbox(
    db: Session,
    *,
    session_id: int,
    reviewer_ids: Sequence[int] | None = None,
    reviewers_deleted: bool,
) -> None:
    """Unlink ``email_outbox`` rows from the invitations — and, when
    ``reviewers_deleted``, the reviewers — about to be deleted.

    ``email_outbox`` carries FKs onto both ``reviewers`` and
    ``invitations`` (`email_outbox.py`) with no ``ON DELETE`` and no
    cascade from either parent, so a delete reaching either is rejected
    by the database while an outbox row still points at it. Deleting a
    reviewer cascades ``Reviewer.invitations`` (``delete-orphan``), so
    the roster paths trip the invitation FK, not the reviewer one.

    **Unlink, never delete.** The outbox is the email audit log and each
    row is self-contained — ``to_email``, ``subject``, ``body``,
    ``sent_at``, ``backend_message_id`` and ``delivered_at`` are
    denormalised onto it — so nothing about a sent email depends on the
    reviewer row surviving. ``reviewer_id IS NULL`` with ``sent_at IS
    NOT NULL`` is what "sent, recipient since removed" looks like;
    ``status`` is *not* overloaded to say it, because it means delivery
    state and its vocabulary is the closed ``EMAIL_OUTBOX_STATUSES``,
    pinned by ``tests/integration/test_email_outbox_schema.py``.

    ``reviewer_ids=None`` means the whole session. The two columns are
    cleared by separate statements so that each targets exactly the rows
    whose parent is going, rather than nulling a live link on a row that
    merely shares an invitation.

    This is the single place that knows about the FK cycle. It used to
    be open-coded in ``session_purge`` alone, which is why the four
    roster-delete paths did not have it (19O.3).
    """
    if reviewer_ids is not None and not reviewer_ids:
        return

    scope = [EmailOutbox.session_id == session_id]

    doomed_invitations = select(Invitation.id).where(Invitation.session_id == session_id)
    if reviewer_ids is not None:
        doomed_invitations = doomed_invitations.where(Invitation.reviewer_id.in_(reviewer_ids))
    db.execute(
        update(EmailOutbox)
        .where(*scope, EmailOutbox.invitation_id.in_(doomed_invitations))
        .values(invitation_id=None)
        .execution_options(synchronize_session=False)
    )

    if reviewers_deleted:
        stmt = update(EmailOutbox).where(*scope)
        if reviewer_ids is not None:
            stmt = stmt.where(EmailOutbox.reviewer_id.in_(reviewer_ids))
        else:
            stmt = stmt.where(EmailOutbox.reviewer_id.is_not(None))
        db.execute(stmt.values(reviewer_id=None).execution_options(synchronize_session=False))


def hash_token(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _new_token() -> tuple[str, str]:
    raw = secrets.token_urlsafe(32)
    return raw, hash_token(raw)


# Subject + body rendering retired in Segment 11E PR 1; ``send_invitation``
# / ``send_reminder`` call ``email_templates.render_invitation`` /
# ``render_reminder`` instead, which pick up per-session overrides from
# ``ReviewSession.email_template_overrides`` and merge in the canonical
# five-tag merge field set (reviewer name, session name, deadline, help
# contact, invite URL).


# --------------------------------------------------------------------------- #
# Generation
# --------------------------------------------------------------------------- #


@dataclass
class GenerateResult:
    created_count: int
    invitation_ids: list[int]


def _assigned_active_reviewer_ids(db: Session, session_id: int) -> list[int]:
    rows = db.execute(
        select(Reviewer.id)
        .join(Assignment, Assignment.reviewer_id == Reviewer.id)
        .where(
            Assignment.session_id == session_id,
            Assignment.include.is_(True),
            Reviewer.status == "active",
        )
        .distinct()
    ).scalars()
    return list(rows)


def generate_invitations(
    db: Session,
    *,
    review_session: ReviewSession,
    user: User,
    correlation_id: str | None = None,
) -> GenerateResult:
    """Idempotently create one Invitation per assigned active reviewer.

    Reviewers without at least one ``include=true`` assignment are skipped.
    Reviewers who already have an Invitation row in this session are left
    untouched (token + state preserved).
    """
    candidate_ids = set(_assigned_active_reviewer_ids(db, review_session.id))
    existing_ids = set(
        db.execute(
            select(Invitation.reviewer_id).where(Invitation.session_id == review_session.id)
        ).scalars()
    )
    to_create = candidate_ids - existing_ids

    new_ids: list[int] = []
    for reviewer_id in sorted(to_create):
        _, token_hash = _new_token()
        invitation = Invitation(
            session_id=review_session.id,
            reviewer_id=reviewer_id,
            token_hash=token_hash,
            status="pending",
        )
        db.add(invitation)
        db.flush()
        new_ids.append(invitation.id)

    if new_ids:
        audit.write_event(
            db,
            event_type="invitations.generated",
            summary=(f"Generated {len(new_ids)} invitation{'' if len(new_ids) == 1 else 's'}"),
            actor_user_id=user.id,
            session=review_session,
            payload=audit.set_changes(
                added=[
                    {"invitation_id": iid, "reviewer_id": rid}
                    for iid, rid in zip(new_ids, sorted(to_create))
                ]
            ),
            correlation_id=correlation_id,
        )
    db.commit()
    return GenerateResult(created_count=len(new_ids), invitation_ids=new_ids)


# --------------------------------------------------------------------------- #
# Regenerate
# --------------------------------------------------------------------------- #


SUPERSEDED_MESSAGE = "Not sent: the invitation's link was regenerated first."
#: A queued row whose link a later send rotated (14G Item 1).
REPLACED_MESSAGE = "Not sent: a later send replaced the invitation's link."


def _supersede_queued(
    db: Session, invitation_ids: list[int], message: str = SUPERSEDED_MESSAGE
) -> None:
    """Fail the still-queued rows carrying these invitations' old links,
    so a send already queued cannot go out with a dead link: its claim
    finds nothing to claim (14F rung 3a, Codex)."""
    if not invitation_ids:
        return
    db.execute(
        update(EmailOutbox)
        .where(EmailOutbox.invitation_id.in_(invitation_ids), EmailOutbox.status == "queued")
        .values(status="failed", error_message=message)
        .execution_options(synchronize_session=False)
    )


def awaiting_dispatch_invitation_ids(db: Session, session_id: int) -> set[int]:
    """The session's invitations with an invitation email still queued:
    a scheduled send recorded but not yet sent (14G Item 1), which a
    later scheduled entry must not queue again."""
    # ``sending`` too: a row the clock has claimed may already be in the
    # reviewer's inbox, or stranded there mid-send (diff-reviewer on 14G
    # Item 2); queuing again would rotate its link.
    awaiting = {
        iid
        for iid in db.execute(
            select(EmailOutbox.invitation_id).where(
                EmailOutbox.session_id == session_id,
                EmailOutbox.kind == INVITATION_KIND,
                EmailOutbox.status.in_(("queued", "sending")),
                EmailOutbox.invitation_id.is_not(None),
            )
        ).scalars()
        if iid is not None
    }
    # And a scheduled row already sent whose stamp has not landed yet: the
    # invitation still reads ``pending`` but holds the delivered link, so a
    # later entry must not rotate it before the clock stamps it (Codex on
    # #4408).
    delivered = db.execute(
        select(EmailOutbox, Invitation)
        .join(Invitation, Invitation.id == EmailOutbox.invitation_id)
        .where(
            EmailOutbox.session_id == session_id,
            EmailOutbox.kind == INVITATION_KIND,
            EmailOutbox.status == "sent",
            or_(
                EmailOutbox.correlation_id.startswith(SCHEDULED_INVITE_PREFIX),
                EmailOutbox.correlation_id.startswith(SCHEDULED_REMINDER_PREFIX),
            ),
            Invitation.status == "pending",
        )
    ).all()
    awaiting.update(
        invitation.id
        for row, invitation in delivered
        if row_token_hash(row) == invitation.token_hash
    )
    return awaiting


@dataclass
class RegenerateResult:
    raw_token: str


def regenerate_token(
    db: Session,
    *,
    invitation: Invitation,
    user: User,
    correlation_id: str | None = None,
) -> RegenerateResult:
    """Rotate the token, reset the invitation to ``pending`` and clear
    its sent, opened and last-reminder stamps.

    Refuses unless the session is ``validated`` or ``ready`` (14F
    follow-up 1: it may be re-issued ahead of opening), decided under the
    session lock (findings Bc5)."""
    lifecycle.require_validated_or_ready(db, invitation.session)
    raw, token_hash = _new_token()
    invitation.token_hash = token_hash
    invitation.status = "pending"
    invitation.sent_at = None
    invitation.opened_at = None
    # A reminder sent on the old token reminded no one of this one
    # (author, 2026-09-18).
    invitation.last_reminder_at = None
    _supersede_queued(db, [invitation.id])
    db.flush()
    audit.write_event(
        db,
        event_type="invitation.regenerated",
        summary=f"Regenerated invitation #{invitation.id}",
        actor_user_id=user.id,
        session=invitation.session,
        refs={
            "invitation_id": invitation.id,
            "reviewer_id": invitation.reviewer_id,
        },
        correlation_id=correlation_id,
    )
    db.commit()
    return RegenerateResult(raw_token=raw)


@dataclass
class RegenerateAllResult:
    regenerated_count: int
    invitation_ids: list[int]


def regenerate_all_tokens(
    db: Session,
    *,
    review_session: ReviewSession,
    user: User,
    correlation_id: str | None = None,
) -> RegenerateAllResult:
    """Rotate tokens on every invitation in the session.

    Each invitation gets a fresh token; status flips to ``pending``
    and ``sent_at`` / ``opened_at`` / ``last_reminder_at`` clear. The previous URLs become
    stale uniformly. Emits a single batch ``invitations.regenerated``
    audit event when at least one invitation was rotated. No-op when
    the session has no invitations yet. Refuses unless the session is
    ``validated`` or ``ready``, decided under the session lock (findings
    Bc5)."""
    lifecycle.require_validated_or_ready(db, review_session)
    rows = list(
        db.execute(select(Invitation).where(Invitation.session_id == review_session.id)).scalars()
    )
    rotated_ids: list[int] = []
    rotated_reviewer_ids: list[int] = []
    for invitation in rows:
        _, token_hash = _new_token()
        invitation.token_hash = token_hash
        invitation.status = "pending"
        invitation.sent_at = None
        invitation.opened_at = None
        invitation.last_reminder_at = None
        rotated_ids.append(invitation.id)
        rotated_reviewer_ids.append(invitation.reviewer_id)
    if rotated_ids:
        _supersede_queued(db, rotated_ids)
        db.flush()
        audit.write_event(
            db,
            event_type="invitations.regenerated",
            summary=(
                f"Regenerated {len(rotated_ids)} invitation{'' if len(rotated_ids) == 1 else 's'}"
            ),
            actor_user_id=user.id,
            session=review_session,
            payload=audit.set_changes(
                updated=[
                    {"invitation_id": iid, "reviewer_id": rid}
                    for iid, rid in zip(rotated_ids, rotated_reviewer_ids)
                ]
            ),
            correlation_id=correlation_id,
        )
        db.commit()
    return RegenerateAllResult(
        regenerated_count=len(rotated_ids),
        invitation_ids=rotated_ids,
    )


# --------------------------------------------------------------------------- #
# Send (record the send, queue the outbox row)
# --------------------------------------------------------------------------- #


@dataclass(frozen=True)
class InvitationStamps:
    """What a per-row Send or Remind stamps on an invitation, taken just
    before it does, so a send the transport refuses can be put back
    (findings M1, 2026-11-06)."""

    status: str
    sent_at: datetime | None
    opened_at: datetime | None
    last_reminder_at: datetime | None

    @classmethod
    def of(cls, invitation: Invitation) -> InvitationStamps:
        return cls(
            status=invitation.status,
            sent_at=invitation.sent_at,
            opened_at=invitation.opened_at,
            last_reminder_at=invitation.last_reminder_at,
        )


class InvitationAlreadySent(Exception):
    """A per-row Send for an invitation no longer ``pending``: a second
    click, or a stale tab (findings L1, 2026-11-06)."""


@dataclass
class SendResult:
    outbox_id: int
    raw_token: str
    #: The invitation's stamps before and after this send; set by the
    #: per-row paths, for :func:`restore_after_failed_send`.
    before: InvitationStamps | None = None
    stamped: InvitationStamps | None = None


def send_invitation(
    db: Session,
    *,
    invitation: Invitation,
    review_session: ReviewSession,
    reviewer: Reviewer,
    user: User | None,
    build_invite_url: Callable[[str], str],
    correlation_id: str | None = None,
    trigger: str = "operator",
    outbox_correlation_id: str | None = None,
    commit: bool = True,
    stamp_sent: bool = True,
) -> SendResult:
    """Mint a fresh token, write an outbox row, flip invitation to ``sent``.

    ``stamp_sent=False`` is the scheduled pass's (14G Item 1, findings
    N10): it queues the row and records ``invitation.queued``, leaving
    the invitation ``pending``, so no invitation reads sent before an
    email has gone. Nothing stamps it from the row yet: 14G Item 2's
    dispatch of a scheduled row stamps the invitation it sent. Either way the
    invitation's other still-queued rows carry the link this send
    rotates, so they fail as replaced rather than go out dead.

    The DB only ever stores the sha256 hash, so each send rotates the token
    and the previous URL (if any) becomes stale. The raw token is preserved
    in the outbox row body so the operator can re-copy the link.

    ``build_invite_url`` takes a raw token and returns the absolute invite
    URL. Routes pass ``request.url_for`` closed over the route name; a
    background worker (Segment 15 #34) passes a deployment-base-URL closure.

    ``user`` is the operator who clicked Send (or ``None`` for the 18G
    scheduled-invite trigger — the audit row's ``actor_user_id`` is
    ``None`` in that case, matching the ``observe_deadline`` /
    scheduled-activation convention). ``trigger`` flows into
    ``context.trigger`` on the ``invitation.sent`` audit event.

    ``outbox_correlation_id`` is the outbox row's own idempotency key
    (``EmailOutbox.correlation_id``), written with the row so it
    commits with it; ``correlation_id`` is the request's, for the
    audit event. ``commit=False`` leaves everything flushed for the
    caller's commit: the scheduled-invite pass sends and records an
    entry in one transaction (findings Bc3).
    """
    raw_token, token_hash = _new_token()
    invitation.token_hash = token_hash
    _supersede_queued(db, [invitation.id], REPLACED_MESSAGE)

    invite_url = build_invite_url(raw_token)
    subject, body = email_templates.render_invitation(review_session, reviewer, invite_url)
    cc_emails, bcc_emails = email_templates.cc_bcc_for(review_session, INVITATION_KIND)

    outbox = EmailOutbox(
        session_id=review_session.id,
        reviewer_id=reviewer.id,
        invitation_id=invitation.id,
        kind=INVITATION_KIND,
        to_email=directory_accounts.recipient(reviewer),
        cc_emails=cc_emails,
        bcc_emails=bcc_emails,
        subject=subject[:_SUBJECT_MAX],
        body=body,
        status="queued",
        correlation_id=outbox_correlation_id,
    )
    db.add(outbox)
    db.flush()

    # The row stays ``queued`` until a transport sends it and stamps
    # ``sent`` or ``failed`` (`guide/archive/email_and_scheduling.md`,
    # recommendation 1, settled 2026-11-02). The invitation records that the operator sent
    # it: ``sent`` here means the send was recorded, not delivered.
    if stamp_sent:
        now = datetime.now(UTC)
        invitation.status = "sent"
        invitation.sent_at = now
        invitation.opened_at = None
    db.flush()

    audit.write_event(
        db,
        event_type="invitation.sent" if stamp_sent else "invitation.queued",
        summary=(
            f"Sent invitation #{invitation.id} to {reviewer.email}"
            if stamp_sent
            else f"Queued invitation #{invitation.id} to {reviewer.email}"
        ),
        actor_user_id=user.id if user is not None else None,
        session=review_session,
        refs={
            "invitation_id": invitation.id,
            "reviewer_id": reviewer.id,
            "outbox_id": outbox.id,
        },
        context={"trigger": trigger},
        correlation_id=correlation_id,
    )
    if commit:
        db.commit()
    return SendResult(outbox_id=outbox.id, raw_token=raw_token)


def send_all_invitations(
    db: Session,
    *,
    review_session: ReviewSession,
    user: User,
    build_invite_url: Callable[[str], str],
    correlation_id: str | None = None,
) -> int:
    """The bulk Send: every sendable invitation, in one commit.

    Refuses unless the session is ``validated`` or ``ready``, decided
    under the session lock, and lists the sendable rows after the lock,
    so the lock holds from the gate to the one commit (findings Bc5).
    Returns the count sent."""
    lifecycle.require_validated_or_ready(db, review_session)
    rows = list_sendable_invitations(db, review_session.id)
    for row in rows:
        send_invitation(
            db,
            invitation=row.invitation,
            review_session=review_session,
            reviewer=row.reviewer,
            user=user,
            build_invite_url=build_invite_url,
            correlation_id=correlation_id,
            commit=False,
        )
    db.commit()
    return len(rows)


def send_one_invitation(
    db: Session,
    *,
    invitation: Invitation,
    review_session: ReviewSession,
    reviewer: Reviewer,
    user: User,
    build_invite_url: Callable[[str], str],
    correlation_id: str | None = None,
) -> SendResult:
    """The per-row Send: :func:`send_invitation`, refused unless the
    session is ``validated`` or ``ready`` (14F follow-up 1: an invitation
    may go out ahead of opening), decided under the session lock
    (findings Bc5).

    Raises :class:`InvitationAlreadySent` unless the invitation, re-read
    under that lock, is still ``pending`` (findings L1): each Send mints
    a new token, so a double click used to email twice, the first link
    already dead. A sent invitation is emailed again by Send reminder,
    which reuses its link."""
    lifecycle.require_validated_or_ready(db, review_session)
    db.refresh(invitation)
    if invitation.status != "pending":
        db.rollback()
        raise InvitationAlreadySent()
    before = InvitationStamps.of(invitation)
    result = send_invitation(
        db,
        invitation=invitation,
        review_session=review_session,
        reviewer=reviewer,
        user=user,
        build_invite_url=build_invite_url,
        correlation_id=correlation_id,
    )
    result.before, result.stamped = before, InvitationStamps.of(invitation)
    return result


def restore_after_failed_send(
    db: Session,
    *,
    review_session: ReviewSession,
    outbox_id: int,
    before: InvitationStamps,
    stamped: InvitationStamps,
    user: User,
    correlation_id: str | None = None,
) -> bool:
    """Put back what a per-row Send or Remind stamped on an invitation
    once the transport has refused it (findings M1, 2026-11-06).

    The stamps are written, and committed, before the send, so the
    session lock is not held across a Graph call. A refused send used to
    leave the row reading ``sent``, its Send gone; restored, the row
    offers the same action again. The outbox row stays ``failed`` and
    ``email.send_failed`` stays in the log; ``invitation.send_reverted``
    records the restore.

    A compare-and-set under the session lock, field by field: a stamp
    goes back to ``before`` only if the send changed it and it still
    holds what the send wrote (``stamped``). Whatever acted since keeps
    what it wrote — an open of the link, a Regenerate, a newer email.
    Returns whether anything was restored."""
    lock_session(db, review_session)
    row = db.get(EmailOutbox, outbox_id)
    invitation = (
        db.get(Invitation, row.invitation_id)
        if row is not None and row.status == "failed" and row.invitation_id is not None
        else None
    )
    newer = (
        db.execute(
            select(EmailOutbox.id).where(
                EmailOutbox.invitation_id == invitation.id, EmailOutbox.id > outbox_id
            )
        ).first()
        if invitation is not None
        else None
    )
    if invitation is None or newer is not None:
        db.commit()
        return False
    db.refresh(invitation)
    restored: dict[str, list[str | None]] = {}
    for field in ("status", "sent_at", "opened_at", "last_reminder_at"):
        was, wrote = getattr(before, field), getattr(stamped, field)
        current = getattr(invitation, field)
        if _same_stamp(was, wrote) or not _same_stamp(current, wrote):
            continue
        setattr(invitation, field, was)
        restored[field] = [_stamp_text(current), _stamp_text(was)]
    if restored:
        db.flush()
        audit.write_event(
            db,
            event_type="invitation.send_reverted",
            summary=f"Invitation #{invitation.id}: the send was refused, its stamps restored",
            actor_user_id=user.id,
            session=review_session,
            refs={
                "invitation_id": invitation.id,
                "reviewer_id": invitation.reviewer_id,
                "outbox_id": outbox_id,
            },
            payload=audit.changes(dict(restored)),
            correlation_id=correlation_id,
        )
    db.commit()
    return bool(restored)


def _stamp_text(value: object) -> str | None:
    """A stamp as the audit row carries it: ISO 8601 for a datetime."""
    if value is None:
        return None
    return value.isoformat() if isinstance(value, datetime) else str(value)


def _same_stamp(a: object, b: object) -> bool:
    """Two stamps equal as values, a naive datetime read back from SQLite
    taken as UTC."""
    if isinstance(a, datetime) and isinstance(b, datetime):
        a = a if a.tzinfo is not None else a.replace(tzinfo=UTC)
        b = b if b.tzinfo is not None else b.replace(tzinfo=UTC)
    return a == b


# --------------------------------------------------------------------------- #
# Token follow
# --------------------------------------------------------------------------- #


def lookup_invitation_by_token(
    db: Session, raw_token: str
) -> tuple[Invitation, ReviewSession, Reviewer] | None:
    """The invitation a raw token names, or None.

    Only an **active** reviewer's invitation resolves. An inactive
    reviewer is treated as if they were not a reviewer at all (author's
    ruling, 2026-10-02), so their token answers as an unknown one —
    the landing's 404, the same answer ``require_reviewer_in_session``
    gives a signed-in non-reviewer — for whoever follows it, and the
    landing never reaches ``record_open``. An **archived** session's
    tokens answer the same way: once archived a session is off limits
    to every participant (author's ruling 2026-10-16).
    """
    token_hash = hash_token(raw_token)
    row = db.execute(
        select(Invitation, ReviewSession, Reviewer)
        .join(ReviewSession, ReviewSession.id == Invitation.session_id)
        .join(Reviewer, Reviewer.id == Invitation.reviewer_id)
        .where(
            Invitation.token_hash == token_hash,
            Reviewer.status == "active",
            ReviewSession.status != lifecycle.SessionStatus.archived.value,
        )
    ).first()
    if row is None:
        return None
    return row[0], row[1], row[2]


def record_open(
    db: Session,
    *,
    invitation: Invitation,
    user: User,
    correlation_id: str | None = None,
) -> bool:
    """Stamp ``opened_at`` on the first valid token follow.

    Returns True iff this call was the first open. Subsequent calls are
    no-ops and return False (idempotent).

    Decided under the session lock, which every other writer of an
    invitation's stamps takes too, so a restore after a refused send
    (:func:`restore_after_failed_send`) cannot interleave with an open
    and undo it (Codex on #3664).
    """
    lock_session(db, invitation.session)
    db.refresh(invitation)
    if invitation.opened_at is not None:
        db.commit()
        return False
    invitation.opened_at = datetime.now(UTC)
    invitation.status = "opened"
    db.flush()
    audit.write_event(
        db,
        event_type="invitation.opened",
        summary=f"Invitation #{invitation.id} opened",
        actor_user_id=user.id,
        session=invitation.session,
        refs={
            "invitation_id": invitation.id,
            "reviewer_id": invitation.reviewer_id,
        },
        correlation_id=correlation_id,
    )
    db.commit()
    return True


# --------------------------------------------------------------------------- #
# Helpers for the operator surface
# --------------------------------------------------------------------------- #


@dataclass
class InvitationRow:
    invitation: Invitation
    reviewer: Reviewer


def list_invitations_for_session(db: Session, session_id: int) -> list[InvitationRow]:
    rows = db.execute(
        select(Invitation, Reviewer)
        .join(Reviewer, Reviewer.id == Invitation.reviewer_id)
        .where(Invitation.session_id == session_id)
        .order_by(Reviewer.email)
    ).all()
    return [InvitationRow(invitation=r[0], reviewer=r[1]) for r in rows]


def is_reviewer_eligible_for_invitation(db: Session, *, session_id: int, reviewer_id: int) -> bool:
    """Would a Prepare enrol this reviewer for an invitation?

    The single-reviewer form of the rule `list_sendable_invitations`
    applies in bulk, for the per-row **Send**. It lives here rather
    than in the route because deciding who may be invited is an
    invitation policy, not request parsing — and because a predicate
    the route owns is a predicate the next send path can quietly
    disagree with, which is the defect 19Q Item 2 rung 1 exists to fix.

    Reuses `_assigned_active_reviewer_ids` rather than asking the same
    question in new SQL: one definition of "assigned and active", so
    a caller cannot be subtly out of step with the bulk paths.
    """
    return reviewer_id in _assigned_active_reviewer_ids(db, session_id)


def list_sendable_invitations(db: Session, session_id: int) -> list[InvitationRow]:
    """Pending invitations whose reviewer is still eligible to receive one.

    **The send set, as distinct from the listing.**
    ``list_invitations_for_session`` returns every row, which is right
    for a page that must keep showing a *sent* invitation to a reviewer
    who has since left the roster — that URL is live in their inbox. It
    is wrong for a send, and both send paths used it (or their own copy
    of its query) until 19Q Item 2 rung 1.

    Eligibility is `_assigned_active_reviewer_ids`, the same predicate
    `generate_invitations` enrols on, so a row is sendable exactly when
    that reviewer is one `generate_invitations` would enrol today.
    (Not the same as "a row a fresh run would create" — it skips
    reviewers who already have one, so on a generated session it
    creates nothing while the send set is non-empty. The shared thing
    is the **test**, not the set.)

    Deliberately *not* a third spelling of "assigned and active":
    `monitoring._assigned_active_reviewers` is already a second, which
    is how the Manage Invitations table and the Send all button came
    to disagree about who is in the session.

    Rows are filtered, never deleted. A reviewer reactivated later finds
    their invitation still ``pending`` with its token intact.
    """
    eligible = sorted(_assigned_active_reviewer_ids(db, session_id))
    if not eligible:
        return []
    rows = db.execute(
        select(Invitation, Reviewer)
        .join(Reviewer, Reviewer.id == Invitation.reviewer_id)
        .where(
            Invitation.session_id == session_id,
            Invitation.status == "pending",
            Invitation.reviewer_id.in_(eligible),
            # Segment 20U: not one an operator closed with *Close now*.
            Reviewer.closed_early_at.is_(None),
        )
        .order_by(Reviewer.email)
    ).all()
    return [InvitationRow(invitation=r[0], reviewer=r[1]) for r in rows]


def list_outbox_for_session(db: Session, session_id: int) -> list[EmailOutbox]:
    return list(
        db.execute(
            select(EmailOutbox)
            .where(EmailOutbox.session_id == session_id)
            .order_by(EmailOutbox.created_at.desc(), EmailOutbox.id.desc())
        ).scalars()
    )


def reviewers_eligible_for_invitation(db: Session, session_id: int) -> list[Reviewer]:
    """Active reviewers with at least one include=true assignment."""
    ids = _assigned_active_reviewer_ids(db, session_id)
    if not ids:
        return []
    return list(
        db.execute(select(Reviewer).where(Reviewer.id.in_(ids)).order_by(Reviewer.email)).scalars()
    )


def has_invitations(db: Session, session_id: int) -> bool:
    """True iff at least one ``Invitation`` row exists for the session."""
    row = db.execute(
        select(Invitation.id).where(Invitation.session_id == session_id).limit(1)
    ).first()
    return row is not None


def has_sent_invitations(db: Session, session_id: int) -> bool:
    """True iff at least one ``Invitation`` row for the session has a
    non-NULL ``sent_at``. Drives the State 7 → State 8 transition on
    the Next Action card workflow stepper."""
    row = db.execute(
        select(Invitation.id)
        .where(Invitation.session_id == session_id)
        .where(Invitation.sent_at.is_not(None))
        .limit(1)
    ).first()
    return row is not None


# --------------------------------------------------------------------------- #
# Reminders (Segment 9.3)
# --------------------------------------------------------------------------- #


REMINDER_KIND = "reminder"
RESPONSES_RECEIVED_KIND = "responses_received"

_INVITE_URL_PATTERN = re.compile(
    # One URL only: never from an earlier one that runs into it unspaced.
    r"https?://(?:(?!https?://)\S)+?/me/invite/[A-Za-z0-9_\-]+"
)


def _most_recent_invitation_outbox(db: Session, invitation_id: int) -> EmailOutbox | None:
    """The latest ``kind="invitation"`` outbox row for this invitation.

    Hoisted at 19P.6 rung 2b so the URL and the delivery status come
    from the same row rather than two queries that could disagree.
    """
    return db.execute(
        select(EmailOutbox)
        .where(
            EmailOutbox.invitation_id == invitation_id,
            EmailOutbox.kind == INVITATION_KIND,
        )
        .order_by(EmailOutbox.created_at.desc(), EmailOutbox.id.desc())
        .limit(1)
    ).scalar_one_or_none()


def most_recent_invitation_url(db: Session, *, invitation_id: int) -> str | None:
    """Pull the raw token URL from the most recent invitation outbox row.

    Reminders reuse its token, so the previously-sent link keeps
    working (:func:`current_invite_url` builds the link again). Returns
    None if the invitation has never been sent.
    """
    row = _most_recent_invitation_outbox(db, invitation_id)
    if row is None:
        return None
    match = _INVITE_URL_PATTERN.search(row.body)
    return match.group(0) if match else None


def current_invite_url(
    url: str | None,
    invitation: Invitation,
    build_invite_url: Callable[[str], str],
) -> str | None:
    """The link in the last invitation email, built again from its token
    by today's ``build_invite_url``, or None when there is no such email
    or its token is no longer the invitation's.

    Rebuilt rather than reused, so a link sent before the app moved under
    ``/reviewrobin`` (segment 21D), or under any other host or prefix,
    goes out and shows as it resolves now; the token is unchanged, so the
    reminder opens the invitation the email did (findings C1, author's
    ruling 2026-10-22: nothing was sent before the flip, so this is a
    guard)."""
    if url is None or not url_matches_current_token(url, invitation):
        return None
    return build_invite_url(url.rsplit("/", 1)[-1])


def row_token_hash(row: EmailOutbox) -> str | None:
    """The hash of the invite token an outbox row's body carries, or
    ``None`` when it carries no invite link (14G Item 2: the clock stamps
    an invitation only from a row whose link is still its own)."""
    match = _INVITE_URL_PATTERN.search(row.body)
    return hash_token(match.group(0).rsplit("/", 1)[-1]) if match else None


def refresh_queued_row(
    db: Session, row: EmailOutbox, review_session: ReviewSession, reviewer: Reviewer
) -> None:
    """Write a waiting row again from the session and reviewer as they are
    now: the address, copies, subject and body, keeping the link it
    carries. What was queued may be out of date by the time the clock
    sends it (findings M1 and L2, 2026-12-23). Flushes nothing itself; the
    row's claim commits it.

    A row whose text carries no link (a reminder template without one)
    takes the invitation's current link, should the template want it now;
    with none to be had, its text stays as queued."""
    row.to_email = directory_accounts.recipient(reviewer)
    row.cc_emails, row.bcc_emails = email_templates.cc_bcc_for(review_session, row.kind)
    match = _INVITE_URL_PATTERN.search(row.body)
    url = match.group(0) if match else None
    if url is None and row.invitation is not None:
        latest = most_recent_invitation_url(db, invitation_id=row.invitation.id)
        if latest is not None and url_matches_current_token(latest, row.invitation):
            url = latest
    if url is None:
        return
    render = (
        email_templates.render_reminder
        if row.kind == REMINDER_KIND
        else email_templates.render_invitation
    )
    subject, row.body = render(review_session, reviewer, url)
    row.subject = subject[:_SUBJECT_MAX]


@dataclass(frozen=True)
class InvitationEmails:
    """What an invitation's emails say on its card (findings B1 and B7,
    2026-12-23)."""

    #: The link last issued: carried by an email that may have gone out, or
    #: that an operator's send recorded, and still the invitation's own.
    issued_url: str | None
    #: An earlier email's link was regenerated away.
    link_regenerated: bool
    #: Why the latest invitation or reminder email failed, by outbox kind.
    failures: dict[str, str]


def invitation_emails(db: Session, invitation: Invitation) -> InvitationEmails:
    """Read ``invitation``'s outbox rows, newest first, once.

    A row the clock queued, or one refused outright, has put no link in
    front of the reviewer. A reminder carries the invitation's link, so one
    sent issues it too. Once the invitation is past ``pending`` its current
    link was issued, whatever the last row says: a refused first send puts
    it back to ``pending``, and one that may have gone does not. A failure
    is left out once the link it carried is replaced."""
    rows = db.execute(
        select(EmailOutbox)
        .where(EmailOutbox.invitation_id == invitation.id)
        .order_by(EmailOutbox.created_at.desc(), EmailOutbox.id.desc())
    ).scalars()
    recorded = invitation.status != "pending"
    issued: str | None = None
    regenerated = False
    failures: dict[str, str] = {}
    seen: set[str] = set()
    for row in rows:
        match = _INVITE_URL_PATTERN.search(row.body)
        url = match.group(0) if match else None
        live = url is None or url_matches_current_token(url, invitation)
        if row.kind not in seen:
            seen.add(row.kind)
            if row.status == "failed" and live:
                failures[row.kind] = row.error_message or ""
        if url is None:
            continue
        gone = row.status in ("sent", "sending") or (
            row.status == "failed" and row.error_message in email_send.UNCERTAIN_MESSAGES
        )
        if live:
            if issued is None and (gone or recorded):
                issued = url
        # A dead link alone is no regenerate: a Send after a refused one
        # also mints a new link, and the old one reached no one.
        elif gone or row.error_message == SUPERSEDED_MESSAGE:
            regenerated = True
    return InvitationEmails(issued, regenerated, failures)


def url_matches_current_token(url: str, invitation: Invitation) -> bool:
    """Whether ``url``'s token is the one ``invitation`` holds now. A
    regenerate rotates ``token_hash`` without sending, so the last
    outbox body can carry a token that no longer resolves."""
    raw = url.rsplit("/", 1)[-1]
    return hash_token(raw) == invitation.token_hash


def most_recent_invitation_status(db: Session, *, invitation_id: int) -> str | None:
    """The latest invitation email's delivery status, or None if unsent.

    The value set is the model's ``EMAIL_OUTBOX_STATUSES`` —
    ``queued`` / ``sending`` / ``sent`` / ``failed``: a row is written
    ``queued``, and the transport (`app/services/email_dispatch.py`)
    stamps the rest (`app/db/models/email_outbox.py`).

    Callers must not enumerate the values — render what comes back, so
    the widened set needs no second edit (`constitution.md` II).
    """
    row = _most_recent_invitation_outbox(db, invitation_id)
    return row.status if row is not None else None


# ``_reminder_body`` retired in Segment 11E PR 1 alongside ``_email_body``.


@dataclass
class ReminderResult:
    outbox_id: int
    fell_back_to_invitation: bool
    #: As on :class:`SendResult`; set by :func:`send_one_reminder`.
    before: InvitationStamps | None = None
    stamped: InvitationStamps | None = None


def send_reminder(
    db: Session,
    *,
    invitation: Invitation,
    review_session: ReviewSession,
    reviewer: Reviewer,
    user: User | None,
    build_invite_url: Callable[[str], str],
    correlation_id: str | None = None,
    outbox_correlation_id: str | None = None,
    commit: bool = True,
    stamp_sent: bool = True,
) -> ReminderResult:
    """Send a reminder reusing the previously-issued invitation's token,
    its link built again by ``build_invite_url`` (findings C1).

    ``stamp_sent=False`` is the scheduled pass's (14G Item 1): the row is
    queued and ``last_reminder_at`` is left alone, for 14G Item 2's
    dispatch of the row to stamp.

    Falls back to ``send_invitation`` (rotates the token, writes a fresh
    ``kind='invitation'`` outbox row) when no invitation outbox row exists
    for this invitation yet, or when the last one's link no longer
    matches the current token because it was regenerated since — so a
    single click always results in a deliverable message.

    ``user`` is ``None`` for the 18G Part 3 scheduled-reminder trigger
    (matches ``send_invitation``'s scheduled-trigger convention); the
    fallback ``send_invitation`` call below tolerates that.

    ``outbox_correlation_id`` is stamped on the outbox row itself
    (findings B31), so it commits or rolls back with the row; a caller
    that dedups on it (the scheduled-reminder pass) never keeps a sent
    row without its stamp.

    ``commit=False`` leaves the rows flushed for the caller's own
    commit: the scheduled-reminder pass sends and records an entry in
    one transaction, under the session lock (findings Bc3).
    """
    # None when the token was regenerated after that email went out, so
    # its link is dead; send a fresh invitation instead (findings Gc1).
    existing_url = current_invite_url(
        most_recent_invitation_url(db, invitation_id=invitation.id),
        invitation,
        build_invite_url,
    )
    if existing_url is None:
        result = send_invitation(
            db,
            invitation=invitation,
            review_session=review_session,
            reviewer=reviewer,
            user=user,
            build_invite_url=build_invite_url,
            correlation_id=correlation_id,
            outbox_correlation_id=outbox_correlation_id,
            commit=commit,
            stamp_sent=stamp_sent,
        )
        if stamp_sent:
            invitation.last_reminder_at = datetime.now(UTC)
        db.flush()
        if commit:
            db.commit()
        return ReminderResult(outbox_id=result.outbox_id, fell_back_to_invitation=True)

    subject, body = email_templates.render_reminder(review_session, reviewer, existing_url)
    cc_emails, bcc_emails = email_templates.cc_bcc_for(review_session, REMINDER_KIND)
    outbox = EmailOutbox(
        session_id=review_session.id,
        reviewer_id=reviewer.id,
        invitation_id=invitation.id,
        kind=REMINDER_KIND,
        to_email=directory_accounts.recipient(reviewer),
        cc_emails=cc_emails,
        bcc_emails=bcc_emails,
        subject=subject[:_SUBJECT_MAX],
        body=body,
        status="queued",
        correlation_id=outbox_correlation_id,
    )
    db.add(outbox)
    db.flush()

    # ``queued`` until a transport sends it, as for invitations.
    if stamp_sent:
        invitation.last_reminder_at = datetime.now(UTC)
    db.flush()
    if commit:
        db.commit()
    return ReminderResult(outbox_id=outbox.id, fell_back_to_invitation=False)


#: Why *Resend invitation* is refused (segment 20S rung 4).
RESEND_NOT_SENT = "not_sent"
RESEND_NOT_OPEN = "not_open"
RESEND_MESSAGES: dict[str, str] = {
    RESEND_NOT_SENT: "The invitation has not been sent yet, so there is nothing to resend.",
    RESEND_NOT_OPEN: "Invitations can be resent while the session is Activated or Closed.",
}


class ResendRefused(Exception):
    """A resend the rules refuse; ``code`` is one of ``RESEND_*``."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def resend_invitation(
    db: Session,
    *,
    invitation: Invitation,
    review_session: ReviewSession,
    reviewer: Reviewer,
    user: User,
    build_invite_url: Callable[[str], str],
    correlation_id: str | None = None,
) -> SendResult:
    """The drill-in's *Resend invitation* (segment 20S rung 4): the
    invitation email again, to this one reviewer, sent by the caller as
    the signed-in operator (``_send_queued_row``).

    Allowed while the session is Activated or Closed and once the
    invitation has been sent, decided under the session lock. The
    reviewer's current link is reused, as a reminder reuses it, so the
    link already in their inbox keeps working; a link regenerated since
    and never sent falls back to :func:`send_invitation`, which mints one.
    The email is the **invitation** template; its ``$deadline`` reads the
    reviewer's own End when they have one (``email_templates``). Commits
    the outbox row, the stamps and ``invitation.resent`` together."""
    lock_session(db, review_session)
    if not (lifecycle.is_ready(review_session) or lifecycle.is_expired(review_session)):
        db.rollback()
        raise ResendRefused(RESEND_NOT_OPEN)
    db.refresh(invitation)
    if invitation.sent_at is None:
        db.rollback()
        raise ResendRefused(RESEND_NOT_SENT)
    before = InvitationStamps.of(invitation)
    existing_url = current_invite_url(
        most_recent_invitation_url(db, invitation_id=invitation.id),
        invitation,
        build_invite_url,
    )
    if existing_url is None:
        result = send_invitation(
            db,
            invitation=invitation,
            review_session=review_session,
            reviewer=reviewer,
            user=user,
            build_invite_url=build_invite_url,
            correlation_id=correlation_id,
            trigger="resend",
            commit=False,
        )
        outbox_id = result.outbox_id
    else:
        subject, body = email_templates.render_invitation(review_session, reviewer, existing_url)
        cc_emails, bcc_emails = email_templates.cc_bcc_for(review_session, INVITATION_KIND)
        outbox = EmailOutbox(
            session_id=review_session.id,
            reviewer_id=reviewer.id,
            invitation_id=invitation.id,
            kind=INVITATION_KIND,
            to_email=directory_accounts.recipient(reviewer),
            cc_emails=cc_emails,
            bcc_emails=bcc_emails,
            subject=subject[:_SUBJECT_MAX],
            body=body,
            status="queued",
        )
        db.add(outbox)
        db.flush()
        invitation.sent_at = datetime.now(UTC)
        db.flush()
        outbox_id = outbox.id
    audit.write_event(
        db,
        event_type="invitation.resent",
        summary=f"Resent invitation #{invitation.id} to {reviewer.email}",
        actor_user_id=user.id,
        session=review_session,
        refs={"invitation_id": invitation.id, "reviewer_id": reviewer.id, "outbox_id": outbox_id},
        correlation_id=correlation_id,
    )
    db.commit()
    return SendResult(
        outbox_id=outbox_id,
        raw_token="",
        before=before,
        stamped=InvitationStamps.of(invitation),
    )


@dataclass
class ReminderBatchResult:
    sent_count: int
    invitation_ids: list[int]
    reviewer_ids: list[int]
    fell_back_count: int


def send_reminders_to_incomplete(
    db: Session,
    *,
    review_session: ReviewSession,
    user: User,
    build_invite_url: Callable[[str], str],
    correlation_id: str | None = None,
) -> ReminderBatchResult:
    """Bulk-send reminders to every reviewer classified as incomplete.

    Pulls the incomplete set from ``app.services.monitoring`` (avoids a
    circular import by importing inline). Writes one batch ``reminders.sent``
    audit event when at least one reminder was sent.

    Refuses unless the session is ``ready``, decided under the session
    lock; the reminders and their batch event land in one commit, so the
    lock holds from the gate to it (findings Bc5).
    """
    from app.services import monitoring  # local to avoid circular import

    lifecycle.require_ready(db, review_session)
    rows = monitoring.per_reviewer_progress(db, review_session)
    sent_invitation_ids: list[int] = []
    sent_reviewer_ids: list[int] = []
    fell_back = 0
    for row in rows:
        if (
            not row.is_incomplete
            or row.invitation is None
            or lifecycle.reviewer_closed_early(row.reviewer)
        ):
            continue
        result = send_reminder(
            db,
            invitation=row.invitation,
            review_session=review_session,
            reviewer=row.reviewer,
            user=user,
            build_invite_url=build_invite_url,
            correlation_id=correlation_id,
            commit=False,
        )
        sent_invitation_ids.append(row.invitation.id)
        sent_reviewer_ids.append(row.reviewer.id)
        if result.fell_back_to_invitation:
            fell_back += 1

    if sent_invitation_ids:
        _write_reminders_sent(
            db,
            review_session=review_session,
            user=user,
            pairs=list(zip(sent_invitation_ids, sent_reviewer_ids)),
            fell_back=fell_back,
            correlation_id=correlation_id,
        )
    return ReminderBatchResult(
        sent_count=len(sent_invitation_ids),
        invitation_ids=sent_invitation_ids,
        reviewer_ids=sent_reviewer_ids,
        fell_back_count=fell_back,
    )


def send_one_reminder(
    db: Session,
    *,
    invitation: Invitation,
    review_session: ReviewSession,
    reviewer: Reviewer,
    user: User,
    build_invite_url: Callable[[str], str],
    correlation_id: str | None = None,
) -> ReminderResult:
    """The per-row Send reminder: :func:`send_reminder` plus the
    ``reminders.sent`` event the bulk path writes, with one entry.

    ``send_reminder`` itself stays unaudited because the bulk and
    scheduled paths each write their own batch event around it;
    without this wrapper the per-row action left no audit row
    (findings G3, 2026-10-07).

    Refuses unless the session is ``ready``, decided under the session
    lock; the reminder and its event land in one commit (findings Bc5).
    The invitation is re-read after the gate, so a Regenerate committed
    since the request loaded it sends the fresh link, not the dead one.
    """
    lifecycle.require_ready(db, review_session)
    db.refresh(invitation)
    before = InvitationStamps.of(invitation)
    result = send_reminder(
        db,
        invitation=invitation,
        review_session=review_session,
        reviewer=reviewer,
        user=user,
        build_invite_url=build_invite_url,
        correlation_id=correlation_id,
        commit=False,
    )
    _write_reminders_sent(
        db,
        review_session=review_session,
        user=user,
        pairs=[(invitation.id, reviewer.id)],
        fell_back=1 if result.fell_back_to_invitation else 0,
        correlation_id=correlation_id,
    )
    result.before, result.stamped = before, InvitationStamps.of(invitation)
    return result


def _write_reminders_sent(
    db: Session,
    *,
    review_session: ReviewSession,
    user: User,
    pairs: list[tuple[int, int]],
    fell_back: int,
    correlation_id: str | None,
) -> None:
    audit.write_event(
        db,
        event_type="reminders.sent",
        summary=f"Sent {len(pairs)} reminder{'' if len(pairs) == 1 else 's'}",
        actor_user_id=user.id,
        session=review_session,
        payload=audit.set_changes(
            updated=[{"invitation_id": iid, "reviewer_id": rid} for iid, rid in pairs]
        ),
        context={"fell_back": fell_back},
        correlation_id=correlation_id,
    )
    db.commit()


def queue_responses_received(
    db: Session,
    *,
    review_session: ReviewSession,
    reviewer: Reviewer,
    user: User,
    correlation_id: str | None = None,
) -> int | None:
    """Queue the responses-received confirmation for a reviewer who has
    just submitted, when the session's toggle is on (author's ruling,
    2026-10-02, G4). Returns the outbox row id, or ``None`` when nothing
    is queued.

    **Work in progress awaiting Azure** (``guide/post_azure_todo_checklist.md``
    item 9): the row is written ``queued`` and stays ``queued`` — there
    is no transport yet, so nothing is sent and, unlike the invitation
    and reminder paths, it is not flipped to ``sent``.

    - **One pending confirmation per reviewer.** A queued row for this
      reviewer is refreshed rather than joined by another, so a
      double-clicked Submit or a recall and resubmit leaves one row
      carrying the latest ``$submitted_at``. This is a read then a
      write, not a database constraint: two submits racing on separate
      workers could still each insert one.
    - **Nothing to confirm, nothing queued.** A submit that stamped no
      response (nothing answered on optional-only instruments) queues
      nothing, rather than an email saying "(not yet submitted)".
    - **Never fails the submit.** It runs after the submit has
      committed; a database error here is logged and rolled back, so
      the reviewer is not shown an error for a submission that landed.
    """
    if not email_templates.responses_received_enabled(review_session):
        return None
    # A linked application sends its own email (segment 23F).
    if linked_apps.locks(review_session, linked_apps.Lock.EMAIL):
        return None
    # Read before anything can fail: after a rollback these attributes
    # would reload from the database, which may be what failed.
    session_id, reviewer_id = review_session.id, reviewer.id
    try:
        submitted = db.execute(
            select(Response.id)
            .join(Assignment, Response.assignment_id == Assignment.id)
            .where(
                Assignment.session_id == session_id,
                Assignment.reviewer_id == reviewer_id,
                Response.submitted_at.is_not(None),
            )
            .limit(1)
        ).first()
        if submitted is None:
            return None
        subject, body = email_templates.render_responses_received(review_session, reviewer)
        cc_emails, bcc_emails = email_templates.cc_bcc_for(review_session, RESPONSES_RECEIVED_KIND)
        outbox = (
            db.execute(
                select(EmailOutbox).where(
                    EmailOutbox.session_id == review_session.id,
                    EmailOutbox.reviewer_id == reviewer.id,
                    EmailOutbox.kind == RESPONSES_RECEIVED_KIND,
                    EmailOutbox.status == "queued",
                )
            )
            .scalars()
            .first()
        )
        refreshed = outbox is not None
        if outbox is None:
            outbox = EmailOutbox(
                session_id=review_session.id,
                reviewer_id=reviewer.id,
                invitation_id=None,
                kind=RESPONSES_RECEIVED_KIND,
                status="queued",
            )
            db.add(outbox)
        outbox.to_email = directory_accounts.recipient(reviewer)
        outbox.cc_emails = cc_emails
        outbox.bcc_emails = bcc_emails
        outbox.subject = subject[:_SUBJECT_MAX]
        outbox.body = body
        db.flush()
        audit.write_event(
            db,
            event_type="responses_received.queued",
            summary=(
                f"{'Refreshed' if refreshed else 'Queued'} the "
                f"responses-received email to {reviewer.email}"
            ),
            actor_user_id=user.id,
            session=review_session,
            refs={"reviewer_id": reviewer.id, "outbox_id": outbox.id},
            context={"refreshed": refreshed},
            correlation_id=correlation_id,
        )
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        log.exception(
            "queueing the responses-received email failed",
            extra={"session_id": session_id, "reviewer_id": reviewer_id},
        )
        return None
    return outbox.id


__all__ = [
    "INVITATION_KIND",
    "REMINDER_KIND",
    "RESPONSES_RECEIVED_KIND",
    "GenerateResult",
    "RegenerateResult",
    "RegenerateAllResult",
    "SendResult",
    "ReminderResult",
    "ReminderBatchResult",
    "InvitationRow",
    "hash_token",
    "generate_invitations",
    "has_invitations",
    "has_sent_invitations",
    "regenerate_token",
    "regenerate_all_tokens",
    "send_invitation",
    "lookup_invitation_by_token",
    "record_open",
    "list_invitations_for_session",
    "is_reviewer_eligible_for_invitation",
    "list_sendable_invitations",
    "list_outbox_for_session",
    "reviewers_eligible_for_invitation",
    "queue_responses_received",
]
