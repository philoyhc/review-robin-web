"""Support Logs' About page at `/about` (segment 21G): what the
application is and which version is running, for anyone who reaches
Support Logs, grant or none, as the explainer is; the account menu's last
entry."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from starlette.requests import Request
from starlette.responses import Response

from cordware.version import app_version
from residentialapps.supportlogs import sample_support as sample
from residentialapps.supportlogs.pages import render, tabs_for
from residentialapps.web.pages import ABOUT, about_back, placeholders_previewers_only

router = APIRouter(dependencies=[Depends(placeholders_previewers_only)])


@router.get("/about", name="supportlogs_about")
def about(request: Request, return_to: str | None = None) -> Response:
    me = sample.viewer(request.query_params.get("as"))
    return render(
        request,
        "residential/about.html",
        me=me,
        area=ABOUT,
        tabs=tabs_for(me),
        blurb=(
            "Short records of the support residential staff give students,"
            " seen by whoever needs them and no one else by default."
        ),
        back=about_back(return_to),
        version=app_version("supportlogs"),
    )
