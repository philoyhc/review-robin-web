"""The scheduled mail proof of concept's routes (segment U5;
`utilityapps/guide/archive/segment_U5_scheduled_mail_poc.md`). Super-admin only,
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

from cordware.app_mail import MAX_TO, app_mailer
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


@router.post("/token-check", name="utilities_mail_poc_token_check")
async def token_check(request: Request) -> Response:
    if request.headers.get(WRITE_HEADER) != "1":
        return _refused(403, "Refused: run it from the page.")
    return JSONResponse(await run_in_threadpool(service.token_check, app_mailer), headers=_NO_STORE)


@router.post("/scope-check", name="utilities_mail_poc_scope_check")
async def scope_check(request: Request, session: DbSession) -> Response:
    if request.headers.get(WRITE_HEADER) != "1":
        return _refused(403, "Refused: run it from the page.")
    identity = resolve_identity(request)
    mailbox = identity.mail or identity.email
    if not mailbox:
        return _refused(422, "Your sign-in carries no mail address to test with.")
    sent = await run_in_threadpool(service.has_sent, session)
    return JSONResponse(
        await run_in_threadpool(service.scope_check, app_mailer, mailbox, sent),
        headers=_NO_STORE,
    )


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
