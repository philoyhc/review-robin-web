"""Utilities' diagnostics log (segment U5): the one writer and reader of
`diagnostic_events`.

A tool records each step it takes (a token request, a send, a clock
pass) so a failure can be read back on its page and handed to IT with
the request IDs. A row carries outcomes, statuses, error identifiers,
request IDs, durations and counts: **never a token, a secret, a message
body or an address**. The columns hold nothing else, and every value is
cut to its column's length.

Each row is written in a session of its own and committed at once, so a
step is kept even when the work it belongs to fails or rolls back.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Sequence
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from cordware.app_mail import Step
from utilityapps import db
from utilityapps.models import DiagnosticEvent

log = logging.getLogger(__name__)

#: How long a row is kept.
RETENTION = timedelta(days=30)
#: The most rows a page shows.
PAGE_ROWS = 200


def _cut(value: str | None, length: int) -> str | None:
    return None if value is None else value[:length]


def record(
    source: str,
    event: str,
    outcome: str,
    *,
    status: int | None = None,
    code: str | None = None,
    request_id: str | None = None,
    client_request_id: str | None = None,
    duration_ms: int | None = None,
    credential: str | None = None,
    recipients: int | None = None,
    ref: str | None = None,
    now: datetime | None = None,
) -> None:
    """Write one row, in its own session, then delete the rows past
    `RETENTION`: the clock that also prunes is off unless set (finding U5
    of 2026-12-23). A failure of either is logged and swallowed: the log
    must never stop the work it records."""
    at = now or datetime.now(UTC)
    row = DiagnosticEvent(
        at=at,
        source=source[:32],
        event=event[:32],
        outcome=outcome[:16],
        status=status,
        code=_cut(code, 80),
        request_id=_cut(request_id, 64),
        client_request_id=_cut(client_request_id, 64),
        duration_ms=duration_ms,
        credential=_cut(credential, 32),
        recipients=recipients,
        ref=_cut(ref, 32),
    )
    session = db.new_session()
    try:
        session.add(row)
        session.commit()
    except SQLAlchemyError:
        session.rollback()
        log.warning(
            "diagnostics row not written",
            extra={"event": "diaglog.write_failed", "source": source, "step": event},
        )
    else:
        try:
            prune(session, at)
        except SQLAlchemyError:
            session.rollback()
            log.warning("diagnostics rows not pruned", extra={"event": "diaglog.prune_failed"})
    finally:
        session.close()


def tracer(source: str, ref: str | None = None) -> Callable[[Step], None]:
    """A `cordware.app_mail` trace callback writing each step as a row."""

    def trace(step: Step) -> None:
        record(
            source,
            step.event,
            step.outcome,
            status=step.status,
            code=step.code,
            request_id=step.request_id,
            client_request_id=step.client_request_id,
            duration_ms=step.duration_ms,
            credential=step.credential,
            recipients=step.recipients,
            ref=ref,
        )

    return trace


def latest(
    session: Session, *, source: str, event: str | None = None, limit: int = PAGE_ROWS
) -> Sequence[DiagnosticEvent]:
    """The newest rows first, of one source and optionally one event."""
    query = select(DiagnosticEvent).where(DiagnosticEvent.source == source)
    if event:
        query = query.where(DiagnosticEvent.event == event)
    query = query.order_by(DiagnosticEvent.at.desc(), DiagnosticEvent.id.desc()).limit(limit)
    return session.scalars(query).all()


def every(session: Session, *, source: str) -> Sequence[DiagnosticEvent]:
    """Every kept row of one source, oldest first (the CSV download)."""
    query = (
        select(DiagnosticEvent)
        .where(DiagnosticEvent.source == source)
        .order_by(DiagnosticEvent.at, DiagnosticEvent.id)
    )
    return session.scalars(query).all()


def events(session: Session, *, source: str) -> list[str]:
    """The event names one source has logged, for the page's filter."""
    query = (
        select(DiagnosticEvent.event)
        .where(DiagnosticEvent.source == source)
        .distinct()
        .order_by(DiagnosticEvent.event)
    )
    return list(session.scalars(query).all())


def prune(session: Session, now: datetime) -> int:
    """Delete rows older than `RETENTION`; return how many."""
    result = session.execute(delete(DiagnosticEvent).where(DiagnosticEvent.at < now - RETENTION))
    session.commit()
    return int(getattr(result, "rowcount", 0) or 0)
