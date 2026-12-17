"""Residential Operations' About page at `/about` (segment 21G): what the
application is and which version is running, for whoever reaches its
pages; the account menu's last entry. Its bar is the viewer's own, as
the landing's: an RA previewer's never offers the staff side (Codex on
#4486)."""

from __future__ import annotations

from urllib.parse import parse_qs, urlsplit

from fastapi import APIRouter, Depends
from starlette.requests import Request
from starlette.responses import Response

from cordware.version import app_version
from residentialapps.residentialops import sample_data
from residentialapps.residentialops.pages import (
    areas_for,
    ra_pages_previewers,
    ra_preview_only,
    render,
)
from residentialapps.web.pages import ABOUT, about_back

router = APIRouter(dependencies=[Depends(ra_pages_previewers)])


@router.get("/about", name="residentialops_about")
def about(request: Request, return_to: str | None = None) -> Response:
    back = about_back(return_to)
    names = [n for n, _ in sample_data.LANDING_VIEWERS]
    # The sample viewer of the page About was opened from, as the landing
    # picks one; an RA previewer is always the sample RA.
    asked = request.query_params.get("as") or next(
        iter(parse_qs(urlsplit(back).query).get("as", [])), None
    )
    viewer = None if ra_preview_only(request) else asked
    viewer = viewer if viewer in names else names[0]
    return render(
        request,
        "residential/about.html",
        area=ABOUT,
        areas=areas_for(viewer),
        blurb="Rosters, access and RA Leave for a residential college's staff and RAs.",
        back=back,
        version=app_version("residentialops"),
    )
