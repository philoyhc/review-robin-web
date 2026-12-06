"""Segment 14G Item 1: the clock queues on time.

The clock builds invite links from the host's public base URL; a due
invite or reminder entry that raises retries up to activation's cap and
then gives up for good; a scheduled send is recorded as queued, not
sent, until a send of its row (findings N10); System Status says where
the links point and lists the entries that gave up."""

from __future__ import annotations

from collections.abc import Callable
from contextlib import nullcontext
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import AuditEvent, EmailOutbox, Invitation, ReviewSession
from app.services import invitations as invitations_service
from app.services import scheduled_events, system_status
from app.services import session_lifecycle as lifecycle
from app.services.scheduled_events import _clock, _entry_retry, _invites, _reminders
from app.web import views

from ._lookups import detail_of
from .test_scheduled_invites import (
    _generate_invitations,
    _operator,
    _seed_session_with_reviewers,
)

BASE = "https://cordware.example.edu/reviewrobin"


def _factory(db: Session) -> Callable[[], nullcontext[Session]]:
    return lambda: nullcontext(db)


def _events(db: Session, rs: ReviewSession, event_type: str) -> list[AuditEvent]:
    return list(
        db.execute(
            select(AuditEvent)
            .where(AuditEvent.session_id == rs.id, AuditEvent.event_type == event_type)
            .order_by(AuditEvent.id)
        ).scalars()
    )


def _due_invites(db: Session, code: str, reviewers: int = 2) -> ReviewSession:
    """A validated session with invitations generated and one invite
    entry due now (a day before a Start a day ahead)."""
    rs = _seed_session_with_reviewers(db, code, reviewer_count=reviewers)
    rs.status = lifecycle.SessionStatus.validated.value
    db.commit()
    _generate_invitations(db, rs, _operator(db, rs))
    rs.scheduled_activate_at = datetime.now(UTC) + timedelta(days=1)
    rs.invite_offsets = ["-P2D"]
    db.commit()
    return rs


def _builder() -> Callable[[str], str]:
    build = _clock.invite_url_builder(
        BASE + "/", lambda name, **params: f"/me/invite/{params['token']}"
    )
    assert build is not None
    return build


# --- the origin and the builder ----------------------------------------------


def test_the_builder_joins_the_base_url_and_the_route() -> None:
    assert _builder()("tok") == f"{BASE}/me/invite/tok"
    assert _clock.invite_url_builder(None, lambda *a, **k: "/x") is None
    assert _clock.invite_url_builder("", lambda *a, **k: "/x") is None


def test_the_clock_queues_a_due_invitation_with_an_absolute_link(db: Session) -> None:
    rs = _due_invites(db, "item1-clock")
    _clock.run_pass(_factory(db), now=datetime.now(UTC), build_invite_url=_builder())
    rows = list(db.execute(select(EmailOutbox).where(EmailOutbox.session_id == rs.id)).scalars())
    assert len(rows) == 2
    assert all(row.status == "queued" and f"{BASE}/me/invite/" in row.body for row in rows)
    assert len(_events(db, rs, "session.scheduled_invites_fired")) == 1


