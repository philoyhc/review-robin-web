"""The in-app clock (segment 14E): one pass over the sessions whose timed
steps are due, so they happen on time with no page view.

A pass fires what an operator set, and nothing else
(`guide/archive/interoperability.md` §2): a scheduled activation whose Start has
passed, the close of an open session past its end (End, or with no End,
Release from: ``session_lifecycle.review_end``), and the release window's
start and end stamps. With ``RRW_SCHEDULED_SEND`` on and an invite-URL
builder from the host's public base URL (segment 14G Item 1), it also
queues the invite and reminder entries that come due; it sends no mail
itself until 14G Item 2 dispatches what it queued.

The page-view trigger (``observe_scheduled_events_on_load``) stays as a
backstop. Both run the same services under the per-session lock, so a
step reached by both happens once; an event the clock writes carries
``context.fired_by = "clock"`` (``audit.fired_by``).

**One pass at a time.** On Postgres the pass takes a transaction-level
advisory lock on :data:`LOCK_KEY` and skips when another process holds
it. SQLite (local, tests) takes no lock: one process.

**What the clock last did** (segment 22G Item 1): :func:`clock_status`
returns a snapshot of this process's record, kept in memory and so reset
by a restart: whether the loop runs, the last pass, the last failure and
the counts since the process started. The Admin page's System Status tab
reads it.
"""

from __future__ import annotations

import asyncio
import dataclasses
import logging
import threading
from collections.abc import Callable
from contextlib import AbstractContextManager
from datetime import UTC, datetime, timedelta

from sqlalchemy import or_, select, text
from sqlalchemy.orm import Session

from app.db.models import AuditEvent, ReviewSession
from app.services import audit
from app.services import session_lifecycle as lifecycle
from app.services.email_send import AppMailTransport
from app.services.session_guard import SessionBusy

from ._release import STAMP_GRACE

_log = logging.getLogger(__name__)

#: RRW's own advisory-lock key for the clock's pass, so another mounted
#: application's clock never contends with it (segment 14E;
#: `guide/archive/interoperability.md` §2). The bytes of "RRWclock".
LOCK_KEY = 0x5252_5763_6C6F_636B


@dataclasses.dataclass
class ClockStatus:
    """What this process's clock has done since ``since``, the moment
    the process loaded it. ``running`` and ``interval_seconds`` are the
    loop's; every other field is the passes', whoever ran them.

    ``passes`` counts passes this process ran; ``held_elsewhere`` those
    skipped because another process held the lock (they leave
    ``last_pass_*`` as it was). ``busy_sessions`` counts sessions a pass
    left for the next one because a request held them; ``failures``
    counts sessions that raised, and passes that raised outright."""

    since: datetime
    running: bool = False
    interval_seconds: float | None = None
    passes: int = 0
    last_pass_started: datetime | None = None
    last_pass_finished: datetime | None = None
    last_pass_visited: int | None = None
    held_elsewhere: int = 0
    busy_sessions: int = 0
    failures: int = 0
    last_failure_at: datetime | None = None
    last_failure_type: str | None = None
    #: Where the clock's invite links point (segment 14G Item 1): the
    #: application's public base URL, or ``None`` when the host has no
    #: public origin, so the clock queues no invitation or reminder.
    invite_links_base: str | None = None

    def record_failure(self, exc: BaseException) -> None:
        self.failures += 1
        self.last_failure_at = datetime.now(UTC)
        self.last_failure_type = type(exc).__name__


# The live record, written by the pass's worker thread and the loop and
# read by a request's, so every access holds the lock.
_status_lock = threading.Lock()
_status = ClockStatus(since=datetime.now(UTC))


def invite_url_builder(
    base_url: str | None, url_path_for: Callable[..., object]
) -> Callable[[str], str] | None:
    """The clock's invite-link builder: the application's public base URL
    and the ``reviewer_invite`` route's path, as a page view's
    ``request.url_for`` would give; ``None`` with no base URL."""
    if not base_url:
        return None
    base = base_url.rstrip("/")

    def build(token: str) -> str:
        return f"{base}{url_path_for('reviewer_invite', token=token)}"

    return build


def clock_status() -> ClockStatus:
    """A copy of this process's clock record, safe to read at leisure."""
    with _status_lock:
        return dataclasses.replace(_status)


def _take_lock(db: Session) -> bool:
    """The pass's advisory lock: held to the end of the transaction on
    Postgres, always granted elsewhere."""
    if db.get_bind().dialect.name != "postgresql":
        return True
    return bool(
        db.execute(text("SELECT pg_try_advisory_xact_lock(:key)"), {"key": LOCK_KEY}).scalar()
    )


