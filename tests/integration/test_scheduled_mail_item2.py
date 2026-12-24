"""Segment 14G Item 2 rung 3: the clock sends what the scheduled passes
queued, as the notifications mailbox, and stamps what they left unstamped.

Only rows a scheduled pass marked are sent; the backlog stays queued. A
row whose session closed, or whose reviewer was closed early, fails with
the reason instead. The Reply-To is the operator who set the schedule,
else the session's creator."""

from __future__ import annotations

from collections.abc import Callable
from contextlib import nullcontext
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.config import settings
from app.db.models import AuditEvent, EmailOutbox, Invitation, ReviewSession, User
from app.services import audit, scheduled_events
from app.services import invitations as invitations_service
from app.services import session_lifecycle as lifecycle
from app.services.email_send import AppMailTransport
from app.services.scheduled_events import _clock, _dispatch
from cordware.app_mail import AppMailError, AppMessage, AppReceipt, FakeAppMailer

from ._lookups import detail_of
from .test_scheduled_mail_item1 import _builder, _due_invites, _due_reminder

MAILBOX = "notifications@example.edu"


def _factory(db: Session) -> Callable[[], nullcontext[Session]]:
    return lambda: nullcontext(db)


def _rows(db: Session, rs: ReviewSession) -> list[EmailOutbox]:
    return list(
        db.execute(
            select(EmailOutbox).where(EmailOutbox.session_id == rs.id).order_by(EmailOutbox.id)
        ).scalars()
    )


def _queued_invites(db: Session, code: str, reviewers: int = 1) -> ReviewSession:
    rs = _due_invites(db, code, reviewers=reviewers)
    scheduled_events.observe_scheduled_events(db, rs, build_invite_url=_builder())
    return rs


def test_a_scheduled_invite_goes_out_as_the_mailbox_and_stamps_the_invitation(
    db: Session,
) -> None:
    rs = _queued_invites(db, "item2-invite")
    sender = FakeAppMailer(mailbox=MAILBOX)
    assert _dispatch.dispatch_scheduled(db, AppMailTransport(sender)) == 1

    [row] = _rows(db, rs)
    assert (row.status, row.backend, row.from_address) == ("sent", "app_mail", MAILBOX)
    creator = db.get(User, rs.created_by_user_id)
    assert creator is not None
    [message] = sender.sent
    assert message.reply_to == creator.email
    invitation = db.execute(select(Invitation).where(Invitation.session_id == rs.id)).scalar_one()
    assert invitation.status == "sent" and invitation.sent_at is not None
    sent = db.execute(
        select(AuditEvent).where(
            AuditEvent.session_id == rs.id, AuditEvent.event_type == "invitation.sent"
        )
    ).scalar_one()
    assert detail_of(sent)["context"]["trigger"] == "scheduled"


def test_the_backlog_and_rows_not_queued_by_a_schedule_are_never_sent(db: Session) -> None:
    rs = _queued_invites(db, "item2-backlog")
    [scheduled] = _rows(db, rs)
    backlog = EmailOutbox(
        session_id=rs.id,
        kind="invitation",
        to_email="old@example.edu",
        subject="old",
        body="old",
        status="queued",
    )
    db.add(backlog)
    db.commit()
    sender = FakeAppMailer(mailbox=MAILBOX)
    _dispatch.dispatch_scheduled(db, AppMailTransport(sender))
    db.refresh(backlog)
    db.refresh(scheduled)
    assert backlog.status == "queued"
    assert scheduled.status == "sent"
    assert [m.to for m in sender.sent] == [(scheduled.to_email,)]


def test_a_scheduled_reminder_stamps_the_last_reminder(db: Session) -> None:
    rs = _due_reminder(db, "item2-reminder")
    scheduled_events.observe_scheduled_events(db, rs, build_invite_url=_builder())
    invitation = db.execute(select(Invitation).where(Invitation.session_id == rs.id)).scalar_one()
    before = invitation.last_reminder_at
    sender = FakeAppMailer(mailbox=MAILBOX)
    assert _dispatch.dispatch_scheduled(db, AppMailTransport(sender)) == 1
    db.refresh(invitation)
    assert invitation.last_reminder_at is not None and invitation.last_reminder_at != before
    reminder = next(r for r in _rows(db, rs) if r.kind == "reminder")
    assert reminder.status == "sent"


