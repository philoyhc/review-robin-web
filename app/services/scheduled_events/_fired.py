"""Auto-send entries already sent on their anchor (findings Bc1).

The invite and reminder observers record each entry they send or skip
by its list position on its anchor (``context.offset_index`` /
``context.offset`` / ``context.anchor_at`` on the
``session.scheduled_*_fired`` / ``_skipped`` audit rows), and never fire
a recorded position again on that anchor, whatever entry sits there.
So a save that would put a different entry on a recorded position is
refused, and a sent entry kept in place skips the lead-time floor
(``spec/lifecycle.md`` §8.2.6).
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import AuditEvent, ReviewSession
from app.json_shapes import json_object

from ._shared import _ensure_aware_utc, _flushed_id, lock_session

_EVENT_TYPES = {
    # ``_handled`` is the operator's Mark as done on a due prompt (14F
    # rung 5b): consumed like a sent entry, so 14G never sends it.
    # ``_failed_persistent`` is an entry that gave up after its retries
    # (14G Item 1): consumed, so it is not tried again on that anchor.
    "invite": (
        "session.scheduled_invites_fired",
        "session.scheduled_invites_skipped",
        "session.scheduled_invites_handled",
        "session.scheduled_invites_failed_persistent",
    ),
    "reminder": (
        "session.scheduled_reminders_fired",
        "session.scheduled_reminders_skipped",
        "session.scheduled_reminders_handled",
        "session.scheduled_reminders_failed_persistent",
    ),
}

#: Per kind: the column, the anchor's column, and the copy's names.
_LISTS = (
    ("invite", "invite_offsets", "scheduled_activate_at", "Auto-send invite", "Start"),
    ("reminder", "reminder_offsets", "deadline", "Auto-send reminder", "End"),
)


def split_offsets(raw: str | None) -> list[str]:
    """The entries of a comma-separated offsets box, as the parsers read
    them, before any of their rules runs."""
    return [item.strip() for item in (raw or "").split(",") if item.strip()]


def _same_instant(a: datetime | None, b: datetime | None) -> bool:
    if a is None or b is None:
        return a is b
    return _ensure_aware_utc(a) == _ensure_aware_utc(b)


def fired_offsets(
    db: Session,
    review_session: ReviewSession,
    kind: str,
    anchor: datetime | None,
) -> dict[int, str]:
    """``{position: entry}`` for the ``kind`` ("invite" / "reminder")
    entries already sent or skipped on ``anchor``. Anchors compare as
    instants, so the record is found whatever offset the stored value
    was rendered with."""
    if anchor is None or _flushed_id(review_session) is None:
        return {}
    rows = db.execute(
        select(AuditEvent).where(
            AuditEvent.session_id == review_session.id,
            AuditEvent.event_type.in_(_EVENT_TYPES[kind]),
        )
    ).scalars()
    fired: dict[int, str] = {}
    for row in rows:
        detail = json_object(row.detail)
        ctx = json_object(detail.get("context")) if detail is not None else None
        if ctx is None:
            continue
        try:
            recorded = datetime.fromisoformat(str(ctx.get("anchor_at")))
        except ValueError:
            continue
        if not _same_instant(recorded, anchor):
            continue
        index, entry = ctx.get("offset_index"), ctx.get("offset")
        if isinstance(index, int):
            # The observers dedupe on the position alone; a row without
            # its entry still consumes it.
            fired.setdefault(index, entry if isinstance(entry, str) else "")
    return fired


def offsets_lead_exempt(
    db: Session,
    review_session: ReviewSession,
    kind: str,
    anchor: datetime | None,
    *,
    anchor_unedited: bool,
) -> list[frozenset[str]]:
    """The ``aged_exempt`` list for an offsets parser: per position, the
    entries that may stay there past the lead-time floor — the stored
    one while the anchor is unedited (findings B4), and the one already
    sent there on ``anchor`` (findings Bc1). Both, where they differ: a
    stored list that predates the sent-entry check keeps saving as it
    stands, and restoring the sent entry is allowed too."""
    column = "invite_offsets" if kind == "invite" else "reminder_offsets"
    stored: list[str] = (getattr(review_session, column) or []) if anchor_unedited else []
    fired = fired_offsets(db, review_session, kind, anchor)
    size = max([len(stored), *(index + 1 for index in fired)])
    return [
        frozenset(
            entry
            for entry in (
                stored[i] if i < len(stored) else "",
                fired.get(i, ""),
            )
            if entry
        )
        for i in range(size)
    ]


def fired_offset_errors(
    db: Session,
    review_session: ReviewSession,
    *,
    scheduled_activate_at: datetime | None,
    invite_offsets: Sequence[str],
    deadline: datetime | None,
    reminder_offsets: Sequence[str],
) -> list[tuple[str, str]]:
    """``(column, message)`` for each list that would put a different
    entry on a position already sent or skipped, on the anchor the
    session will hold (findings Bc1, ruled 2026-10-07). A list whose
    entries and anchor both stay as stored is not checked, so a save
    that leaves the schedule alone is never refused over it.

    Takes the session lock first, the one the observers decide and
    record each entry under (``lock_session``; findings Bc3): a send
    being recorded is committed before this reads the record, and an
    observer arriving after waits for the save to commit, then re-reads
    the lists it saved."""
    if _flushed_id(review_session) is not None:
        lock_session(db, review_session)
    proposed = {
        "invite_offsets": (list(invite_offsets), scheduled_activate_at),
        "reminder_offsets": (list(reminder_offsets), deadline),
    }
    errors: list[tuple[str, str]] = []
    for kind, column, anchor_column, label, anchor_label in _LISTS:
        entries, anchor = proposed[column]
        if entries == list(getattr(review_session, column) or []) and (
            _same_instant(anchor, getattr(review_session, anchor_column))
        ):
            continue
        fired = fired_offsets(db, review_session, kind, anchor)
        for index in sorted(fired):
            # A record without its entry (none is written so) still
            # consumes the position, but there is nothing to name.
            if not fired[index]:
                continue
            if index < len(entries) and entries[index] != fired[index]:
                errors.append(
                    (
                        column,
                        f"{label} {fired[index]} was already sent, skipped "
                        f"or marked done at position {index + 1} for this "
                        f"{anchor_label}, so {entries[index]} there would "
                        f"never be sent. Keep {fired[index]} at position "
                        f"{index + 1} and add new entries after it.",
                    )
                )
                break
    return errors