def due_session_ids(db: Session, *, now: datetime, include_sends: bool = False) -> list[int]:
    """Sessions with a timed step due: a scheduled Start that has passed,
    an open session past its end (End, or with no End, Release from), or
    a release-window moment crossed within ``STAMP_GRACE`` on an expired
    session (the window opens on no other). Archived sessions are left
    out.

    A Start whose last activation attempt failed within
    :data:`RETRY_SPACING` waits, so retries keep their spacing on the
    clock rather than spending all three in a few passes; the spacing
    holds back that Start only, never a deadline or release step due on
    the same session (Codex, #3579).

    ``include_sends`` adds the sessions with a scheduled invite or
    reminder entry due and not yet consumed (segment 14G Item 1): those
    fall before Start or End, so nothing above picks them. The clock
    asks for them only when it can build invite links and sending is on.
    An entry retried within :data:`RETRY_SPACING` waits, as a Start does."""
    since = now - STAMP_GRACE
    live = ReviewSession.status != lifecycle.SessionStatus.archived.value
    starts = db.execute(
        select(ReviewSession.id).where(live, ReviewSession.scheduled_activate_at <= now)
    ).scalars()
    others = db.execute(
        select(ReviewSession.id).where(
            live,
            or_(
                # An open session past its end, instruments open or not:
                # End, or with no End, Release from (`review_end`) closes
                # it (segment 14E).
                (ReviewSession.status == lifecycle.SessionStatus.ready.value)
                & or_(
                    ReviewSession.deadline <= now,
                    ReviewSession.deadline.is_(None) & (ReviewSession.responses_release_at <= now),
                ),
                (ReviewSession.status == lifecycle.SessionStatus.expired.value)
                & or_(
                    ReviewSession.responses_release_at.between(since, now),
                    ReviewSession.responses_release_until.between(since, now),
                ),
            ),
        )
    ).scalars()
    due = set(others)
    # A failing invite entry holds activation (``_observe_all``), so its
    # spacing holds back the Start too, or the clock would spend its
    # remaining attempts a pass apart once Start had passed (14G Item 1).
    due.update(
        i
        for i in starts
        if i not in due
        and not _retried_recently(db, i, now=now)
        and not (include_sends and _entry_retried_recently(db, i, "invite", now=now))
    )
    if include_sends:
        due.update(_sends_due(db, now=now) - due)
    return sorted(due)


#: The trigger states in which an invite or reminder entry can fire;
#: an entry in any other is skipped by the observer, so a session there
#: is worth a visit only while it holds an unconsumed due entry.
_SEND_STATES = (
    lifecycle.SessionStatus.validated.value,
    lifecycle.SessionStatus.ready.value,
)


def _sends_due(db: Session, *, now: datetime) -> set[int]:
    """Sessions with an invite or reminder entry due and not consumed on
    its anchor, whose last entry retry is not younger than
    :data:`RETRY_SPACING` (14G Item 1)."""
    # Here, not at the top: the trigger modules import the package root.
    from ._fired import fired_offsets
    from ._invites import _resolve_invite_fires
    from ._reminders import _resolve_reminder_fires

    candidates = db.execute(
        select(ReviewSession).where(
            ReviewSession.status.in_(_SEND_STATES),
            or_(
                ReviewSession.scheduled_activate_at.is_not(None)
                & ReviewSession.invite_offsets.is_not(None),
                ReviewSession.deadline.is_not(None) & ReviewSession.reminder_offsets.is_not(None),
            ),
        )
    ).scalars()
    found: set[int] = set()
    for rs in candidates:
        for kind, fires, anchor in (
            ("invite", _resolve_invite_fires(rs), rs.scheduled_activate_at),
            ("reminder", _resolve_reminder_fires(rs), rs.deadline),
        ):
            consumed = fired_offsets(db, rs, kind, anchor)
            if any(
                fire_at is not None and fire_at <= now and idx not in consumed
                for idx, _raw, fire_at in fires
            ) and not _entry_retried_recently(db, rs.id, kind, now=now):
                found.add(rs.id)
                break
    return found


def _entry_retried_recently(db: Session, session_id: int, kind: str, *, now: datetime) -> bool:
    from ._entry_retry import retry_event

    last = db.execute(
        select(AuditEvent.created_at)
        .where(AuditEvent.session_id == session_id, AuditEvent.event_type == retry_event(kind))
        .order_by(AuditEvent.id.desc())
        .limit(1)
    ).scalar()
    if last is None:
        return False
    if last.tzinfo is None:
        last = last.replace(tzinfo=UTC)
    return now - last < RETRY_SPACING


#: The least time between two activation attempts the clock makes after
#: a failure (segment 14E). The page-view trigger keeps its own pace.
RETRY_SPACING = timedelta(minutes=15)


def _retried_recently(db: Session, session_id: int, *, now: datetime) -> bool:
    """Whether this session's last scheduled-activation retry is younger
    than :data:`RETRY_SPACING`; true only for a session mid-retry."""
    last = db.execute(
        select(AuditEvent.created_at)
        .where(
            AuditEvent.session_id == session_id,
            AuditEvent.event_type == "session.scheduled_activation_retry",
        )
        .order_by(AuditEvent.id.desc())
        .limit(1)
    ).scalar()
    if last is None:
        return False
    if last.tzinfo is None:
        last = last.replace(tzinfo=UTC)
    return now - last < RETRY_SPACING