def test_a_row_whose_session_closed_fails_with_the_reason(db: Session) -> None:
    rs = _queued_invites(db, "item2-closed")
    rs.status = lifecycle.SessionStatus.expired.value
    db.commit()
    sender = FakeAppMailer(mailbox=MAILBOX)
    assert _dispatch.dispatch_scheduled(db, AppMailTransport(sender)) == 0
    [row] = _rows(db, rs)
    assert (row.status, row.error_message) == ("failed", _dispatch.SESSION_CLOSED_MESSAGE)
    assert sender.sent == []


def test_a_row_for_a_reviewer_closed_early_fails_with_the_reason(db: Session) -> None:
    rs = _queued_invites(db, "item2-closed-early")
    [row] = _rows(db, rs)
    assert row.reviewer is not None
    row.reviewer.closed_early_at = datetime.now(UTC)
    db.commit()
    assert _dispatch.dispatch_scheduled(db, AppMailTransport(FakeAppMailer(MAILBOX))) == 0
    db.refresh(row)
    assert (row.status, row.error_message) == ("failed", _dispatch.REVIEWER_CLOSED_MESSAGE)


def test_a_refused_send_fails_the_row_and_leaves_the_invitation_pending(db: Session) -> None:
    rs = _queued_invites(db, "item2-refused")

    class Refusing:
        mailbox = MAILBOX

        def send_mail(self, message: AppMessage) -> AppReceipt:
            raise AppMailError("forbidden", step="send", status=403)

    assert _dispatch.dispatch_scheduled(db, AppMailTransport(Refusing())) == 0
    [row] = _rows(db, rs)
    assert row.status == "failed"
    invitation = db.execute(select(Invitation).where(Invitation.session_id == rs.id)).scalar_one()
    assert invitation.status == "pending"


def test_the_reply_to_is_whoever_last_set_that_schedule(db: Session) -> None:
    rs = _queued_invites(db, "item2-reply-to")
    setter = User(email="setter@example.edu", display_name="Setter")
    db.add(setter)
    db.flush()
    audit.write_event(
        db,
        event_type="session.invite_schedule_updated",
        summary="schedule",
        actor_user_id=setter.id,
        session=rs,
        payload=audit.changes({"invite_offsets": [None, ["-P2D"]]}),
    )
    db.commit()
    sender = FakeAppMailer(mailbox=MAILBOX)
    _dispatch.dispatch_scheduled(db, AppMailTransport(sender))
    assert [m.reply_to for m in sender.sent] == ["setter@example.edu"]


def test_the_clock_queues_and_sends_in_one_pass(db: Session) -> None:
    rs = _due_invites(db, "item2-pass", reviewers=1)
    sender = FakeAppMailer(mailbox=MAILBOX)
    _clock.run_pass(
        _factory(db),
        now=datetime.now(UTC),
        build_invite_url=_builder(),
        transport=AppMailTransport(sender),
    )
    [row] = _rows(db, rs)
    assert row.status == "sent" and len(sender.sent) == 1


