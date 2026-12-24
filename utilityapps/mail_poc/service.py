"""The scheduled mail proof of concept's rules (segment U5;
`utilityapps/guide/archive/segment_U5_scheduled_mail_poc.md`, Semantics).

*Compose* is checked here and queued as rows of `mail_poc_sends`, one per
send time, sharing a batch ID; *Send now* queues one row due at once.
Nothing is sent from a request: the clock's pass (`run_pass`) claims each
due row (``pending`` → ``sending``, a conditional update, so two workers
never send one row) and sends it with the host's app-only mailer, with
nobody's token. A row is never retried."""

from __future__ import annotations

import logging
import secrets
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from cordware.app_mail import MAX_TO, AppMailError, AppMessage, AppSender, looks_like_address
from utilityapps import diaglog
from utilityapps.models import MailPocSend

log = logging.getLogger(__name__)

SOURCE = "mail_poc"
#: Times are entered and shown in Singapore time, stored in UTC.
LOCAL = ZoneInfo("Asia/Singapore")
#: How many send times *Compose* offers (author, 2026-12-04).
SEND_TIMES = 5
#: The latest a send may be set for.
HORIZON = timedelta(days=7)
MAX_SUBJECT = 200
MAX_BODY = 10_000
#: The most rows one pass claims.
PASS_LIMIT = 20
#: A row left ``sending`` this long was interrupted (a restart mid-send).
INTERRUPTED_AFTER = timedelta(minutes=5)
#: The rows *Scheduled sends* lists.
LIST_LIMIT = 100


class Refused(ValueError):
    """A compose the tool will not queue; the message is for the page."""


@dataclass(frozen=True)
class Compose:
    to: tuple[str, ...]
    subject: str
    body: str
    send_at: tuple[datetime, ...]


def _addressees(values: Sequence[str]) -> tuple[str, ...]:
    seen: dict[str, str] = {}
    for raw in values:
        address = raw.strip()
        if not address:
            continue
        if not looks_like_address(address):
            raise Refused(f"“{address[:80]}” is not an email address.")
        seen.setdefault(address.casefold(), address)
    if not seen:
        raise Refused("Add at least one addressee.")
    if len(seen) > MAX_TO:
        raise Refused(f"At most {MAX_TO} addressees.")
    return tuple(seen.values())


def local_time(value: str) -> datetime:
    """A ``datetime-local`` value (``YYYY-MM-DDTHH:MM``), Singapore time,
    as UTC."""
    try:
        naive = datetime.fromisoformat(value)
    except ValueError:
        raise Refused(f"“{value[:40]}” is not a date and time.") from None
    if naive.tzinfo is not None:
        raise Refused("Give the time without a zone: it is read as Singapore time.")
    try:
        return naive.replace(tzinfo=LOCAL).astimezone(UTC)
    except OverflowError:  # the first hours of year 1 have no UTC form
        raise Refused(f"“{value[:40]}” is not a date and time.") from None


def _times(values: Sequence[str], now: datetime) -> tuple[datetime, ...]:
    if len(values) > SEND_TIMES:
        raise Refused(f"At most {SEND_TIMES} send times.")
    times: list[datetime] = []
    for raw in values:
        if not raw.strip():
            continue  # a blank time is ignored
        at = local_time(raw.strip())
        if at < now:
            raise Refused(f"{shown(at)} has passed.")
        if at > now + HORIZON:
            raise Refused(f"{shown(at)} is more than seven days ahead.")
        times.append(at)
    if not times:
        raise Refused("Fill in at least one send time.")
    minutes = [t.replace(second=0, microsecond=0) for t in times]
    if len(set(minutes)) != len(minutes):
        raise Refused("Two send times are the same minute.")
    return tuple(sorted(times))


def check(
    to: Sequence[str],
    subject: str,
    body: str,
    times: Sequence[str] | None,
    now: datetime,
) -> Compose:
    """*Compose* checked; ``times`` is ``None`` for *Send now*."""
    subject = subject.strip()
    if not subject:
        raise Refused("Give the message a subject.")
    if len(subject) > MAX_SUBJECT:
        raise Refused(f"The subject is longer than {MAX_SUBJECT} characters.")
    if not body.strip():
        raise Refused("Write a message.")
    if len(body) > MAX_BODY:
        raise Refused(f"The message is longer than {MAX_BODY:,} characters.")
    addressees = _addressees(to)
    send_at = (now,) if times is None else _times(times, now)
    return Compose(addressees, subject, body, send_at)


def queue(session: Session, compose: Compose, created_by: str, now: datetime) -> str:
    """One row per send time, sharing a batch ID; return the batch ID."""
    batch = secrets.token_hex(6)
    rows = [
        MailPocSend(
            batch_id=batch,
            created_by=created_by,
            created_at=now,
            send_at=at,
            to_addresses="\n".join(compose.to),
            subject=compose.subject,
            body=compose.body,
            status="pending",
        )
        for at in compose.send_at
    ]
    session.add_all(rows)
    session.commit()
    diaglog.record(SOURCE, "send.queued", "ok", recipients=len(compose.to), ref=batch, now=now)
    for row in rows:
        log.info(
            "mail queued",
            extra={"event": "mail_poc.queued", "send_id": row.id, "recipients": len(compose.to)},
        )
    return batch


