"""The Admin page at `/admin` (segment U8): the platform super-admin adds
people from the directory and ticks the tools each may use. Reached from
the account menu (author, 2026-12-07). Super-admin only; every response
`no-store`. Rung 3 is the scaffold: the page's two cards, inert."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from starlette.requests import Request
from starlette.responses import Response

from utilityapps.access import require_super_admin
from utilityapps.tools import TOOLS
from utilityapps.web import templates

router = APIRouter(prefix="/admin", dependencies=[Depends(require_super_admin)])

_NO_STORE = {"Cache-Control": "no-store", "Pragma": "no-cache"}


@router.get("", name="utilities_admin")
def admin_page(request: Request) -> Response:
    columns = [t for t in TOOLS if t.grantable]
    return templates.TemplateResponse(
        request, "admin/page.html", {"columns": columns}, headers=_NO_STORE
    )
