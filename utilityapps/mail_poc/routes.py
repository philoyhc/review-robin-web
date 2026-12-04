"""The scheduled mail proof of concept's routes (segment U5). Super-admin
only, every response `no-store`.

Rung 3 is the scaffold: the page with its five cards as static
placeholders, real copy and inert controls. Later rungs wire each card."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from starlette.requests import Request
from starlette.responses import Response

from cordware.app_mail import MAX_TO
from utilityapps.access import require_super_admin
from utilityapps.web import templates

router = APIRouter(prefix="/mail-poc", dependencies=[Depends(require_super_admin)])

_NO_STORE = {"Cache-Control": "no-store", "Pragma": "no-cache"}
#: How many send times *Compose* offers (author, 2026-12-04).
SEND_TIMES = 5


@router.get("/", name="utilities_mail_poc")
def page(request: Request) -> Response:
    return templates.TemplateResponse(
        request,
        "mail_poc/page.html",
        {"send_times": SEND_TIMES, "max_to": MAX_TO},
        headers=_NO_STORE,
    )
