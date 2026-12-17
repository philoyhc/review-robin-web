"""The account menu's pages (AD1U Item 6), after Review Robin's: *About*
with the version stamp, *Guide*, and an operator's *Settings*. Each opens
with *Back to …* the page the menu was opened from (`?return_to=`, only
an Apply Desk page path). *Guide* and *Settings* are placeholders until
their segments."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from starlette.responses import Response

from applydesk import web
from applydesk.gate import is_operator, signed_in
from applydesk.web import OPERATOR_LOBBY, USER_LOBBY, render

router = APIRouter(dependencies=[Depends(signed_in)])


def back_link(request: Request) -> tuple[str, str]:
    """Where *Back to …* goes: the ``return_to`` page when it is one of
    Apply Desk's (`web.back_link`), else the viewer's own lobby."""
    if is_operator(request):
        fallback = ("/operator/exercises", "Back to Operator Lobby")
    else:
        fallback = ("/me", "Back to User Lobby")
    return web.back_link(request.query_params.get("return_to", ""), fallback)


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
        version=web.app_version(),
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
    # An operator's alone, as Review Robin's Settings is; anyone else a 404,
    # as every Apply Desk page a viewer may not reach (Review Robin's
    # sends them to /me instead).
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