def run_pass(
    session_factory: Callable[[], AbstractContextManager[Session]],
    *,
    now: datetime | None = None,
    stop: threading.Event | None = None,
    build_invite_url: Callable[[str], str] | None = None,
    transport: AppMailTransport | None = None,
) -> int:
    """One pass of the clock. ``stop``, once set, ends the pass after the
    session in hand (shutdown). Returns how many sessions it visited, or
    ``-1`` when another process held the pass. A session that fails is
    logged and rolled back, and the pass goes on to the next.

    ``build_invite_url`` builds an absolute invite link from a raw token
    with no request (segment 14G Item 1): without it the invite and
    reminder triggers queue nothing, as before. ``transport`` sends what
    they queued as the notifications mailbox (14G Item 2,
    `_dispatch.dispatch_scheduled`), while sending is on; without it the
    rows wait."""
    # Imported here: the package's ``__init__`` imports this module.
    from app.services.scheduled_events import observe_scheduled_events, scheduled_send_enabled

    from ._dispatch import dispatch_scheduled

    current = now or datetime.now(UTC)
    started = datetime.now(UTC)
    with session_factory() as gate:
        if not _take_lock(gate):
            with _status_lock:
                _status.held_elsewhere += 1
            return -1
        # Invite and reminder entries only when a link can be built and
        # sending is on (14G Item 1).
        ids = due_session_ids(
            gate,
            now=current,
            include_sends=build_invite_url is not None and scheduled_send_enabled(),
        )
        visited = 0
        for session_id in ids:
            if stop is not None and stop.is_set():
                break
            # Each session in its own database session, so one failure
            # rolls back only its own work.
            with session_factory() as db, audit.fired_by("clock"):
                try:
                    review_session = db.get(ReviewSession, session_id)
                    if review_session is None:
                        continue
                    # Activation, End's close, Release from's close and the
                    # release stamps, as a page view runs them.
                    if not observe_scheduled_events(
                        db, review_session, now=current, build_invite_url=build_invite_url
                    ):
                        # A trigger met the session busy; the observer
                        # has rolled back and ends the pass for it.
                        db.rollback()
                        with _status_lock:
                            _status.busy_sessions += 1
                        _log.info("scheduled clock: session %s busy; next pass", session_id)
                        continue
                    db.commit()
                    visited += 1
                except SessionBusy:
                    # Contention, not a failure: the next pass tries again.
                    db.rollback()
                    with _status_lock:
                        _status.busy_sessions += 1
                    _log.info("scheduled clock: session %s busy; next pass", session_id)
                except Exception as exc:
                    db.rollback()
                    with _status_lock:
                        _status.record_failure(exc)
                    _log.exception("scheduled clock: session %s failed", session_id)
        # Send what the scheduled passes queued (14G Item 2), still under
        # the pass's lock, so one process sends each row.
        if transport is not None and scheduled_send_enabled() and not (stop and stop.is_set()):
            with session_factory() as db, audit.fired_by("clock"):
                try:
                    dispatch_scheduled(db, transport, now=current, stop=stop)
                except Exception as exc:
                    db.rollback()
                    with _status_lock:
                        _status.record_failure(exc)
                    _log.exception("scheduled clock: dispatch failed")
        # Ends the transaction, releasing the advisory lock.
        gate.commit()
    with _status_lock:
        _status.passes += 1
        _status.last_pass_started = started
        _status.last_pass_finished = datetime.now(UTC)
        _status.last_pass_visited = visited
    return visited


async def run_forever(
    session_factory: Callable[[], AbstractContextManager[Session]],
    *,
    interval: float,
    stop: threading.Event,
    build_invite_url: Callable[[str], str] | None = None,
    invite_links_base: str | None = None,
    transport: AppMailTransport | None = None,
) -> None:
    """The loop RRW's lifespan starts: wait ``interval`` seconds, run a
    pass in a worker thread, repeat until ``stop`` is set. The first pass
    waits too, so a start-up is not slowed. A pass that raises is logged
    and the loop goes on."""
    with _status_lock:
        _status.running = True
        _status.interval_seconds = interval
        _status.invite_links_base = invite_links_base
    try:
        await _loop(
            session_factory,
            interval=interval,
            stop=stop,
            build_invite_url=build_invite_url,
            transport=transport,
        )
    finally:
        with _status_lock:
            _status.running = False


async def _loop(
    session_factory: Callable[[], AbstractContextManager[Session]],
    *,
    interval: float,
    stop: threading.Event,
    build_invite_url: Callable[[str], str] | None = None,
    transport: AppMailTransport | None = None,
) -> None:
    while not stop.is_set():
        # Waits in a worker thread on ``stop`` itself, so a shutdown wakes
        # it at once rather than after the interval.
        if await asyncio.to_thread(stop.wait, interval):
            break
        try:
            visited = await asyncio.to_thread(
                run_pass,
                session_factory,
                stop=stop,
                build_invite_url=build_invite_url,
                transport=transport,
            )
        except Exception as exc:
            with _status_lock:
                _status.record_failure(exc)
            _log.exception("scheduled clock: pass failed")
            continue
        if visited > 0:
            _log.info(
                "scheduled clock: pass visited %s session(s)",
                visited,
                extra={"event": "scheduled_clock.pass", "visited": visited},
            )
