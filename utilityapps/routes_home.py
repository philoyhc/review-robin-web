"""The Utilities index at the bare mount: one card per tool the viewer
may use (`utilityapps/spec/utilities.md`, segment U7). It resolves the
viewer, as every page's bar does; nobody signed in is the `401` every
tool gives."""

from __future__ import annotations

from fastapi import APIRouter
from starlette.requests import Request
from starlette.responses import Response

from cordware.identity import resolve_identity
from utilityapps.tools import tools_for
from utilityapps.web import templates

router = APIRouter()


@router.get("/", name="utilities_home")
def home(request: Request) -> Response:
    viewer = resolve_identity(request)  # 401 with no identity
    return templates.TemplateResponse(request, "utilities/index.html", {"tools": tools_for(viewer)})
