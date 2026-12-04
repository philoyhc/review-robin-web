"""The scheduled mail proof of concept's routes (segment U5;
`utilityapps/guide/segment_U5_scheduled_mail_poc.md`). Super-admin only,
every response `no-store`.

*Compose* posts JSON to ``/sends``; the service checks it and queues
rows; the clock sends them. The write takes a custom header, which a
cross-site form cannot send without a preflight this host never answers
(as the photo proof of concept's)."""

from __future__ import annotations

import csv
import io
import json
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from cordware.app_mail import MAX_TO, AppMailError, AppMessage, app_mailer
from cordware.graph import GraphError, directory_for
from cordware.identity import resolve_identity
from utilityapps import diaglog
from utilityapps.access import require_super_admin
from utilityapps.db import UtilityAppsSettings, get_session
from utilityapps.mail_poc import service
from utilityapps.models import DiagnosticEvent, MailPocSend
from utilityapps.web import templates

router = APIRouter(prefix="/mail-poc", dependencies=[Depends(require_super_admin)])

DbSession = Annotated[Session, Depends(get_session)]

_NO_STORE = {"Cache-Control": "no-store", "Pragma": "no-cache"}
#: The header the page's writes carry (see the module docstring).
WRITE_HEADER = "X-Mail-Poc"
#: The largest JSON body *Compose* may post.
_BODY_LIMIT = 64 * 1024
#: Re-exported for the template and tests.
SEND_TIMES = service.SEND_TIMES


def _row(row: MailPocSend, now: datetime) -> dict[str, Any]:
    to = row.to_addresses.split("\n")
    return {
        "id": row.id,
        "batch": row.batch_id,
        "at": service.shown(row.send_at),
        "subject": row.subject,
        "to": to,
        "state": service.state(row, now),
        "error": row.error or "",
        "request_id": row.request_id or "",
    }


def _event(row: DiagnosticEvent) -> dict[str, Any]:
    return {
        "at": service.shown_seconds(row.at),
        "event": row.event,
        "outcome": row.outcome,
        "status": "" if row.status is None else str(row.status),
        "code": row.code or "",
        "request_id": row.request_id or "",
        "client_request_id": row.client_request_id or "",
        "duration": "" if row.duration_ms is None else f"{row.duration_ms} ms",
        "credential": row.credential or "",
        "recipients": "" if row.recipients is None else str(row.recipients),
        "ref": row.ref or "",
    }


@router.get("/", name="utilities_mail_poc")
def page(request: Request, session: DbSession, event: str = "") -> Response:
    now = datetime.now(UTC)
    kinds = diaglog.events(session, source=service.SOURCE)
    chosen = event if event in kinds else ""
    return templates.TemplateResponse(
        request,
        "mail_poc/page.html",
        {
            "send_times": SEND_TIMES,
            "max_to": MAX_TO,
            "write_header": WRITE_HEADER,
            "rows": [_row(r, now) for r in service.recent(session)],
            "clock_seconds": UtilityAppsSettings().mail_clock_seconds,
            "default_at": service.default_time(now),
            "events": [
                _event(r) for r in diaglog.latest(session, source=service.SOURCE, event=chosen)
            ],
            "event_kinds": kinds,
            "event_chosen": chosen,
            "page_rows": diaglog.PAGE_ROWS,
        },
        headers=_NO_STORE,
    )


def _refused(status: int, message: str) -> JSONResponse:
    return JSONResponse({"error": message}, status_code=status, headers=_NO_STORE)


def _strings(value: object) -> list[str] | None:
    if not isinstance(value, list):
        return None
    items: list[object] = list(value)  # pyright: ignore[reportUnknownArgumentType]  -- JSON
    return (
        [item for item in items if isinstance(item, str)]
        if all(isinstance(item, str) for item in items)
        else None
    )


@router.post("/sends", name="utilities_mail_poc_queue")
async def queue(request: Request, session: DbSession) -> Response:
    if request.headers.get(WRITE_HEADER) != "1":
        return _refused(403, "Refused: send from the page.")
    declared = request.headers.get("content-length", "")
    if declared.isdigit() and int(declared) > _BODY_LIMIT:
        return _refused(413, "That message is too large.")
    raw = await request.body()
    if len(raw) > _BODY_LIMIT:
        return _refused(413, "That message is too large.")
    try:
        data: Any = json.loads(raw)
    except ValueError:
        return _refused(400, "Refused: not JSON.")
    if not isinstance(data, dict):
        return _refused(400, "Refused: not a message.")
    fields: dict[str, Any] = data  # pyright: ignore[reportUnknownVariableType]  -- JSON object
    to = _strings(fields.get("to"))
    times = fields.get("times")
    subject, body = fields.get("subject"), fields.get("body")
    now_only = fields.get("now") is True
    if to is None or not isinstance(subject, str) or not isinstance(body, str):
        return _refused(400, "Refused: the message is incomplete.")
    send_times = None if now_only else _strings(times)
    if not now_only and send_times is None:
        return _refused(400, "Refused: the send times are not a list.")
    now = datetime.now(UTC)
    try:
        compose = service.check(to, subject, body, send_times, now)
    except service.Refused as exc:
        return _refused(422, str(exc))
    identity = resolve_identity(request)
    created_by = identity.email or identity.name or "unknown"
    batch = await run_in_threadpool(service.queue, session, compose, created_by, now)
    count = len(compose.send_at)
    said = (
        "Queued to send now: the clock sends it on its next pass."
        if now_only
        else f"Queued {count} send{'s' if count > 1 else ''}."
    )
    return JSONResponse({"batch": batch, "queued": count, "said": said}, headers=_NO_STORE)


