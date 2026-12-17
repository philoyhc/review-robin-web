"""Residential Operations' About page at `/about` (segment 21G): what the
application is and which version is running, for whoever reaches its
pages; the account menu's last entry."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from starlette.requests import Request
from starlette.responses import Response

from cordware.version import app_version
from residentialapps.residentialops.pages import ra_pages_previewers, render
from residentialapps.web.pages import ABOUT, about_back

router = APIRouter(dependencies=[Depends(ra_pages_previewers)])


@router.get("/about", name="residentialops_about")
def about(request: Request, return_to: str | None = None) -> Response:
    return render(
        request,
        "residential/about.html",
        area=ABOUT,
        blurb="Rosters, access and RA Leave for a residential college's staff and RAs.",
        back=about_back(return_to),
        version=app_version("residentialops"),
    )