def recent(session: Session, limit: int = LIST_LIMIT) -> Sequence[MailPocSend]:
    """*Scheduled sends*: newest first."""
    query = select(MailPocSend).order_by(MailPocSend.send_at.desc(), MailPocSend.id.desc())
    return session.scalars(query.limit(limit)).all()


def default_time(now: datetime) -> str:
    """*Compose*'s first send time: five minutes ahead, Singapore time,
    as a ``datetime-local`` value."""
    at = (now + timedelta(minutes=5)).astimezone(LOCAL)
    return at.strftime("%Y-%m-%dT%H:%M")


def aware(value: datetime) -> datetime:
    """SQLite hands back naive UTC; Postgres an aware value."""
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


def shown(value: datetime) -> str:
    """A time as the page shows it: Singapore time."""
    return aware(value).astimezone(LOCAL).strftime("%d %b %Y, %H:%M")


def shown_seconds(value: datetime) -> str:
    """A log time as the page shows it: Singapore time, to the second."""
    return aware(value).astimezone(LOCAL).strftime("%d %b %H:%M:%S")


def state(row: MailPocSend, now: datetime) -> str:
    """The label *Scheduled sends* shows for ``row``."""
    if row.status == "sending":
        claimed = aware(row.claimed_at) if row.claimed_at else None
        if claimed is not None and now - claimed > INTERRUPTED_AFTER:
            return "Interrupted"
        return "Sending"
    return {"pending": "Waiting", "sent": "Sent", "failed": "Failed"}.get(row.status, row.status)


@dataclass(frozen=True)
class PassResult:
    claimed: int
    sent: int
    failed: int


def _due(session: Session, now: datetime) -> Sequence[int]:
    return session.scalars(
        select(MailPocSend.id)
        .where(MailPocSend.status == "pending", MailPocSend.send_at <= now)
        .order_by(MailPocSend.send_at, MailPocSend.id)
        .limit(PASS_LIMIT)
    ).all()


def _claim_one(session: Session, send_id: int, at: datetime) -> bool:
    """``pending`` → ``sending`` for one row, a conditional update: true
    only for the one pass that moved it."""
    result = session.execute(
        update(MailPocSend)
        .where(MailPocSend.id == send_id, MailPocSend.status == "pending")
        .values(status="sending", claimed_at=at)
    )
    session.commit()
    return getattr(result, "rowcount", 0) == 1


def _fail(session: Session, send_id: int, reason: str, request_id: str | None) -> None:
    session.rollback()
    row = session.get(MailPocSend, send_id)
    if row is not None:
        row.status, row.error, row.request_id = "failed", reason[:200], request_id
        row.finished_at = datetime.now(UTC)
        session.commit()


def run_pass(
    session: Session,
    sender: Callable[[], AppSender],
    now: datetime | None = None,
) -> PassResult:
    """One clock pass: claim each due row just before sending it, send it,
    record the outcome. ``sender`` is called once, and only if a row was
    claimed. A send that raises anything ends its row ``failed``: a
    claimed row is never left ``sending`` by an error this pass saw."""
    at = now or datetime.now(UTC)
    diaglog.prune(session, at)
    claimed = sent = failed = 0
    mailer: AppSender | None = None
    setup_error: AppMailError | None = None
    for send_id in _due(session, at):
        claimed_at = now or datetime.now(UTC)
        if not _claim_one(session, send_id, claimed_at):
            continue
        claimed += 1
        if mailer is None and setup_error is None:
            try:
                mailer = sender()
            except AppMailError as exc:
                setup_error = exc
        ref = str(send_id)
        try:
            row = session.get(MailPocSend, send_id)
            if row is None:
                continue
            if mailer is None:
                assert setup_error is not None
                raise setup_error
            message = AppMessage(tuple(row.to_addresses.split("\n")), row.subject, row.body)
            receipt = mailer.send_mail(message, diaglog.tracer(SOURCE, ref))
            row.status, row.request_id = "sent", receipt.request_id
            row.finished_at = datetime.now(UTC)
            session.commit()
            sent += 1
        except AppMailError as exc:
            if exc.kind == "not_configured":
                diaglog.record(SOURCE, "mail.send", "failed", code="not_configured", ref=ref)
            _fail(session, send_id, exc.reason, exc.request_id)
            failed += 1
        except Exception as exc:  # any error ends the row failed, never stranded
            log.exception("mail send raised", extra={"event": "mail_poc.send_raised"})
            diaglog.record(SOURCE, "mail.send", "failed", code=type(exc).__name__, ref=ref)
            _fail(session, send_id, f"unexpected error ({type(exc).__name__})", None)
            failed += 1
    if not claimed:
        return PassResult(0, 0, 0)
    diaglog.record(
        SOURCE,
        "clock.pass",
        "ok" if not failed else "failed",
        recipients=None,
        ref=None,
        now=at,
        code=f"claimed {claimed}, sent {sent}, failed {failed}",
    )
    return PassResult(claimed, sent, failed)


