"""Residential Operations' page rendering: its templates and the chrome's
context (`residentialapps/spec/residentialops_ui.md` §2)."""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any
from urllib.parse import quote

from starlette.requests import Request
from starlette.responses import Response

from cordware.identity import current_identity
from residentialapps.residentialops import sample_data, sample_leave
from residentialapps.web.pages import (
    ABOUT_LINK,
    desktop_oriented,
    initials,
    split_areas,
    top_line,
)
from residentialapps.web.pages import (  # for the routes
    placeholders_previewers_only as placeholders_previewers_only,
)
from residentialapps.web.pages import ra_pages_previewers as ra_pages_previewers
from residentialapps.web.pages import ra_preview_only as ra_preview_only
from residentialapps.web.urls import app_path, templates

TEMPLATES = templates([Path(__file__).resolve().parent / "templates"])

APP_NAME = "Residential Operations"


def choices(viewer: str) -> list[dict[str, str]]:
    """The applications a sample viewer reaches, each at its own entry
    point: RA Leave's RA, staff or admin side by who they are; Rosters and
    Sys admin for sys admins only (the landing's cards)."""
    is_ra = any(ra.name == viewer for ra in sample_data.RAS)
    # Staff see RA Leave only while they oversee some RA (author, 2026-10-29).
    is_staff = any(name == viewer for name, _ in sample_leave.STAFF_VIEWERS) and bool(
        sample_leave.scope(viewer)
    )
    is_sys_admin = any(name == viewer for name, *_ in sample_data.SYS_ADMINS)
    staff_query = "" if viewer == sample_leave.STAFF_VIEWERS[0][0] else f"?as={quote(viewer)}"
    found: list[dict[str, str]] = []
    if is_ra:
        ra_query = "" if viewer == sample_leave.VIEWER else f"?as={quote(viewer)}"
        found.append(
            {
                "label": "RA Leave",
                "path": "/ra-leave/" + ra_query,
                "what": "Your balance, apply for leave, cover asked of you",
            }
        )
    elif is_staff:
        found.append(
            {
                "label": "RA Leave",
                "path": "/ra-leave/staff/" + staff_query,
                "what": "Decisions awaiting you and your Precinct's leave",
            }
        )
    # RA Events is hidden from RAs for now (author, 2026-11-09): an RA's
    # landing and switcher offer RA Leave alone.
    if not is_ra:
        found.append({"label": "RA Events", "path": "", "what": "Coming later"})
    if is_sys_admin:
        found += [
            {
                "label": "RA Leave admin",
                "path": "/ra-leave/admin/",
                "what": "Policy, entitlements, approval chain, applications, appeals",
            },
            {
                "label": "Rosters and setup",
                "path": "/rosters/",
                "what": "Setup, rosters and assignments",
            },
            {"label": "Sys admin", "path": "/sys-admin/", "what": "Audit log and sys admin grants"},
        ]
    return found


def areas_for(viewer: str) -> tuple[dict[str, str | None], ...]:
    """The switcher for a sample viewer (§2): the landing, then what they
    reach, carrying a staff viewer's `?as=`."""
    # The landing knows its own viewers; anyone else goes to its default.
    known = (
        viewer in dict(sample_data.LANDING_VIEWERS) and viewer != sample_data.LANDING_VIEWERS[0][0]
    )
    landing = f"/?as={quote(viewer)}" if known else "/"
    return (
        {"label": "Home", "path": landing},
        *({"label": c["label"], "path": c["path"] or None} for c in choices(viewer)),
    )


LEAVE_ADMIN_TABS: tuple[dict[str, str | None], ...] = (
    {"label": "Dashboard", "path": "/ra-leave/admin/"},
    {"label": "Policy", "path": "/ra-leave/admin/policy"},
    {"label": "Entitlements", "path": "/ra-leave/admin/entitlements"},
    {"label": "Approval chain", "path": "/ra-leave/admin/routing"},
    # Leave records (author, 2026-11-10; Applications until then).
    {"label": "Records", "path": "/ra-leave/admin/records"},
    # Appeals left the admin pages (author, 2026-11-10): handled on the
    # staff side; the old path redirects there.
)