#: The shortest search the addressee box sends.
SEARCH_MIN = 2


@router.get("/people", name="utilities_mail_poc_people")
async def people(request: Request, q: str = "") -> Response:
    """The addressee box's directory search, as the signed-in super-admin
    (their delegated token; the fake directory under fake auth): each
    match's name and mail address, or its sign-in name when it has none."""
    prefix = q.strip()[:100]
    if len(prefix) < SEARCH_MIN:
        return JSONResponse({"people": []}, headers=_NO_STORE)
    try:
        directory = directory_for(request)
        found = await run_in_threadpool(directory.search_users, prefix)
    except GraphError as exc:
        message = (
            "Your sign-in's directory access has expired."
            if exc.kind in ("no_token", "unauthorized")
            else "The directory could not be searched; type the address instead."
        )
        return JSONResponse(
            {"error": message, "kind": exc.kind}, status_code=502, headers=_NO_STORE
        )
    matches = [
        {"name": user.display_name, "address": user.mail or user.user_principal_name}
        for user in found
        if user.mail or user.user_principal_name
    ]
    return JSONResponse({"people": matches}, headers=_NO_STORE)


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


def _token_check() -> dict[str, Any]:
    trace = diaglog.tracer(service.SOURCE, "token-check")
    try:
        info = app_mailer().token_info(trace)
    except AppMailError as exc:
        diaglog.record(service.SOURCE, "check.token", "failed", code=exc.kind, ref="token-check")
        return {"ok": False, **_failure(exc)}
    allowed = "Mail.Send" in info.roles
    diaglog.record(
        service.SOURCE,
        "check.token",
        "ok" if allowed else "failed",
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
        "expires": service.shown(datetime.fromtimestamp(info.expires_at, UTC)),
    }


@router.post("/token-check", name="utilities_mail_poc_token_check")
async def token_check(request: Request) -> Response:
    if request.headers.get(WRITE_HEADER) != "1":
        return _refused(403, "Refused: run it from the page.")
    return JSONResponse(await run_in_threadpool(_token_check), headers=_NO_STORE)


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


def _scope_check(mailbox: str) -> dict[str, Any]:
    trace = diaglog.tracer(service.SOURCE, "scope-check")
    message = AppMessage((mailbox,), SCOPE_SUBJECT, SCOPE_BODY)
    try:
        sender = app_mailer()
        if mailbox.casefold() == sender.mailbox.casefold():
            diaglog.record(
                service.SOURCE, "check.scope", "failed", code="same_mailbox", ref="scope-check"
            )
            return {"verdict": "same_mailbox"}
        # Without Mail.Send every send is refused, so a refusal would prove
        # nothing: the check runs only on a token that carries the grant.
        if "Mail.Send" not in sender.token_info(trace).roles:
            diaglog.record(
                service.SOURCE, "check.scope", "failed", code="no_mail_send_role", ref="scope-check"
            )
            return {"verdict": "no_grant"}
        receipt = sender.try_as(mailbox, message, trace)
    except AppMailError as exc:
        refused = _scope_refused(exc)
        diaglog.record(
            service.SOURCE,
            "check.scope",
            "ok" if refused else "failed",
            status=exc.status,
            code=exc.code or exc.kind,
            request_id=exc.request_id,
            ref="scope-check",
        )
        return {"verdict": "refused" if refused else "error", **_failure(exc)}
    diaglog.record(
        service.SOURCE,
        "check.scope",
        "failed",
        status=receipt.status,
        code="not_scoped",
        request_id=receipt.request_id,
        ref="scope-check",
    )
    return {"verdict": "not_scoped", "request_id": receipt.request_id}


@router.post("/scope-check", name="utilities_mail_poc_scope_check")
async def scope_check(request: Request) -> Response:
    if request.headers.get(WRITE_HEADER) != "1":
        return _refused(403, "Refused: run it from the page.")
    identity = resolve_identity(request)
    mailbox = identity.mail or identity.email
    if not mailbox:
        return _refused(422, "Your sign-in carries no mail address to test with.")
    return JSONResponse(await run_in_threadpool(_scope_check, mailbox), headers=_NO_STORE)


CSV_COLUMNS = (
    "at_utc",
    "event",
    "outcome",
    "status",
    "code",
    "request_id",
    "client_request_id",
    "duration_ms",
    "credential",
    "recipients",
    "ref",
)


@router.get("/diagnostics.csv", name="utilities_mail_poc_diagnostics_csv")
def diagnostics_csv(session: DbSession) -> Response:
    """Every kept row, oldest first, times in UTC."""
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(CSV_COLUMNS)
    for row in diaglog.every(session, source=service.SOURCE):
        writer.writerow(
            [
                service.aware(row.at).isoformat(timespec="seconds"),
                row.event,
                row.outcome,
                row.status,
                row.code,
                row.request_id,
                row.client_request_id,
                row.duration_ms,
                row.credential,
                row.recipients,
                row.ref,
            ]
        )
    return Response(
        out.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={
            **_NO_STORE,
            "Content-Disposition": 'attachment; filename="mail-poc-diagnostics.csv"',
        },
    )
