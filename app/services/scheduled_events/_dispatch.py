"""The clock sends what the scheduled passes queued (segment 14G Item 2
rung 3), as the notifications mailbox (`email_send.AppMailTransport`).

**Which rows.** Only rows a scheduled pass queued, told by their
``correlation_id``: ``scheduled-invite:…`` or ``scheduled-reminder:…``
(`invitations.SCHEDULED_*_PREFIX`; the reminder key is carried also by the
invitation its fallback queues). Rows queued by anything else, and the
backlog queued before a transport existed (the reminder pass's older
``reminder:…`` key included), are never sent here: 14F's rule that the
backlog stays queued holds.

**A scheduled invitation waits while its session is a ``draft``**: one
roster edit drops a prepared session to draft, and the entry that queued
the row does not fire again (findings L1, 2026-12-23). It goes once the
session is prepared again, unless Start has moved and a later invite
entry will queue it afresh.

**Before sending,** any other row whose session is no longer
``validated`` or ``ready``, or whose reviewer was closed early (20U) or
is no longer active with an included assignment, fails with the reason,
and ``email.send_failed`` records it. A row that goes is first written
again from the session and reviewer as they are now
(`invitations.refresh_queued_row`).

**Each row** goes through `email_dispatch.dispatch`, which claims it once
(``queued`` → ``sending``), sends and stamps it. The sender is the
mailbox; the Reply-To is the operator who last set that kind of schedule,
else the session's creator (author, 2026-12-06). A failed send is not
retried: the invitation stays ``pending`` for an operator's Send or a
later invite entry, as the host never retries a send.

**A row sent stamps what the scheduled pass left unstamped** (findings
N10): the invitation ``sent`` with ``invitation.sent`` (trigger
``scheduled``), and for a reminder ``last_reminder_at``. The stamp is a
conditional update, no session lock, matched on the token the row's link
carries, so a regenerate during the send stamps nothing (the delivered
link is dead and the invitation stays unsent). Each batch first stamps
any sent row whose stamp was lost (:func:`_restamp_missed`), so a later
invite entry never queues an invitation already delivered.

At most :data:`DISPATCH_PER_PASS` rows a pass, checking ``stop`` between
rows; Item 5 paces bulk sending.
"""

from __future__ import annotations

import logging
import threading
from datetime import UTC, datetime, timedelta

from sqlalchemy import ColumnElement, or_, select, update
from sqlalchemy.orm import Session

from app.db.models import AuditEvent, EmailOutbox, Invitation, ReviewSession, User
from app.db.session import rowcount
from app.services import audit, email_dispatch, monitoring
from app.services import invitations as invitations_service
from app.services import session_lifecycle as lifecycle
from app.services.email_send import AppMailTransport

from ._invites import invites_still_ahead, invites_unscheduled

_log = logging.getLogger(__name__)

#: Rows sent in one pass, until Item 5 measures and paces the mailbox.
DISPATCH_PER_PASS = 20

#: Why a scheduled row is not sent after all.
SESSION_CLOSED_MESSAGE = "Not sent: the session was no longer open when its time came."
START_MOVED_MESSAGE = "Not sent: Start moved while it waited, and a later invitation is scheduled."
UNSCHEDULED_MESSAGE = "Not sent: automatic invitations were turned off while it waited."
REVIEWER_CLOSED_MESSAGE = "Not sent: the reviewer was closed early."
REVIEWER_GONE_MESSAGE = "Not sent: the reviewer is no longer active with an assignment."
REVIEWER_DONE_MESSAGE = "Not sent: the reviewer had submitted by the time it was due to go."

_INVITE = invitations_service.SCHEDULED_INVITE_PREFIX
_REMINDER = invitations_service.SCHEDULED_REMINDER_PREFIX


def _scheduled() -> ColumnElement[bool]:
    """A row a scheduled pass queued, by its ``correlation_id``."""
    return or_(
        EmailOutbox.correlation_id.startswith(_INVITE),
        EmailOutbox.correlation_id.startswith(_REMINDER),
    )


def scheduled_rows(db: Session, *, limit: int = DISPATCH_PER_PASS) -> list[EmailOutbox]:
    """The oldest rows a scheduled pass queued and nothing has sent, less
    the invitations waiting on a draft, which would fill the batch and
    hold up every other session's mail."""
    draft = lifecycle.SessionStatus.draft.value
    return list(
        db.execute(
            select(EmailOutbox)
            .join(ReviewSession, ReviewSession.id == EmailOutbox.session_id)
            .where(
                EmailOutbox.status == "queued",
                _scheduled(),
                or_(
                    ReviewSession.status != draft,
                    EmailOutbox.correlation_id.startswith(_REMINDER),
                ),
            )
            .order_by(EmailOutbox.id)
            .limit(limit)
        ).scalars()
    )


