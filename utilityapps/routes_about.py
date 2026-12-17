"""Utilities' About page at `/about` (segment 21G): what Utilities is and
which version is running, for anyone signed in. Reached from the account
menu, it goes back to the page it was opened from."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from starlette.requests import Request
from starlette.responses import Response

from cordware.identity import current_identity
from cordware.version import app_version
from utilityapps.web import templates

router = APIRouter()


def _back(return_to: str | None) -> str:
    """A path within the mount to go back to, else the index."""
    if return_to and return_to.startswith("/") and not return_to.startswith(("//", "/\\")):
        return return_to
    return "/"


@router.get("/about", name="utilities_about")
def about(request: Request, return_to: str | None = None) -> Response:
    if current_identity(request) is None:
        raise HTTPException(status_code=401)
    back = _back(return_to)
    return templates.TemplateResponse(
        request,
        "utilities/about.html",
        {
            "back_path": back,
            "back_label": "All tools" if back == "/" else "the previous page",
            "version": app_version("utilities"),
        },
    )