def _failure(exc: AppMailError) -> dict[str, Any]:
    return {
        "kind": exc.kind,
        "step": exc.step,
        "status": exc.status,
        "code": exc.code,
        "request_id": exc.request_id,
        "missing": exc.missing,
        "reason": exc.reason,
    }


def token_check(mailer: Callable[[], AppSender]) -> dict[str, Any]:
    """*Token check*: the token's claims and whether its roles hold
    `Mail.Send`; never the token. Logged as ``check.token``, ok once a
    token comes back: a grant limited in Exchange (RBAC for Applications)
    puts no role in the token, so a missing role is noted, not a
    failure (U5 rung 8)."""
    trace = diaglog.tracer(SOURCE, "token-check")
    try:
        info = mailer().token_info(trace)
    except AppMailError as exc:
        diaglog.record(SOURCE, "check.token", "failed", code=exc.kind, ref="token-check")
        return {"ok": False, **_failure(exc)}
    allowed = "Mail.Send" in info.roles
    diaglog.record(
        SOURCE,
        "check.token",
        "ok",
        code=None if allowed else "no_mail_send_role",
        credential=info.credential,
        ref="token-check",
    )
    return {
        "ok": True,
        "credential": info.credential,
        "app_id": info.app_id,
        "tenant_id": info.tenant_id,
        "roles": list(info.roles),
        "mail_send": allowed,
        "cached": info.cached,
        "expires": shown(datetime.fromtimestamp(info.expires_at, UTC)),
    }


#: The scope check's one message: to the super-admin, from their own mailbox.
SCOPE_SUBJECT = "Cordware scope check: you should not receive this"
SCOPE_BODY = (
    "Cordware's mail proof of concept tried to send this as your mailbox, to test that the\n"
    "app's permission reaches the notifications mailbox only. If you are reading it, the\n"
    "permission is not limited: tell IT."
)


def _scope_refused(exc: AppMailError) -> bool:
    """The pass: Graph itself refused the send as another mailbox. A 403
    from the managed identity or the token endpoint is not one."""
    return exc.step == "send" and exc.status == 403 and exc.code == "ErrorAccessDenied"


#: The scope check's control message: from the notifications mailbox, to
#: the super-admin, sent just before the try (U5 rung 8, Codex on #4375).
CONTROL_SUBJECT = "Cordware scope check: the control message"
CONTROL_BODY = (
    "Cordware's mail proof of concept sent this from the notifications mailbox, just before\n"
    "trying to send as your own mailbox. It shows the app may send now; the second message\n"
    "should never arrive."
)


def scope_check(mailer: Callable[[], AppSender], mailbox: str) -> dict[str, Any]:
    """*Scope check*: a control send as the notifications mailbox to
    ``mailbox`` (the signed-in super-admin's own), then one send as
    ``mailbox``, to itself. Logged as ``check.scope``."""
    trace = diaglog.tracer(SOURCE, "scope-check")
    message = AppMessage((mailbox,), SCOPE_SUBJECT, SCOPE_BODY)
    try:
        sender = mailer()
        if mailbox.casefold() == sender.mailbox.casefold():
            diaglog.record(SOURCE, "check.scope", "failed", code="same_mailbox", ref="scope-check")
            return {"verdict": "same_mailbox"}
        # Without the grant every send is refused, so a refusal proves the
        # scope only if a send as the notifications mailbox goes now. Neither
        # the token's roles (a grant limited in Exchange puts none there) nor
        # an earlier send (the grant may since be revoked) shows that.
        try:
            sender.send_mail(AppMessage((mailbox,), CONTROL_SUBJECT, CONTROL_BODY), trace)
        except AppMailError as exc:
            # Graph refusing the control is no grant; a failure before Graph
            # (settings, the managed identity, the token) is inconclusive.
            granted_no = exc.step == "send"
            diaglog.record(
                SOURCE,
                "check.scope",
                "failed",
                status=exc.status,
                code="control_failed" if granted_no else exc.code or exc.kind,
                request_id=exc.request_id,
                ref="scope-check",
            )
            return {"verdict": "no_grant" if granted_no else "error", **_failure(exc)}
        receipt = sender.try_as(mailbox, message, trace)
    except AppMailError as exc:
        refused = _scope_refused(exc)
        diaglog.record(
            SOURCE,
            "check.scope",
            "ok" if refused else "failed",
            status=exc.status,
            code=exc.code or exc.kind,
            request_id=exc.request_id,
            ref="scope-check",
        )
        return {"verdict": "refused" if refused else "error", **_failure(exc)}
    diaglog.record(
        SOURCE,
        "check.scope",
        "failed",
        status=receipt.status,
        code="not_scoped",
        request_id=receipt.request_id,
        ref="scope-check",
    )
    return {"verdict": "not_scoped", "request_id": receipt.request_id}