def test_the_lifespan_hands_the_clock_a_builder_from_the_mounts_base_url(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import threading
    import time

    from fastapi.testclient import TestClient

    from app.config import settings
    from app.main import create_app

    seen: list[str | None] = []

    def fake_pass(
        factory: object,
        *,
        now: object = None,
        stop: threading.Event | None = None,
        build_invite_url: Callable[[str], str] | None = None,
        **_kwargs: object,
    ) -> int:
        seen.append(build_invite_url("tok") if build_invite_url else None)
        return 0

    monkeypatch.setattr(settings, "scheduler_interval_seconds", 0.05)
    monkeypatch.setattr(_clock, "run_pass", fake_pass)
    app = create_app()
    app.state.public_base_url = BASE
    with TestClient(app):
        deadline = time.monotonic() + 5
        while not seen and time.monotonic() < deadline:
            time.sleep(0.02)
        assert _clock.clock_status().invite_links_base == BASE
    assert seen and seen[0] is not None
    assert seen[0].startswith(f"{BASE}/") and seen[0].endswith("/tok")


# --- the retry cap -------------------------------------------------------------


def test_a_failing_invite_entry_retries_then_gives_up_for_good(
    db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    rs = _due_invites(db, "item1-invite-retry")

    def boom(*args: object, **kwargs: object) -> int:
        raise RuntimeError("render failed")

    monkeypatch.setattr(_invites, "_dispatch_pending_invitations", boom)
    for _ in range(_entry_retry.ENTRY_MAX_RETRIES + 2):
        scheduled_events.observe_scheduled_events(db, rs, build_invite_url=_builder())

    retries = _events(db, rs, "session.scheduled_invites_retry")
    assert [detail_of(r)["context"]["attempt"] for r in retries] == [1, 2, 3]
    gave_up = _events(db, rs, "session.scheduled_invites_failed_persistent")
    assert len(gave_up) == 1
    context = detail_of(gave_up[0])["context"]
    assert context["offset_index"] == 0 and context["attempts"] == 4
    assert "render failed" in detail_of(gave_up[0])["reason"]
    # Consumed: nothing queued, and the entry is not tried again.
    assert db.execute(select(EmailOutbox).where(EmailOutbox.session_id == rs.id)).first() is None
    assert len(_events(db, rs, "session.scheduled_invites_retry")) == 3


def test_a_moved_start_gives_the_entry_a_fresh_count(
    db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    rs = _due_invites(db, "item1-invite-moved")

    def boom(*args: object, **kwargs: object) -> int:
        raise RuntimeError("render failed")

    monkeypatch.setattr(_invites, "_dispatch_pending_invitations", boom)
    for _ in range(2):
        scheduled_events.observe_scheduled_events(db, rs, build_invite_url=_builder())
    rs.scheduled_activate_at = datetime.now(UTC) + timedelta(days=1, hours=1)
    db.commit()
    scheduled_events.observe_scheduled_events(db, rs, build_invite_url=_builder())
    retries = _events(db, rs, "session.scheduled_invites_retry")
    assert [detail_of(r)["context"]["attempt"] for r in retries] == [1, 2, 1]


def test_a_failing_reminder_entry_gives_up_too(
    db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    rs = _due_invites(db, "item1-reminder-retry", reviewers=1)
    rs.invite_offsets = None
    rs.scheduled_activate_at = None
    rs.status = lifecycle.SessionStatus.ready.value
    rs.deadline = datetime.now(UTC) + timedelta(days=1)
    rs.reminder_offsets = ["-P2D"]
    db.commit()

    def boom(*args: object, **kwargs: object) -> int:
        raise RuntimeError("outbox write failed")

    monkeypatch.setattr(_reminders, "_dispatch_scheduled_reminders", boom)
    for _ in range(_entry_retry.ENTRY_MAX_RETRIES + 2):
        scheduled_events.observe_scheduled_events(db, rs, build_invite_url=_builder())
    assert len(_events(db, rs, "session.scheduled_reminders_retry")) == 3
    assert len(_events(db, rs, "session.scheduled_reminders_failed_persistent")) == 1
    assert _events(db, rs, "session.scheduled_reminders_fired") == []

    due = system_status.due_next(db)
    assert [item.session_id for item in due.failed_sends] == [rs.id]


# --- queued, not sent (findings N10) ------------------------------------------


def test_a_second_entry_does_not_queue_an_invitation_still_waiting(db: Session) -> None:
    rs = _due_invites(db, "item1-awaiting", reviewers=1)
    scheduled_events.observe_scheduled_events(db, rs, build_invite_url=_builder())
    rs.invite_offsets = ["-P2D", "-P3D"]
    db.commit()
    scheduled_events.observe_scheduled_events(db, rs, build_invite_url=_builder())
    fired = _events(db, rs, "session.scheduled_invites_fired")
    assert [detail_of(row)["counts"]["sent"] for row in fired] == [1, 0]
    rows = list(db.execute(select(EmailOutbox).where(EmailOutbox.session_id == rs.id)).scalars())
    assert [row.status for row in rows] == ["queued"]


def test_an_operator_send_replaces_a_queued_scheduled_row(db: Session) -> None:
    rs = _due_invites(db, "item1-replaced", reviewers=1)
    scheduled_events.observe_scheduled_events(db, rs, build_invite_url=_builder())
    invitation = db.execute(select(Invitation).where(Invitation.session_id == rs.id)).scalar_one()
    assert invitation.status == "pending"
    reviewer = invitation.reviewer
    assert reviewer is not None
    invitations_service.send_invitation(
        db,
        invitation=invitation,
        review_session=rs,
        reviewer=reviewer,
        user=_operator(db, rs),
        build_invite_url=_builder(),
    )
    rows = list(
        db.execute(
            select(EmailOutbox).where(EmailOutbox.session_id == rs.id).order_by(EmailOutbox.id)
        ).scalars()
    )
    assert [r.status for r in rows] == ["failed", "queued"]
    assert rows[0].error_message == invitations_service.REPLACED_MESSAGE
    db.refresh(invitation)
    assert invitation.status == "sent"


# --- System Status ---------------------------------------------------------------


def test_system_status_says_where_the_clock_links_point() -> None:
    status = _clock.ClockStatus(since=datetime.now(UTC), invite_links_base=BASE)
    assert views.clock_card(status, interval_setting=120).invite_links_label == f"From {BASE}"
    unset = _clock.ClockStatus(since=datetime.now(UTC), running=True)
    label = views.clock_card(unset, interval_setting=120).invite_links_label
    assert "CORDWARE_PUBLIC_ORIGIN" in label


# --- review follow-ups (diff-reviewer on Item 1) --------------------------------


def _due_reminder(db: Session, code: str) -> ReviewSession:
    """A ready session with a reminder entry due now and an invitation
    already sent to its one reviewer (so the reminder reuses the link)."""
    rs = _due_invites(db, code, reviewers=1)
    scheduled_events.observe_scheduled_events(db, rs, build_invite_url=_builder())
    invitation = db.execute(select(Invitation).where(Invitation.session_id == rs.id)).scalar_one()
    reviewer = invitation.reviewer
    assert reviewer is not None
    invitations_service.send_invitation(
        db,
        invitation=invitation,
        review_session=rs,
        reviewer=reviewer,
        user=_operator(db, rs),
        build_invite_url=_builder(),
    )
    rs.invite_offsets = None
    rs.scheduled_activate_at = None
    rs.status = lifecycle.SessionStatus.ready.value
    rs.deadline = datetime.now(UTC) + timedelta(days=1)
    rs.reminder_offsets = ["-P2D"]
    db.commit()
    return rs


def test_the_clock_queues_a_due_reminder_and_leaves_its_stamp(db: Session) -> None:
    rs = _due_reminder(db, "item1-clock-reminder")
    invitation = db.execute(select(Invitation).where(Invitation.session_id == rs.id)).scalar_one()
    before = invitation.last_reminder_at
    _clock.run_pass(_factory(db), now=datetime.now(UTC), build_invite_url=_builder())
    reminders = list(
        db.execute(
            select(EmailOutbox).where(
                EmailOutbox.session_id == rs.id, EmailOutbox.kind == "reminder"
            )
        ).scalars()
    )
    assert len(reminders) == 1 and f"{BASE}/me/invite/" in reminders[0].body
    assert len(_events(db, rs, "session.scheduled_reminders_fired")) == 1
    db.refresh(invitation)
    assert invitation.last_reminder_at == before  # queued, not sent


def test_the_clock_picks_a_due_send_only_when_it_can_build_links(db: Session) -> None:
    rs = _due_invites(db, "item1-pick")
    now = datetime.now(UTC)
    assert rs.id not in _clock.due_session_ids(db, now=now)
    assert rs.id in _clock.due_session_ids(db, now=now, include_sends=True)


def test_an_invite_retry_holds_back_the_start_on_the_clock(
    db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Once Start has passed, a failing invite entry's spacing still holds:
    the Start pick waits for it too."""
    rs = _due_invites(db, "item1-spacing")

    def boom(*args: object, **kwargs: object) -> int:
        raise RuntimeError("render failed")

    monkeypatch.setattr(_invites, "_dispatch_pending_invitations", boom)
    scheduled_events.observe_scheduled_events(db, rs, build_invite_url=_builder())
    rs.scheduled_activate_at = datetime.now(UTC) - timedelta(minutes=1)
    rs.invite_offsets = ["-PT2M"]
    db.commit()
    now = datetime.now(UTC)
    # The retry is on the old anchor, but spacing reads the latest retry.
    assert rs.id not in _clock.due_session_ids(db, now=now, include_sends=True)
    later = now + _clock.RETRY_SPACING + timedelta(seconds=1)
    assert rs.id in _clock.due_session_ids(db, now=later, include_sends=True)


def test_an_invite_entry_that_gave_up_no_longer_holds_activation(
    db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    rs = _due_invites(db, "item1-activates")

    def boom(*args: object, **kwargs: object) -> int:
        raise RuntimeError("render failed")

    monkeypatch.setattr(_invites, "_dispatch_pending_invitations", boom)
    rs.scheduled_activate_at = datetime.now(UTC) - timedelta(minutes=1)
    rs.invite_offsets = ["-PT2M"]
    db.commit()
    for _ in range(_entry_retry.ENTRY_MAX_RETRIES):
        scheduled_events.observe_scheduled_events(db, rs, build_invite_url=_builder())
        db.refresh(rs)
        assert not lifecycle.is_ready(rs)  # held while the entry retries
    scheduled_events.observe_scheduled_events(db, rs, build_invite_url=_builder())
    db.refresh(rs)
    assert len(_events(db, rs, "session.scheduled_invites_failed_persistent")) == 1
    assert lifecycle.is_ready(rs)


def test_the_status_label_when_the_clock_is_not_running() -> None:
    status = _clock.ClockStatus(since=datetime.now(UTC), running=False)
    label = views.clock_card(status, interval_setting=0).invite_links_label
    assert label == "None while the clock is not running"
