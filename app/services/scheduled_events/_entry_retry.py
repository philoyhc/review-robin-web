"""A failing scheduled invite or reminder entry retries, then gives up
(segment 14G Item 1; activation's rule, `_activation`).

A due entry that raises while it queues or records is rolled back, as
it always was; this records the attempt as
``session.scheduled_{kind}s_retry`` and, at the cap, as
``session.scheduled_{kind}s_failed_persistent``. The terminal row is
read as consumed by `_fired.fired_offsets`, so the entry is never tried
again on that anchor. The count is read back from the audit log, scoped
to the entry's anchor and position, so a moved anchor starts afresh, as
activation's does.
"""

from __future__ import annotations

import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import AuditEvent, ReviewSession
from app.json_shapes import json_object
from app.services import audit

from ._shared import lock_session

#: Retries before an entry gives up: activation's cap (author's
#: proposal, 14G open questions).
ENTRY_MAX_RETRIES = 3

_LABEL = {"invite": "invites", "reminder": "reminders"}

_log = logging.getLogger(__name__)


def retry_event(kind: str) -> str:
    return f"session.scheduled_{_LABEL[kind]}_retry"


def failed_persistent_event(kind: str) -> str:
    return f"session.scheduled_{_LABEL[kind]}_failed_persistent"


def _count_retries(db: Session, session_id: int, kind: str, context: dict[str, str | int]) -> int:
    rows = db.execute(
        select(AuditEvent).where(
            AuditEvent.session_id == session_id,
            AuditEvent.event_type == retry_event(kind),
        )
    ).scalars()
    count = 0
    for row in rows:
        detail = json_object(row.detail or {})
        found = json_object(detail.get("context") or {}) if detail is not None else None
        if (
            found is not None
            and found.get("anchor_at") == context["anchor_at"]
            and found.get("offset_index") == context["offset_index"]
        ):
            count += 1
    return count


def record_entry_failure(
    db: Session,
    session: ReviewSession,
    *,
    kind: str,
    context: dict[str, str | int],
    error: Exception,
    correlation_id: str | None,
) -> bool:
    """Record one failed attempt at a due entry, after the caller rolled
    the entry back, and commit it. Returns ``True`` when the entry gave
    up (it is consumed now) and ``False`` when it will be tried again on
    a later pass. The failure is logged first, so a busy session met
    while recording it (``SessionBusy``) loses only the count."""
    _log.error(
        "Scheduled %s entry %s failed for session %s",
        kind,
        context["offset_index"],
        session.id,
        exc_info=error,
        extra={"event": "scheduled_event.entry_failed", "trigger": _LABEL[kind]},
    )
    locked = lock_session(db, session)
    retries = _count_retries(db, locked.id, kind, context)
    error_text = repr(error)[:200]
    label = _LABEL[kind]
    if retries >= ENTRY_MAX_RETRIES:
        audit.write_event(
            db,
            event_type=failed_persistent_event(kind),
            summary=(
                f"Scheduled {label} for {locked.code} ({context['offset']}) gave up "
                f"after {ENTRY_MAX_RETRIES} retries"
            ),
            actor_user_id=None,
            session=locked,
            reason=error_text,
            context={**context, "attempts": retries + 1},
            correlation_id=correlation_id,
        )
        db.commit()
        return True
    audit.write_event(
        db,
        event_type=retry_event(kind),
        summary=(
            f"Scheduled {label} for {locked.code} ({context['offset']}) will retry "
            f"(attempt {retries + 1})"
        ),
        actor_user_id=None,
        session=locked,
        reason=error_text,
        context={**context, "attempt": retries + 1},
        correlation_id=correlation_id,
    )
    db.commit()
    return False