def _is_reminder(row: EmailOutbox) -> bool:
    """A reminder pass's row, the invitation its fallback queued included."""
    return (row.correlation_id or "").startswith(_REMINDER)


def reply_to_for(db: Session, review_session: ReviewSession, *, reminder: bool) -> str | None:
    """The operator a scheduled email replies to: who last set that kind
    of schedule, else the session's creator."""
    event = "session.reminder_schedule_updated" if reminder else "session.invite_schedule_updated"
    actor_id = db.execute(
        select(AuditEvent.actor_user_id)
        .where(
            AuditEvent.session_id == review_session.id,
            AuditEvent.event_type == event,
            AuditEvent.actor_user_id.is_not(None),
        )
        .order_by(AuditEvent.id.desc())
        .limit(1)
    ).scalar()
    user = db.get(User, actor_id or review_session.created_by_user_id)
    return user.email if user is not None and user.email else None


def _refuse(db: Session, row: EmailOutbox, message: str) -> None:
    """Fail a row the clock will not send, and record why."""
    row.status = "failed"
    row.error_message = message
    refs: dict[str, int] = {"outbox_id": row.id}
    if row.invitation_id is not None:
        refs["invitation_id"] = row.invitation_id
    if row.reviewer_id is not None:
        refs["reviewer_id"] = row.reviewer_id
    audit.write_event(
        db,
        event_type="email.send_failed",
        summary=f"Did not send {row.kind} email #{row.id} to {row.to_email}",
        actor_user_id=None,
        session=row.session,
        severity="warning",
        reason=message,
        refs=refs,
        context={"kind": row.kind, "backend": "app_mail"},
    )
    db.commit()


def _stamp(db: Session, row: EmailOutbox, *, now: datetime) -> None:
    """Stamp what the scheduled pass left unstamped, for a row sent. An
    invitation row stamps the invitation ``sent`` only while it is
    ``pending`` and still holds the token the row's link carries; a
    reminder's row (and its fallback invitation) stamps
    ``last_reminder_at``. Conditional updates, so no session lock."""
    if row.invitation_id is None:
        return
    token_hash = invitations_service.row_token_hash(row)
    if row.kind == invitations_service.INVITATION_KIND and token_hash is not None:
        stamped = rowcount(
            db.execute(
                update(Invitation)
                .where(
                    Invitation.id == row.invitation_id,
                    Invitation.status == "pending",
                    Invitation.token_hash == token_hash,
                )
                .values(status="sent", sent_at=now, opened_at=None)
                .execution_options(synchronize_session=False)
            )
        )
        # Opened through the link before the stamp landed (Codex on #4408):
        # the send time and its event still belong to it; ``opened`` and its
        # time stay.
        stamped += rowcount(
            db.execute(
                update(Invitation)
                .where(
                    Invitation.id == row.invitation_id,
                    Invitation.status == "opened",
                    Invitation.sent_at.is_(None),
                    Invitation.token_hash == token_hash,
                )
                .values(sent_at=now)
                .execution_options(synchronize_session=False)
            )
        )
        if stamped == 1:
            refs = {"invitation_id": row.invitation_id, "outbox_id": row.id}
            if row.reviewer_id is not None:
                refs["reviewer_id"] = row.reviewer_id
            audit.write_event(
                db,
                event_type="invitation.sent",
                summary=f"Sent invitation #{row.invitation_id} to {row.to_email}",
                actor_user_id=None,
                session=row.session,
                refs=refs,
                context={"trigger": "scheduled"},
            )
    if _is_reminder(row):
        # While the invitation still holds the delivered link: a regenerate
        # clears last_reminder_at for the new token (Codex on #4408). A
        # reminder whose template carries no link has none to go dead, so it
        # stamps as sent.
        condition = [Invitation.id == row.invitation_id]
        if token_hash is not None:
            condition.append(Invitation.token_hash == token_hash)
        db.execute(
            update(Invitation)
            .where(*condition)
            .values(last_reminder_at=now)
            .execution_options(synchronize_session=False)
        )
    db.commit()


