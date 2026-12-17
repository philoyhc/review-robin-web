"""The account menu's pages (AD1U Item 6), after Review Robin's: *About*
with the version stamp, *Guide*, and an operator's *Settings*. Each opens
with *Back to …* the page the menu was opened from (`?return_to=`, only
an Apply Desk page path). *Guide* and *Settings* are placeholders until
their segments."""

from __future__ import annotations

import os
import re

from fastapi import APIRouter, Depends, HTTPException, Request
from starlette.responses import Response

from applydesk.gate import is_operator, signed_in
from applydesk.web import OPERATOR_LOBBY, USER_LOBBY, render

router = APIRouter(dependencies=[Depends(signed_in)])

#: The pages *Back to …* may return to, each with how the link names it;
#: anything else goes back to the viewer's own lobby.
_BACK = (
    (re.compile(r"/operator/exercises/[a-z0-9]+(/[a-z0-9_-]+)*"), "Back to the exercise"),
    (re.compile(r"/operator/exercises(/archived)?"), "Back to Operator Lobby"),
    (re.compile(r"/admin(/[a-z0-9_-]+)*"), "Back to Admin"),
    (re.compile(r"/me(/[a-z0-9_-]+)*"), "Back to User Lobby"),
)


def back_link(request: Request) -> tuple[str, str]:
    """Where *Back to …* goes and what it says: the ``return_to`` page when
    it is one of Apply Desk's (a path alone: no query, fragment or dot
    segment rides along, as Admin's), else the viewer's lobby."""
    asked = request.query_params.get("return_to", "")
    for pattern, label in _BACK:
        if pattern.fullmatch(asked):
            return asked, label
    if is_operator(request):
        return "/operator/exercises", "Back to Operator Lobby"
    return "/me", "Back to User Lobby"


def version() -> str:
    """The version every application on the host shows: the release's
    ``APP_VERSION`` (Cordware's release sets it), else ``dev``."""
    return os.environ.get("APP_VERSION", "").strip() or "dev"


def _area(request: Request) -> str:
    return OPERATOR_LOBBY if is_operator(request) else USER_LOBBY


@router.get("/about", name="applydesk_about")
def about(request: Request) -> Response:
    back, label = back_link(request)
    return render(
        request,
        "applydesk/account/about.html",
        area=_area(request),
        back_path=back,
        back_label=label,
        version=version(),
    )


@router.get("/guide", name="applydesk_guide")
def guide(request: Request) -> Response:
    back, label = back_link(request)
    return render(
        request,
        "applydesk/account/guide.html",
        area=_area(request),
        back_path=back,
        back_label=label,
    )


@router.get("/operator/settings", name="applydesk_settings")
def settings(request: Request) -> Response:
    # An operator's alone, as Review Robin's Settings (behind
    # `require_operator` there): anyone else, a 404.
    if not is_operator(request):
        raise HTTPException(status_code=404)
    back, label = back_link(request)
    return render(
        request,
        "applydesk/account/settings.html",
        area=OPERATOR_LOBBY,
        back_path=back,
        back_label=label,
    )
