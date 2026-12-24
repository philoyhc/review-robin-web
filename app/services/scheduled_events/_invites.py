"""Trigger: auto-send invitations (Part 2).

Includes the observer-side trigger + the per-anchor dedup helper +
the invitation-dispatch wrapper + the editor-side parser
(``parse_and_validate_invite_offsets``).
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from datetime import UTC, datetime, timedelta

from sqlalchemy.orm import Session

from app.config import settings
from app.db.models import ReviewSession
from app.json_shapes import json_list
from app.services import audit, linked_apps
from app.services import invitations as invitations_service
from app.services import session_lifecycle as lifecycle
from app.services.session_guard import SessionBusy

from ._duration import parse_iso_duration
from ._entry_retry import record_entry_failure
from ._fired import fired_offsets
from ._shared import (
    _OFFSET_MAX_MAGNITUDE,
    ScheduledActivateError,
    _ensure_aware_utc,
    lock_session,
)

# The helpers the package root imports from here.
__all__ = [
    "_consumed_invite_offset_indices",
    "_dispatch_pending_invitations",
    "_observe_scheduled_invites",
    "_resolve_invite_fires",
    "parse_and_validate_invite_offsets",
]


def _resolve_invite_fires(
    session: ReviewSession,
) -> list[tuple[int, str, datetime | None]]:
    """Resolve every ``invite_offsets`` entry into a fire datetime
    (or ``None`` when the entry parses but the anchor is unset, or
    when the entry itself is unparseable).

    Returns a list of ``(offset_index, offset_str, fire_at)``
    tuples, preserving the original list order. The caller filters
    by ``fire_at <= now`` to find due entries.
    """
    offsets = json_list(session.invite_offsets or [])
    if offsets is None:
        return []
    anchor = session.scheduled_activate_at
    fires: list[tuple[int, str, datetime | None]] = []
    for index, raw in enumerate(offsets):
        if not isinstance(raw, str):
            fires.append((index, repr(raw), None))
            continue
        if anchor is None:
            fires.append((index, raw, None))
            continue
        try:
            delta = parse_iso_duration(raw)
        except ValueError:
            fires.append((index, raw, None))
            continue
        fires.append((index, raw, _ensure_aware_utc(anchor) + delta))
    return fires


def _consumed_invite_offset_indices(
    db: Session,
    session: ReviewSession,
    anchor_iso: str,
) -> set[int]:
    """Return the set of ``invite_offsets`` indices already fired or
    skipped for the current anchor moment.

    Dedup is keyed on ``(session_id, offset_index, context.anchor_at)``,
    the anchor matched as an instant (``_fired.fired_offsets``). If the
    operator reschedules Start, the consumed set resets — every entry
    becomes eligible to fire again against the new anchor.
    """
    # The same record the save-time check reads, matched as an instant
    # (findings Bc1), so the two can never disagree on a position.
    return set(fired_offsets(db, session, "invite", datetime.fromisoformat(anchor_iso)))


def invites_still_ahead(db: Session, session: ReviewSession, *, now: datetime) -> bool:
    """Whether the session's invitations are all still to come: an invite
    entry lies ahead on its Start, and none has come due there yet. An
    invitation still waiting then was queued for an earlier Start, and
    the entry ahead queues it again (findings L1, 2026-12-23)."""
    if session.scheduled_activate_at is None:
        return False
    fires = [fire_at for *_, fire_at in _resolve_invite_fires(session) if fire_at is not None]
    # All ahead: one already due, recorded or not, is this Start's own.
    if not fires or min(fires) <= now:
        return False
    return not fired_offsets(db, session, "invite", session.scheduled_activate_at)


def invites_unscheduled(session: ReviewSession) -> bool:
    """Whether an operator has since taken the invitations off the
    schedule: no invite entry is left. A cleared Start says nothing,
    since activating clears it, and so does a scheduled activation that
    finds the session in draft."""
    return not json_list(session.invite_offsets or [])


def _observe_scheduled_invites(
    db: Session,
    session: ReviewSession,
    *,
    now: datetime,
    correlation_id: str | None,
    build_invite_url: Callable[[str], str] | None,
) -> None:
    """Fire any past-due ``invite_offsets`` entries.

    Contract (per ``spec/lifecycle.md`` §8.2 + §8.3 + the Part 2
    plan section):

    - **Anchor unset / no offsets** → no-op (anchor-null inertness).
    - **No URL builder available** → no-op (cannot dispatch).
    - For each entry whose resolved fire moment ≤ ``now`` and that
      hasn't been fired/skipped yet at this anchor:
      - **Precondition miss** (no ``Invitation`` rows on the session):
        one-shot skip per entry, audit
        ``session.scheduled_invites_skipped`` with
        ``reason="invitations_not_created"``.
      - **Precondition met**: dispatch pending invitations via
        ``invitations_service.send_invitation`` with
        ``trigger="scheduled"``. Audit
        ``session.scheduled_invites_fired`` carrying
        ``counts.sent`` + ``context.scheduled_at`` /
        ``context.actual_fired_at`` (so observer-lag late-fires are
        observable).

    Per-entry dedup is keyed on
    ``(session_id, offset_index, anchor=scheduled_activate_at)``, the
    anchor matched as an instant.
    Operator changing ``scheduled_activate_at`` resets the dedup set
    — every entry gets a fresh chance against the new anchor.

    Concurrency: each entry is decided and recorded in one
    transaction under ``lock_session``, which re-reads the session row
    (findings Bc3). A second racer re-reads the record after the first
    commits and skips the entry; a schedule save waits for the entry to
    be recorded, and an entry decided after a save sees the saved lists.
    """
    if not session.invite_offsets:
        return
    if session.scheduled_activate_at is None:
        return
    if build_invite_url is None:
        return

    fires = _resolve_invite_fires(session)
    due = [
        (idx, raw, fire_at) for idx, raw, fire_at in fires if fire_at is not None and fire_at <= now
    ]
    if not due:
        return

    # One entry per transaction, decided under the session lock and
    # re-read each time (findings Bc3): a schedule save that committed
    # first is seen before anything fires, and a save arriving while an
    # entry is being sent waits for it to be recorded. Fire in
    # chronological order so the audit log reads top-to-bottom.
    handled: set[int] = set()
    while True:
        locked = lock_session(db, session)
        if locked.scheduled_activate_at is None or not locked.invite_offsets:
            db.commit()
            return
        anchor_iso = _ensure_aware_utc(locked.scheduled_activate_at).isoformat()
        consumed = _consumed_invite_offset_indices(db, locked, anchor_iso)
        pending = sorted(
            (fire_at, idx, raw)
            for idx, raw, fire_at in _resolve_invite_fires(locked)
            if fire_at is not None and fire_at <= now and idx not in consumed and idx not in handled
        )
        if not pending:
            db.commit()
            return
        fire_at, offset_index, offset_str = pending[0]
        handled.add(offset_index)
        try:
            _fire_invite_entry(
                db,
                locked,
                offset_index=offset_index,
                offset_str=offset_str,
                anchor_iso=anchor_iso,
                scheduled_iso=fire_at.isoformat(),
                now=now,
                correlation_id=correlation_id,
                build_invite_url=build_invite_url,
            )
            db.commit()
        except (audit.AuditDetailValidationError, SessionBusy):
            raise
        except Exception as exc:
            # The entry rolls back whole (findings Bc3); the attempt is
            # recorded, and at the cap the entry gives up for good
            # (14G Item 1). Below it, the failure goes on to the
            # observer, which holds activation as before.
            db.rollback()
            if record_entry_failure(
                db,
                session,
                kind="invite",
                context={
                    "anchor_at": anchor_iso,
                    "offset_index": offset_index,
                    "offset": offset_str,
                    "scheduled_at": fire_at.isoformat(),
                },
                error=exc,
                correlation_id=correlation_id,
            ):
                continue
            raise


def _fire_invite_entry(
    db: Session,
    locked: ReviewSession,
    *,
    offset_index: int,
    offset_str: str,
    anchor_iso: str,
    scheduled_iso: str,
    now: datetime,
    correlation_id: str | None,
    build_invite_url: Callable[[str], str],
) -> None:
    """Skip or send one due entry and record it, without committing:
    the caller commits the entry as one transaction.

    Order matters: ``not_prepared`` is checked first because
    invitations are preserved across a revert to draft, so a stale
    session could otherwise fire invites from ``draft`` even though
    manual Send would refuse (the operator route
    ``_require_validated_or_ready`` gates the same way)."""
    context: dict[str, str | int] = {
        "anchor_at": anchor_iso,
        "offset_index": offset_index,
        "offset": offset_str,
        "scheduled_at": scheduled_iso,
    }
    # Segment 23F — a linked application that takes the email lock sends
    # its own mail: Review Robin's schedule sends nothing for it.
    if linked_apps.locks(locked, linked_apps.Lock.EMAIL):
        skip_reason: str | None = "linked_app_email_off"
    elif not (lifecycle.is_validated(locked) or lifecycle.is_ready(locked)):
        skip_reason = "not_prepared"
    elif not invitations_service.has_invitations(db, locked.id):
        skip_reason = "invitations_not_created"
    else:
        skip_reason = None
    if skip_reason is not None:
        audit.write_event(
            db,
            event_type="session.scheduled_invites_skipped",
            summary=(f"Scheduled invites for {locked.code} skipped ({offset_str}): {skip_reason}"),
            actor_user_id=None,
            session=locked,
            reason=skip_reason,
            context=context,
            correlation_id=correlation_id,
        )
        return

    sent = _dispatch_pending_invitations(
        db,
        locked,
        build_invite_url=build_invite_url,
        correlation_id=correlation_id,
    )
    audit.write_event(
        db,
        event_type="session.scheduled_invites_fired",
        summary=(f"Scheduled invites for {locked.code} fired ({offset_str}); dispatched {sent}"),
        actor_user_id=None,
        session=locked,
        payload=audit.counts(sent=sent),
        context={**context, "actual_fired_at": now.isoformat()},
        correlation_id=correlation_id,
    )


def _dispatch_pending_invitations(
    db: Session,
    session: ReviewSession,
    *,
    build_invite_url: Callable[[str], str],
    correlation_id: str | None,
) -> int:
    """Send every sendable invitation on the session via the existing
    operator path, marked as a scheduled trigger.

    Returns the count actually dispatched. **Zero has two causes
    since 19Q Item 2 rung 1** — every invitation already sent, or
    every pending one belonging to a reviewer who is no longer
    eligible — and the audit row cannot tell them apart; nothing is
    written for the withheld rows. Recorded as an observability gap in
    the segment plan rather than fixed here, since a skip event is a
    new `EVENT_SCHEMAS` entry. Either way the entry is marked consumed,
    so the trigger doesn't keep retrying on each observer pass.

    **Sendable, not merely pending, since 19Q Item 2 rung 1.** This
    used to run its own copy of the operator route's query and carried
    the same defect: a reviewer inactivated after an earlier Prepare
    keeps a `pending` row, and the timer emailed them with no operator
    present. The set now comes from `invitations.list_sendable_invitations`,
    so both send paths agree by construction rather than by two
    queries happening to match.
    """
    sendable = invitations_service.list_sendable_invitations(db, session.id)
    # Queued by an earlier entry and not yet sent (14G Item 1): queuing it
    # again would rotate the link under the waiting row.
    awaiting = invitations_service.awaiting_dispatch_invitation_ids(db, session.id)

    sent = 0
    for row in sendable:
        if row.invitation.id in awaiting:
            continue
        invitations_service.send_invitation(
            db,
            invitation=row.invitation,
            review_session=session,
            reviewer=row.reviewer,
            user=None,
            build_invite_url=build_invite_url,
            correlation_id=correlation_id,
            trigger="scheduled",
            commit=False,
            # Queued, not sent, until a send of the row (findings N10).
            stamp_sent=False,
            # Marks the row as the clock's to send (14G Item 2).
            outbox_correlation_id=(
                f"{invitations_service.SCHEDULED_INVITE_PREFIX}{session.id}:{row.invitation.id}"
            ),
        )
        sent += 1
    return sent


def parse_and_validate_invite_offsets(
    raw: str | None,
    *,
    scheduled_activate_at: datetime | None,
    now: datetime | None = None,
    operational_lead_hours: int | None = None,
    notice_min_hours: int | None = None,
    aged_exempt: Sequence[frozenset[str]] = (),
) -> list[str] | None:
    """Parse a comma-separated invite-offsets string into a clean list
    and enforce the per-entry save-time rules.

    Returns ``None`` when ``raw`` is empty (operator cleared the
    field). When ``raw`` is set, splits on commas, strips whitespace,
    and drops empty fragments. For each entry it then enforces:

    1. Parses as an ISO 8601 duration (per §8.2.4).
    2. When ``scheduled_activate_at`` is set:
       - resolved fire moment (``scheduled_activate_at + offset``)
         ≥ ``now + operational_lead_hours``
       - ``|offset|`` ≥ ``notice_min_hours``
       (per ``spec/settings_inventory.md`` §2)
    3. When ``scheduled_activate_at`` is unset: the entry is inert
       per §8.2.2 anchor-null, so only the parse-validity check
       runs. The editor renders the field with a "Set Start first"
       caption.

    ``aged_exempt`` is, per position, the entries that may stay there
    past the lead-time floor (``offsets_lead_exempt``): the stored one
    while the anchor is unedited, which aged past the floor after saving
    and "stays put" (findings B4), and the one already sent there on
    the anchor (findings Bc1; ``spec/lifecycle.md`` §8.2.6, §8.3). Only
    the lead-time floor is waived; every other rule still applies.
    Matching is by position, not value, because the observer tracks
    fired offsets by index: a duplicate, or a stored entry moved to
    another position, meets the floor like any new one.

    Raises :class:`ScheduledActivateError` with a per-entry error
    message on the first violation. The route layer converts to
    HTTP 422.
    """
    if not raw or not raw.strip():
        return None
    entries = [item.strip() for item in raw.split(",") if item.strip()]
    if not entries:
        return None

    op_hours = (
        operational_lead_hours
        if operational_lead_hours is not None
        else settings.scheduled_operational_lead_hours
    )
    notice_hours = (
        notice_min_hours if notice_min_hours is not None else settings.reviewer_notice_min_hours
    )
    current = now or datetime.now(UTC)

    cleaned: list[str] = []
    for index, entry in enumerate(entries):
        try:
            delta = parse_iso_duration(entry)
        except ValueError as exc:
            raise ScheduledActivateError(
                f"Auto-send invite {entry!r} isn't a valid ISO 8601 duration."
            ) from exc

        if abs(delta) > _OFFSET_MAX_MAGNITUDE:
            raise ScheduledActivateError(
                f"Auto-send invite {entry} exceeds the 10-day "
                f"maximum offset magnitude; choose a smaller "
                f"duration."
            )

        if scheduled_activate_at is not None:
            anchor = _ensure_aware_utc(scheduled_activate_at)
            try:
                fire_at = anchor + delta
            except OverflowError as exc:
                # An anchor at the edge of the calendar (findings L1).
                raise ScheduledActivateError(
                    f"Auto-send invite {entry} resolves outside the dates "
                    f"this app can hold; check Start."
                ) from exc
            exempt = index < len(aged_exempt) and entry in aged_exempt[index]
            if not exempt and fire_at - current < timedelta(hours=op_hours):
                raise ScheduledActivateError(
                    f"Auto-send invite {entry} resolves to before now + "
                    f"{op_hours} hour(s); leave more lead time."
                )
            if abs(delta) < timedelta(hours=notice_hours):
                raise ScheduledActivateError(
                    f"Auto-send invite {entry} gives less than "
                    f"{notice_hours} hour(s) between invite and Start; "
                    f"minimum reviewer notice is {notice_hours} hour(s)."
                )
            if delta >= timedelta(0):
                raise ScheduledActivateError(
                    f"Auto-send invite {entry} fires at or after Start; "
                    f"use a negative duration (e.g. -PT2H)."
                )
        cleaned.append(entry)
    return cleaned