def _restamp_missed(db: Session, *, now: datetime) -> None:
    """Stamp the invitation of any scheduled invitation row already sent
    whose stamp was lost (a failure between the send's commit and the
    stamp's): the invitation is still ``pending`` and holds the row's
    token. Without it a later invite entry would queue it again and
    rotate the link just delivered."""
    rows = db.execute(
        select(EmailOutbox)
        .join(Invitation, Invitation.id == EmailOutbox.invitation_id)
        .where(
            EmailOutbox.status == "sent",
            EmailOutbox.kind == invitations_service.INVITATION_KIND,
            _scheduled(),
            or_(
                Invitation.status == "pending",
                (Invitation.status == "opened") & Invitation.sent_at.is_(None),
            ),
        )
        .order_by(EmailOutbox.id)
    ).scalars()
    for row in list(rows):
        _stamp(db, row, now=now)
    # And a reminder sent whose ``last_reminder_at`` did not land: set to
    # the row's own send time where the invitation still holds its token and
    # has no later reminder stamped (Codex on #4408). Only recent rows, so a
    # pass reads few.
    since = now - RESTAMP_WINDOW
    reminders = db.execute(
        select(EmailOutbox, Invitation)
        .join(Invitation, Invitation.id == EmailOutbox.invitation_id)
        .where(
            EmailOutbox.status == "sent",
            EmailOutbox.correlation_id.startswith(_REMINDER),
            EmailOutbox.sent_at.is_not(None),
            EmailOutbox.sent_at >= since,
        )
    ).all()
    touched = False
    for row, invitation in reminders:
        sent_at = row.sent_at
        token_hash = invitations_service.row_token_hash(row)
        if sent_at is None or (token_hash is not None and token_hash != invitation.token_hash):
            continue
        last = invitation.last_reminder_at
        if last is not None and _aware(last) >= _aware(sent_at):
            continue
        invitation.last_reminder_at = sent_at
        touched = True
    if touched:
        db.commit()


#: How far back a pass looks for a reminder whose stamp was lost.
RESTAMP_WINDOW = timedelta(days=2)


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


def dispatch_scheduled(
    db: Session,
    transport: AppMailTransport,
    *,
    now: datetime | None = None,
    limit: int = DISPATCH_PER_PASS,
    stop: threading.Event | None = None,
) -> int:
    """Send up to ``limit`` scheduled rows; returns how many went out. A
    row that raises is rolled back and logged, and the batch goes on."""
    current = now or datetime.now(UTC)
    _restamp_missed(db, now=current)
    sent = 0
    # Who has submitted, per session, read once a batch (reminders only).
    incomplete: dict[int, set[int]] = {}
    for row in scheduled_rows(db, limit=limit):
        if stop is not None and stop.is_set():
            break
        row_id = row.id
        try:
            review_session = row.session
            # Read afresh: an operator may have closed the session, or the
            # reviewer, while an earlier row in this batch was sending
            # (Codex on #4408).
            db.refresh(review_session)
            if row.reviewer is not None:
                db.refresh(row.reviewer)
            if lifecycle.is_draft(review_session) and not _is_reminder(row):
                continue  # back to draft since the batch was read: it waits
            if not (lifecycle.is_validated(review_session) or lifecycle.is_ready(review_session)):
                _refuse(db, row, SESSION_CLOSED_MESSAGE)
                continue
            reviewer = row.reviewer
            # A reviewer deleted while the row waited leaves it detached
            # (`invitations.detach_outbox`): no one to check, and its link
            # is gone, so it is not sent (Codex on cordware#245).
            if reviewer is None:
                _refuse(db, row, REVIEWER_GONE_MESSAGE)
                continue
            if lifecycle.reviewer_closed_early(reviewer):
                _refuse(db, row, REVIEWER_CLOSED_MESSAGE)
                continue
            # Still one the scheduled pass would send to: a reviewer made
            # inactive, or left with no included assignment, while the row
            # waited is not sent (Codex on #4408).
            if not invitations_service.reviewer_still_eligible(db, review_session.id, reviewer.id):
                _refuse(db, row, REVIEWER_GONE_MESSAGE)
                continue
            # A reminder to a reviewer who has since submitted would say
            # their review is incomplete (Codex on #4408).
            if _is_reminder(row):
                if review_session.id not in incomplete:
                    incomplete[review_session.id] = {
                        progress.reviewer.id
                        for progress in monitoring.per_reviewer_progress(db, review_session)
                        if progress.is_incomplete
                    }
                if reviewer.id not in incomplete[review_session.id]:
                    _refuse(db, row, REVIEWER_DONE_MESSAGE)
                    continue
            elif invites_unscheduled(review_session):
                _refuse(db, row, UNSCHEDULED_MESSAGE)
                continue
            elif invites_still_ahead(db, review_session, now=current):
                _refuse(db, row, START_MOVED_MESSAGE)
                continue
            invitations_service.refresh_queued_row(db, row, review_session, reviewer)
            result = email_dispatch.dispatch(
                db,
                row,
                transport,
                backend=transport.backend,
                actor_user_id=None,
                options=email_dispatch.SendOptions(
                    reply_to=reply_to_for(db, review_session, reminder=_is_reminder(row))
                ),
                from_address=transport.mailbox,
            )
            if result.outcome == "sent":
                sent += 1
                _stamp(db, row, now=current)
        except audit.AuditDetailValidationError:
            raise
        except Exception:  # noqa: BLE001 — one row never stops the batch
            db.rollback()
            _log.exception(
                "scheduled dispatch: outbox row %s failed",
                row_id,
                extra={"event": "scheduled_dispatch.row_failed"},
            )
    return sent