def test_with_sending_off_the_clock_sends_nothing(
    db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    rs = _queued_invites(db, "item2-off")
    monkeypatch.setattr(settings, "scheduled_send", False)
    sender = FakeAppMailer(mailbox=MAILBOX)
    _clock.run_pass(
        _factory(db),
        now=datetime.now(UTC) + timedelta(minutes=1),
        build_invite_url=_builder(),
        transport=AppMailTransport(sender),
    )
    assert sender.sent == []
    assert [r.status for r in _rows(db, rs)] == ["queued"]


def test_a_pass_sends_at_most_its_limit(db: Session) -> None:
    rs = _queued_invites(db, "item2-limit", reviewers=3)
    sender = FakeAppMailer(mailbox=MAILBOX)
    assert _dispatch.dispatch_scheduled(db, AppMailTransport(sender), limit=2) == 2
    assert sorted(r.status for r in _rows(db, rs)) == ["queued", "sent", "sent"]


# --- the cumulative read's findings (diff-reviewer on Item 2) ---------------------


def test_a_regenerate_during_the_send_stamps_nothing(db: Session) -> None:
    """The delivered link is dead, so the invitation must not read Sent."""
    from app.services import invitations as invitations_service

    rs = _queued_invites(db, "item2-regenerate")
    invitation = db.execute(select(Invitation).where(Invitation.session_id == rs.id)).scalar_one()

    class RegeneratingMailer(FakeAppMailer):
        def send_mail(self, message: AppMessage, trace: object = None) -> AppReceipt:
            invitation.token_hash = invitations_service.hash_token("rotated")
            db.flush()
            return super().send_mail(message)

    assert _dispatch.dispatch_scheduled(db, AppMailTransport(RegeneratingMailer(MAILBOX))) == 1
    db.refresh(invitation)
    assert invitation.status == "pending"


def test_a_lost_stamp_is_made_on_the_next_batch(db: Session) -> None:
    rs = _queued_invites(db, "item2-restamp")
    [row] = _rows(db, rs)
    row.status = "sent"  # sent, but the stamp never landed
    db.commit()
    _dispatch.dispatch_scheduled(db, AppMailTransport(FakeAppMailer(MAILBOX)))
    invitation = db.execute(select(Invitation).where(Invitation.session_id == rs.id)).scalar_one()
    assert invitation.status == "sent"


def test_a_row_mid_send_keeps_a_later_entry_from_queuing_again(db: Session) -> None:
    from app.services import invitations as invitations_service

    rs = _queued_invites(db, "item2-sending")
    [row] = _rows(db, rs)
    row.status = "sending"
    db.commit()
    assert row.invitation_id in invitations_service.awaiting_dispatch_invitation_ids(db, rs.id)


def test_a_refused_row_is_recorded(db: Session) -> None:
    rs = _queued_invites(db, "item2-refused-audit")
    rs.status = lifecycle.SessionStatus.expired.value
    db.commit()
    _dispatch.dispatch_scheduled(db, AppMailTransport(FakeAppMailer(MAILBOX)))
    failed = db.execute(
        select(AuditEvent).where(
            AuditEvent.session_id == rs.id, AuditEvent.event_type == "email.send_failed"
        )
    ).scalar_one()
    assert detail_of(failed)["reason"] == _dispatch.SESSION_CLOSED_MESSAGE


def test_one_failing_row_does_not_stop_the_batch(db: Session) -> None:
    rs = _queued_invites(db, "item2-one-fails", reviewers=2)

    class FlakyMailer(FakeAppMailer):
        calls = 0

        def send_mail(self, message: AppMessage, trace: object = None) -> AppReceipt:
            FlakyMailer.calls += 1
            if FlakyMailer.calls == 1:
                raise RuntimeError("socket closed")
            return super().send_mail(message)

    assert _dispatch.dispatch_scheduled(db, AppMailTransport(FlakyMailer(MAILBOX))) == 1
    assert sorted(r.status for r in _rows(db, rs)) == ["sending", "sent"]


def test_a_set_stop_sends_nothing(db: Session) -> None:
    import threading

    rs = _queued_invites(db, "item2-stop")
    stop = threading.Event()
    stop.set()
    sender = FakeAppMailer(MAILBOX)
    assert _dispatch.dispatch_scheduled(db, AppMailTransport(sender), stop=stop) == 0
    assert [r.status for r in _rows(db, rs)] == ["queued"]


def test_the_clock_marks_what_it_sends_as_its_own(db: Session) -> None:
    rs = _due_invites(db, "item2-fired-by", reviewers=1)
    _clock.run_pass(
        _factory(db),
        now=datetime.now(UTC),
        build_invite_url=_builder(),
        transport=AppMailTransport(FakeAppMailer(MAILBOX)),
    )
    sent = db.execute(
        select(AuditEvent).where(
            AuditEvent.session_id == rs.id, AuditEvent.event_type == "email.sent"
        )
    ).scalar_one()
    assert detail_of(sent)["context"]["fired_by"] == "clock"


def test_a_reminder_that_falls_back_to_an_invitation_stamps_both(db: Session) -> None:
    """No invitation email yet, so the reminder pass queues an invitation
    under its reminder key; sent, it stamps the invitation and the
    reminder."""
    rs = _due_invites(db, "item2-fallback", reviewers=1)
    rs.invite_offsets = None
    rs.scheduled_activate_at = None
    rs.status = lifecycle.SessionStatus.ready.value
    rs.deadline = datetime.now(UTC) + timedelta(days=1)
    rs.reminder_offsets = ["-P2D"]
    db.commit()
    scheduled_events.observe_scheduled_events(db, rs, build_invite_url=_builder())
    [row] = _rows(db, rs)
    assert row.kind == "invitation" and (row.correlation_id or "").startswith("scheduled-reminder:")
    assert _dispatch.dispatch_scheduled(db, AppMailTransport(FakeAppMailer(MAILBOX))) == 1
    invitation = db.execute(select(Invitation).where(Invitation.session_id == rs.id)).scalar_one()
    assert invitation.status == "sent" and invitation.last_reminder_at is not None


# --- Codex on #4408 ---------------------------------------------------------------


def test_a_delivered_invitation_whose_stamp_is_lost_is_not_queued_again(db: Session) -> None:
    """A second invite entry comes due before the clock re-stamps: it must
    not queue the invitation again and rotate the delivered link."""
    rs = _queued_invites(db, "item2-delivered")
    [row] = _rows(db, rs)
    row.status = "sent"  # sent, stamp lost
    db.commit()
    invitation = db.execute(select(Invitation).where(Invitation.session_id == rs.id)).scalar_one()
    token_before = invitation.token_hash
    rs.invite_offsets = ["-P2D", "-P3D"]
    db.commit()
    scheduled_events.observe_scheduled_events(db, rs, build_invite_url=_builder())
    db.refresh(invitation)
    assert invitation.token_hash == token_before
    assert len(_rows(db, rs)) == 1


def test_a_reminder_sent_across_a_regenerate_stamps_no_reminder(db: Session) -> None:
    from app.services import invitations as invitations_service

    rs = _due_reminder(db, "item2-reminder-regenerate")
    scheduled_events.observe_scheduled_events(db, rs, build_invite_url=_builder())
    invitation = db.execute(select(Invitation).where(Invitation.session_id == rs.id)).scalar_one()

    class RegeneratingMailer(FakeAppMailer):
        def send_mail(self, message: AppMessage, trace: object = None) -> AppReceipt:
            invitation.token_hash = invitations_service.hash_token("rotated")
            invitation.last_reminder_at = None
            db.flush()
            return super().send_mail(message)

    _dispatch.dispatch_scheduled(db, AppMailTransport(RegeneratingMailer(MAILBOX)))
    db.refresh(invitation)
    assert invitation.last_reminder_at is None


# --- Codex on #4408, second read -------------------------------------------------


def test_an_old_reminder_row_is_backlog_and_never_sent(db: Session) -> None:
    rs = _queued_invites(db, "item2-legacy-reminder")
    old = EmailOutbox(
        session_id=rs.id,
        kind="reminder",
        to_email="old@example.edu",
        subject="old",
        body="old",
        status="queued",
        correlation_id=f"reminder:{rs.id}:1:0",
    )
    db.add(old)
    db.commit()
    sender = FakeAppMailer(MAILBOX)
    _dispatch.dispatch_scheduled(db, AppMailTransport(sender))
    db.refresh(old)
    assert old.status == "queued"
    assert all(m.to != ("old@example.edu",) for m in sender.sent)


def test_a_reviewer_made_inactive_while_queued_is_not_sent(db: Session) -> None:
    rs = _queued_invites(db, "item2-inactive")
    [row] = _rows(db, rs)
    assert row.reviewer is not None
    row.reviewer.status = "inactive"
    db.commit()
    sender = FakeAppMailer(MAILBOX)
    assert _dispatch.dispatch_scheduled(db, AppMailTransport(sender)) == 0
    db.refresh(row)
    assert (row.status, row.error_message) == ("failed", _dispatch.REVIEWER_GONE_MESSAGE)
    assert sender.sent == []


def test_a_row_detached_from_a_deleted_reviewer_is_not_sent(db: Session) -> None:
    """Codex on cordware#245: deleting the reviewer detaches the queued
    row rather than deleting it; the dispatcher must not send it."""
    rs = _queued_invites(db, "item2-detached")
    [row] = _rows(db, rs)
    assert row.reviewer_id is not None
    invitations_service.detach_outbox(
        db, session_id=rs.id, reviewer_ids=[row.reviewer_id], reviewers_deleted=True
    )
    db.commit()
    db.refresh(row)
    assert row.reviewer is None
    sender = FakeAppMailer(MAILBOX)
    assert _dispatch.dispatch_scheduled(db, AppMailTransport(sender)) == 0
    db.refresh(row)
    assert (row.status, row.error_message) == ("failed", _dispatch.REVIEWER_GONE_MESSAGE)
    assert sender.sent == []


def test_a_lost_reminder_stamp_is_recovered(db: Session) -> None:
    rs = _due_reminder(db, "item2-reminder-restamp")
    scheduled_events.observe_scheduled_events(db, rs, build_invite_url=_builder())
    reminder = next(r for r in _rows(db, rs) if r.kind == "reminder")
    sent_at = datetime.now(UTC) - timedelta(minutes=5)
    reminder.status = "sent"  # sent, stamp lost
    reminder.sent_at = sent_at
    db.commit()
    invitation = db.execute(select(Invitation).where(Invitation.session_id == rs.id)).scalar_one()
    _dispatch.dispatch_scheduled(db, AppMailTransport(FakeAppMailer(MAILBOX)))
    db.refresh(invitation)
    assert invitation.last_reminder_at is not None
    got = invitation.last_reminder_at
    got = got if got.tzinfo else got.replace(tzinfo=UTC)
    assert abs(got - sent_at) < timedelta(seconds=1)


# --- Codex on #4408, third read ---------------------------------------------------


def test_a_session_closed_mid_batch_stops_the_rest(db: Session) -> None:
    rs = _queued_invites(db, "item2-closed-mid-batch", reviewers=2)

    class ClosingMailer(FakeAppMailer):
        def send_mail(self, message: AppMessage, trace: object = None) -> AppReceipt:
            receipt = super().send_mail(message)
            # Another request reverts the session while the first send runs.
            db.execute(
                update(ReviewSession)
                .where(ReviewSession.id == rs.id)
                .values(status=lifecycle.SessionStatus.expired.value)
                .execution_options(synchronize_session=False)
            )
            return receipt

    sender = ClosingMailer(MAILBOX)
    assert _dispatch.dispatch_scheduled(db, AppMailTransport(sender)) == 1
    assert sorted(r.status for r in _rows(db, rs)) == ["failed", "sent"]


def test_a_reminder_without_a_link_still_stamps(db: Session) -> None:
    rs = _due_reminder(db, "item2-no-link")
    scheduled_events.observe_scheduled_events(db, rs, build_invite_url=_builder())
    reminder = next(r for r in _rows(db, rs) if r.kind == "reminder")
    reminder.body = "Please finish your review."  # a template with no $invite_url
    db.commit()
    assert _dispatch.dispatch_scheduled(db, AppMailTransport(FakeAppMailer(MAILBOX))) == 1
    invitation = db.execute(select(Invitation).where(Invitation.session_id == rs.id)).scalar_one()
    assert invitation.last_reminder_at is not None


def test_a_reviewer_who_submitted_while_queued_gets_no_reminder(
    db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.services import monitoring

    rs = _due_reminder(db, "item2-submitted")
    scheduled_events.observe_scheduled_events(db, rs, build_invite_url=_builder())
    monkeypatch.setattr(monitoring, "per_reviewer_progress", lambda _db, _rs: [])
    sender = FakeAppMailer(MAILBOX)
    _dispatch.dispatch_scheduled(db, AppMailTransport(sender))
    reminder = next(r for r in _rows(db, rs) if r.kind == "reminder")
    assert (reminder.status, reminder.error_message) == (
        "failed",
        _dispatch.REVIEWER_DONE_MESSAGE,
    )
    assert sender.sent == []


def test_an_invitation_opened_before_the_stamp_still_gets_its_send_time(db: Session) -> None:
    """Codex on #4408, fourth read: opened through the queued link before
    the dispatch, the invitation keeps ``opened`` and gains ``sent_at``."""
    rs = _queued_invites(db, "item2-opened-first")
    invitation = db.execute(select(Invitation).where(Invitation.session_id == rs.id)).scalar_one()
    opened_at = datetime.now(UTC) - timedelta(minutes=1)
    invitation.status = "opened"
    invitation.opened_at = opened_at
    db.commit()
    assert _dispatch.dispatch_scheduled(db, AppMailTransport(FakeAppMailer(MAILBOX))) == 1
    db.refresh(invitation)
    assert invitation.status == "opened" and invitation.opened_at is not None
    assert invitation.sent_at is not None
    sent = db.execute(
        select(AuditEvent).where(
            AuditEvent.session_id == rs.id, AuditEvent.event_type == "invitation.sent"
        )
    ).scalar_one()
    assert detail_of(sent)["context"]["trigger"] == "scheduled"


# --- findings M1, L1 and L2 (2026-12-23) --------------------------------------------


def _send(db: Session, now: datetime | None = None) -> list[AppMessage]:
    sender = FakeAppMailer(mailbox=MAILBOX)
    _dispatch.dispatch_scheduled(db, AppMailTransport(sender), now=now)
    return sender.sent


@pytest.mark.parametrize("queue", ["invite", "reminder"])
def test_a_waiting_email_goes_to_the_address_and_end_as_they_are_now(
    db: Session, queue: str
) -> None:
    if queue == "invite":
        rs = _queued_invites(db, "item2-fresh-invite")
    else:
        rs = _due_reminder(db, "item2-fresh-reminder")
        scheduled_events.observe_scheduled_events(db, rs, build_invite_url=_builder())
    row = _dispatch.scheduled_rows(db)[-1]
    old_address, old_body = row.to_email, row.body
    link = invitations_service.row_token_hash(row)
    assert row.reviewer is not None and link is not None
    row.reviewer.email = "corrected@example.edu"
    rs.deadline = datetime(2031, 5, 6, 9, 0, tzinfo=UTC)
    db.commit()

    [message] = _send(db)
    assert message.to == ("corrected@example.edu",) and old_address not in message.to
    assert "2031-05-06" in message.body and "2031-05-06" not in old_body
    db.refresh(row)
    assert (row.status, row.to_email, row.body) == (
        "sent",
        "corrected@example.edu",
        message.body,
    )
    assert invitations_service.row_token_hash(row) == link


def test_a_reminder_without_a_link_takes_it_when_the_template_now_has_one(db: Session) -> None:
    rs = _due_reminder(db, "item2-fresh-link")
    rs.email_template_overrides = {"reminder_body": "No link here."}
    db.commit()
    scheduled_events.observe_scheduled_events(db, rs, build_invite_url=_builder())
    rs.email_template_overrides = {"reminder_body": "Go to $invite_url now."}
    db.commit()
    [message] = _send(db)
    assert "/me/invite/" in message.body and "$invite_url" not in message.body


def test_a_waiting_invitation_is_held_in_draft_and_goes_once_prepared_again(db: Session) -> None:
    rs = _queued_invites(db, "item2-draft-waits", reviewers=2)
    rs.status = lifecycle.SessionStatus.draft.value
    db.commit()
    assert _send(db) == []
    assert [r.status for r in _rows(db, rs)] == ["queued", "queued"]
    rs.status = lifecycle.SessionStatus.validated.value
    db.commit()
    assert len(_send(db)) == 2


def test_invitations_held_in_draft_do_not_hold_up_another_session(db: Session) -> None:
    held = _queued_invites(db, "item2-held", reviewers=2)
    held.status = lifecycle.SessionStatus.draft.value
    db.commit()
    _queued_invites(db, "item2-not-held")
    sender = FakeAppMailer(mailbox=MAILBOX)
    assert _dispatch.dispatch_scheduled(db, AppMailTransport(sender), limit=1) == 1


def test_a_reminder_in_a_draft_fails(db: Session) -> None:
    rs = _due_reminder(db, "item2-draft-reminder")
    scheduled_events.observe_scheduled_events(db, rs, build_invite_url=_builder())
    row = _dispatch.scheduled_rows(db)[-1]
    rs.status = lifecycle.SessionStatus.draft.value
    db.commit()
    assert _send(db) == []
    db.refresh(row)
    assert (row.status, row.error_message) == ("failed", _dispatch.SESSION_CLOSED_MESSAGE)


def test_an_invitation_held_past_a_moved_start_leaves_it_to_the_entry_ahead(db: Session) -> None:
    rs = _queued_invites(db, "item2-start-moved")
    now = datetime.now(UTC)
    rs.scheduled_activate_at = now + timedelta(days=30)
    rs.invite_offsets = ["-P3D"]
    db.commit()
    assert _send(db) == []
    [row] = _rows(db, rs)
    assert (row.status, row.error_message) == ("failed", _dispatch.START_MOVED_MESSAGE)
    # And the entry ahead does queue it, and it goes.
    later = now + timedelta(days=27, minutes=1)
    scheduled_events.observe_scheduled_events(db, rs, now=later, build_invite_url=_builder())
    assert len(_send(db, now=later)) == 1


def test_a_second_entry_ahead_on_the_same_start_does_not_stop_the_first(db: Session) -> None:
    rs = _queued_invites(db, "item2-second-entry")
    rs.invite_offsets = [*(rs.invite_offsets or []), "-PT1M"]
    db.commit()
    assert len(_send(db)) == 1


def test_an_invitation_waiting_when_auto_send_is_turned_off_is_not_sent(db: Session) -> None:
    rs = _queued_invites(db, "item2-turned-off")
    rs.invite_offsets = None
    db.commit()
    assert _send(db) == []
    [row] = _rows(db, rs)
    assert (row.status, row.error_message) == ("failed", _dispatch.UNSCHEDULED_MESSAGE)


def test_an_invitation_waiting_goes_though_start_was_cleared(db: Session) -> None:
    """A scheduled activation that finds the session in draft clears Start."""
    rs = _queued_invites(db, "item2-start-cleared")
    rs.scheduled_activate_at = None
    db.commit()
    assert len(_send(db)) == 1


def test_an_unrecorded_entry_already_due_on_the_new_start_does_not_refuse(db: Session) -> None:
    rs = _queued_invites(db, "item2-due-unrecorded")
    rs.scheduled_activate_at = datetime.now(UTC) + timedelta(days=2)
    rs.invite_offsets = ["-P3D", "-P1D"]
    db.commit()
    assert len(_send(db)) == 1


def test_a_link_written_against_another_url_is_not_doubled(db: Session) -> None:
    rs = _due_invites(db, "item2-tight-links", reviewers=1)
    rs.email_template_overrides = {"invitation_body": "[$invite_url]($invite_url)"}
    db.commit()
    scheduled_events.observe_scheduled_events(db, rs, build_invite_url=_builder())
    [row] = _rows(db, rs)
    queued = row.body
    [message] = _send(db)
    assert message.body == queued and message.body.count("/me/invite/") == 2
