"""The clock sends what the scheduled passes queued (segment 14G Item 2
rung 3), as the notifications mailbox (`email_send.AppMailTransport`).

**Which rows.** Only rows a scheduled pass queued, told by their
``correlation_id``: ``scheduled-invite:…`` (`invitations.SCHEDULED_INVITE_PREFIX`)
or ``reminder:…`` (the scheduled reminder pass's dedupe key). Rows queued
by anything else, and the backlog queued before a transport existed,
are never sent here: 14F's rule that the backlog stays queued holds.

**Before sending,** a row whose session is no longer ``validated`` or
``ready``, or whose reviewer was closed early (20U), fails with the
reason instead: the moment it was queued for has passed.

**Each row** goes through `email_dispatch.dispatch`, which claims it once
(``queued`` → ``sending``), sends and stamps it. The sender is the
mailbox; the Reply-To is the operator who last set that kind of schedule,
else the session's creator (author, 2026-12-06). A row sent stamps what
the scheduled pass left unstamped (findings N10): the invitation ``sent``
with ``invitation.sent`` (trigger ``scheduled``), or its
``last_reminder_at``. At most :data:`DISPATCH_PER_PASS` rows a pass;
Item 5 paces bulk sending.
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.db.models import AuditEvent, EmailOutbox, Invitation, ReviewSession, User
from app.services import audit, email_dispatch
from app.services import invitations as invitations_service
from app.services import session_lifecycle as lifecycle
from app.services.email_send import AppMailTransport

from ._shared import lock_session

#: Rows sent in one pass, until Item 5 measures and paces the mailbox.
DISPATCH_PER_PASS = 20

#: Why a scheduled row is not sent after all.
SESSION_CLOSED_MESSAGE = "Not sent: the session was no longer open when its time came."
REVIEWER_CLOSED_MESSAGE = "Not sent: the reviewer was closed early."

_SCHEDULE_EVENT = {
    invitations_service.INVITATION_KIND: "session.invite_schedule_updated",
    invitations_service.REMINDER_KIND: "session.reminder_schedule_updated",
}


def scheduled_rows(db: Session, *, limit: int = DISPATCH_PER_PASS) -> list[EmailOutbox]:
    """The oldest rows a scheduled pass queued and nothing has sent."""
    return list(
        db.execute(
            select(EmailOutbox)
            .where(
                EmailOutbox.status == "queued",
                or_(
                    EmailOutbox.correlation_id.startswith(
                        invitations_service.SCHEDULED_INVITE_PREFIX
                    ),
                    EmailOutbox.correlation_id.startswith(
                        invitations_service.SCHEDULED_REMINDER_PREFIX
                    ),
                ),
            )
            .order_by(EmailOutbox.id)
            .limit(limit)
        ).scalars()
    )


def reply_to_for(db: Session, review_session: ReviewSession, kind: str) -> str | None:
    """The operator a scheduled email replies to: who last set that kind
    of schedule, else the session's creator."""
    actor_id = db.execute(
        select(AuditEvent.actor_user_id)
        .where(
            AuditEvent.session_id == review_session.id,
            AuditEvent.event_type == _SCHEDULE_EVENT.get(kind, ""),
            AuditEvent.actor_user_id.is_not(None),
        )
        .order_by(AuditEvent.id.desc())
        .limit(1)
    ).scalar()
    user = db.get(User, actor_id or review_session.created_by_user_id)
    return user.email if user is not None and user.email else None


def _refuse(db: Session, row: EmailOutbox, message: str) -> None:
    row.status = "failed"
    row.error_message = message
    db.commit()


def _stamp(db: Session, row: EmailOutbox, *, now: datetime) -> None:
    """Stamp what the scheduled pass left unstamped, under the session
    lock: the invitation sent, or its last reminder."""
    if row.invitation_id is None:
        return
    lock_session(db, row.session)
    invitation = db.get(Invitation, row.invitation_id, populate_existing=True)
    if invitation is None:
        db.commit()
        return
    if row.kind == invitations_service.INVITATION_KIND:
        if invitation.status == "pending":
            invitation.status = "sent"
            invitation.sent_at = now
            invitation.opened_at = None
            refs = {"invitation_id": invitation.id, "outbox_id": row.id}
            if row.reviewer_id is not None:
                refs["reviewer_id"] = row.reviewer_id
            audit.write_event(
                db,
                event_type="invitation.sent",
                summary=f"Sent invitation #{invitation.id} to {row.to_email}",
                actor_user_id=None,
                session=row.session,
                refs=refs,
                context={"trigger": "scheduled"},
            )
    else:
        invitation.last_reminder_at = now
    db.commit()


def dispatch_scheduled(
    db: Session,
    transport: AppMailTransport,
    *,
    now: datetime | None = None,
    limit: int = DISPATCH_PER_PASS,
) -> int:
    """Send up to ``limit`` scheduled rows; returns how many went out."""
    sent = 0
    for row in scheduled_rows(db, limit=limit):
        review_session = row.session
        if not (lifecycle.is_validated(review_session) or lifecycle.is_ready(review_session)):
            _refuse(db, row, SESSION_CLOSED_MESSAGE)
            continue
        reviewer = row.reviewer
        if reviewer is not None and lifecycle.reviewer_closed_early(reviewer):
            _refuse(db, row, REVIEWER_CLOSED_MESSAGE)
            continue
        result = email_dispatch.dispatch(
            db,
            row,
            transport,
            backend=transport.backend,
            actor_user_id=None,
            options=email_dispatch.SendOptions(reply_to=reply_to_for(db, review_session, row.kind)),
            from_address=transport.mailbox,
        )
        if result.outcome == "sent":
            _stamp(db, row, now=now or datetime.now(UTC))
            sent += 1
    return sent