def leave_ra_tabs(appeals: bool, query: str = "") -> tuple[dict[str, str | None], ...]:
    """An RA's tabs, carrying the sample viewer (`?as=`); Extra leave only
    while the RA may send an appeal."""
    return tuple(
        {"label": label, "path": path, "query": query}
        for label, path in (
            ("Home", "/ra-leave/"),
            ("Apply", "/ra-leave/apply"),
            *((("Extra leave", "/ra-leave/appeal"),) if appeals else ()),
            ("Cover", "/ra-leave/cover"),
            ("History", "/ra-leave/history"),
        )
    )


def leave_staff_tabs(query: str = "", appeals: bool = False) -> tuple[dict[str, str | None], ...]:
    """A staff member's tabs, the same for every staff member who oversees
    RAs, carrying the sample viewer (`?as=`); Appeals while the Master
    decides appeals."""
    return tuple(
        {"label": label, "path": path, "query": query}
        for label, path in (
            ("Home", "/ra-leave/staff/"),
            # Records (author, 2026-11-10; Leave records, Precinct, or My
            # Precinct for an RF, before; Decided folded into it).
            ("Records", "/ra-leave/staff/records"),
            *((("Appeals", "/ra-leave/staff/appeals"),) if appeals else ()),
        )
    )


ROSTER_TABS: tuple[dict[str, str | None], ...] = (
    {"label": "Home", "path": "/rosters/"},
    {"label": "Assignments", "path": "/rosters/assignments"},
    {"label": "Staff roster", "path": "/rosters/staff"},
    {"label": "RA roster", "path": "/rosters/ras"},
)


async def sample_preview(request: Request) -> None:
    """The appeal mode this browser previews (`Leave policy`'s sample
    switch, audit 2026-10-29), set for the request before any page reads the
    policy. Async, so the value carries into the threadpool the page runs in."""
    mode = request.cookies.get(sample_leave.PREVIEW_COOKIE)
    if mode in sample_leave.APPEAL_MODES:
        sample_leave.APPEALS_PREVIEW.set(mode)


def _areas_and_account(
    areas: tuple[dict[str, str | None], ...],
) -> dict[str, tuple[Mapping[str, str | None], ...]]:
    """The switcher's places, and the account menu's entries with About
    last (segment 21G). A page with neither (not registered) stays
    without, so the bar stays static, as Support Logs'."""
    places, account = split_areas(areas)
    if not places and not account:
        return {"areas": places, "account_links": account}
    return {"areas": places, "account_links": (*account, ABOUT_LINK)}


def render(
    request: Request,
    template: str,
    *,
    area: str,
    tabs: tuple[dict[str, str | None], ...] = (),
    areas: tuple[dict[str, str | None], ...] | None = None,
    **context: Any,
) -> Response:
    viewer = current_identity(request)
    return TEMPLATES.TemplateResponse(
        request,
        template,
        {
            "app_key": "residentialops",
            "desktop_page": desktop_oriented("residentialops", app_path(request)),
            "app_name": APP_NAME,
            "unit_name": sample_data.UNIT_NAME,
            "top_line": top_line(sample_data.UNIT_NAME),
            "area": area,
            # A sys admin's pages default to the sample Leave admin's switcher
            # (§2), as RA Leave admin's do; a path of None is an area not
            # built yet.
            # Sys admin is the account's, in its menu, not a place (§4).
            **_areas_and_account(areas_for(sample_leave.CANCELLED_BY) if areas is None else areas),
            "tabs": tabs,
            "viewer": viewer,
            "initials": initials(viewer.display_label) if viewer else "?",
            **context,
        },
    )
