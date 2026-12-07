"""The Utilities index at the bare mount: one card per tool the viewer
may use (`utilityapps/spec/utilities.md`, segments U7 and U8). The
super-admin sees every tool; a listed user the tools ticked for them, or
"No tools have been given to you yet."; anyone not listed a `403` (the
author's Q2); nobody signed in the `401` every tool gives."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from starlette.requests import Request
from starlette.responses import Response

from utilityapps.access import viewer_tools
from utilityapps.tools import tools_for
from utilityapps.web import templates

router = APIRouter()


@router.get("/", name="utilities_home")
def home(request: Request) -> Response:
    viewer, granted = viewer_tools(request)
    if granted is None:
        raise HTTPException(status_code=403)
    return templates.TemplateResponse(
        request, "utilities/index.html", {"tools": tools_for(viewer, granted)}
    )
