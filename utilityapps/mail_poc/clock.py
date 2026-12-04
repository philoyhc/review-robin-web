"""The mail proof of concept's clock (segment U5): a loop started with
Utilities, sending the due rows every `interval` seconds with nobody
signed in. After RRW's in-app clock (`app/services/scheduled_events/
_clock.py`), which runs the same shape in production.

A pass runs in a worker thread, so the event loop is never blocked. A
pass that raises is logged and the loop carries on: a missing table on a
database not yet migrated, or a database briefly down, must not stop
Utilities. Several workers may each run a loop; `service.run_pass`
claims each row before sending it, so none is sent twice."""

from __future__ import annotations

import asyncio
import contextlib
import logging

from cordware.app_mail import app_mailer
from utilityapps import db
from utilityapps.mail_poc import service

log = logging.getLogger(__name__)


def one_pass() -> service.PassResult:
    session = db.new_session()
    try:
        return service.run_pass(session, app_mailer)
    finally:
        session.close()


async def run_forever(interval: float, stop: asyncio.Event) -> None:
    while not stop.is_set():
        try:
            result = await asyncio.to_thread(one_pass)
            if result.claimed:
                log.info(
                    "mail clock pass",
                    extra={
                        "event": "mail_poc.clock_pass",
                        "claimed": result.claimed,
                        "sent": result.sent,
                        "failed": result.failed,
                    },
                )
        except Exception:
            log.exception("mail clock pass failed", extra={"event": "mail_poc.clock_failed"})
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(stop.wait(), timeout=interval)
