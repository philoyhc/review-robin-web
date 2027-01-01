"""Templates, mount-aware URLs and the page chrome for ApplyDesk, after
Residential's `residentialapps/web/urls.py`, which it may not import
(`applydesk/spec/architecture.md`, "Import boundaries").

The application is mounted at `/applydesk`, the ``root_path`` in the ASGI
scope. Templates write app-relative paths through ``url()``, which adds
the prefix once; ``host_url()`` marks a path that is the host's (the
landing page, ``/``, and Easy Auth's ``/.auth/…``) and emits it unchanged;
comparisons read ``is_here()``.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from pathlib import Path
from typing import Any, Protocol, TypedDict

from fastapi import Request
from fastapi.templating import Jinja2Templates
from jinja2 import pass_context
from jinja2.runtime import Context
from starlette.requests import HTTPConnection
from starlette.responses import Response

from applydesk import clock, photos, sample_data, tones, workflow
from applydesk.gate import is_operator
from applydesk.gate import viewer as gate_viewer
from cordware import version
from cordware.identity import FakeSwitch, current_identity, fake_switches, institution_name


def root_path(request: HTTPConnection) -> str:
    return request.scope.get("root_path", "").rstrip("/")


def url_path(request: HTTPConnection, path: str | None) -> str:
    """An app-relative ``path`` with the mount's prefix; anything else
    (``#…``, ``?…``, ``//…``, ``/.auth/…``) unchanged; empty stays empty."""
    if not path:
        return ""
    if path.startswith("/") and not path.startswith(("//", "/.auth/")):
        return root_path(request) + path
    return path


def app_path(request: HTTPConnection) -> str:
    """The request path relative to the mount, for comparisons."""
    path = request.url.path
    prefix = root_path(request)
    if prefix and (path == prefix or path.startswith(prefix + "/")):
        return path[len(prefix) :] or "/"
    return path


templates = Jinja2Templates(directory=str(Path(__file__).resolve().parent / "templates"))


@pass_context
def _url(context: Context, path: str | None) -> str:
    return url_path(context["request"], path)


@pass_context
def _is_here(context: Context, path: str) -> bool:
    return app_path(context["request"]) == path


def _host_url(path: str) -> str:
    return path


class _HasGlobals(Protocol):
    globals: dict[str, object]


def _add_globals(env: _HasGlobals, **values: object) -> None:
    """Jinja infers `Environment.globals` from a literal, partly untyped:
    it is reached through this, typed once (as in `utilityapps/web.py`)."""
    env.globals.update(values)


_add_globals(templates.env, url=_url, is_here=_is_here, host_url=_host_url)


# A local run's *Switch to …* in the account menu (segment AD2X): to the
# second account lands on the User Lobby, back to the operator on the
# Operator Lobby (author, 2026-11-29).
def _fake_switches(request: Request) -> tuple[FakeSwitch, ...]:
    return fake_switches(request, lands=(url_path(request, "/operator"), url_path(request, "/me")))


_add_globals(templates.env, fake_switches=_fake_switches)


def app_version() -> str:
    """Apply Desk's version (AD1U Item 6, segment 21G): its own
    ``APPLYDESK_VERSION``, else the release's ``APP_VERSION``, else ``dev``.
    The account menu's stamp and `/about` both read it."""
    return version.app_version("applydesk")


_add_globals(templates.env, app_version=app_version)

#: The pages a *Back to …* link may return to, each with how it names
#: them (Admin's, segment AD2A; the account pages', AD1U Item 6): only an
#: Apply Desk page path, matched whole, so no query, fragment or dot
#: segment rides along (bug sweep at the AD2A close). The Lobby's first:
#: the exercise pattern would match ``archived`` too (the cold read).
_BACK = (
    (re.compile(r"/operator/exercises(/archived)?"), "Back to Operator Lobby"),
    (re.compile(r"/operator/exercises/[a-z0-9]+(/[a-z0-9_-]+)*"), "Back to the exercise"),
    (re.compile(r"/admin(/[a-z0-9_-]+)*"), "Back to Admin"),
    (re.compile(r"/me(/[a-z0-9_-]+)*"), "Back to User Lobby"),
    # The account menu's own pages, opened from one another (Codex on #4483).
    (re.compile(r"/about"), "Back to About"),
    (re.compile(r"/guide"), "Back to Guide"),
    (re.compile(r"/operator/settings"), "Back to Settings"),
)


def back_link(return_to: str, fallback: tuple[str, str]) -> tuple[str, str]:
    """Where *Back to …* goes and what it says: ``return_to`` when it is
    one of Apply Desk's pages, else ``fallback``."""
    for pattern, label in _BACK:
        if pattern.fullmatch(return_to):
            return return_to, label
    return fallback


# The exercise's help contact and timezone, read on Home and on every
# gate's card (AD1G amendment).
_add_globals(templates.env, help_contact=sample_data.help_contact, timezone=sample_data.timezone)
# Each state's chip tone, one map for every page (ruling 64, U1).
_add_globals(templates.env, tone=tones.tone, short_at=clock.short_at)
_add_globals(templates.env, email_anchor=workflow.email_anchor)

APP_NAME = "Apply Desk"

#: The largest post an operator page takes, in bytes (segment AD1N; kept
#: by AD2G when the scratch store it came with went).
MAX_BODY = 256 * 1024

OPERATOR_LOBBY, USER_LOBBY = "Operator Lobby", "User Lobby"
#: The platform super-admin's pages (ruling 75), after Review Robin's
#: Admin: reached from the account menu, not the switcher
#: (`cordware/spec/header_chrome.md` §4).
ADMIN = "Admin"

#: The switcher's places (`cordware/spec/header_chrome.md` §3), named as Review
#: Robin's are (author, 2026-11-13): the Operator Lobby for an operator
#: (`gate.is_operator`), the User Lobby for anyone signed in (segment AD4C;
#: deployed, only the super-admin before it, the author's ruling at the
#: AD2A close).
PLACES: tuple[Mapping[str, Any], ...] = (
    {"label": OPERATOR_LOBBY, "path": "/operator/exercises", "operators": True},
    {"label": USER_LOBBY, "path": "/me", "operators": False, "participants": True},
)


#: An exercise's pages beyond Home, in the chrome's two rows (ruling 14;
#: Gates folded into Process, Panels in its slot, by ruling 20):
#: (path segment, tab label).
SETUP_PAGES: tuple[tuple[str, str], ...] = (
    ("process", "Process"),
    # Who sees what of a dossier (ruling 79; segment AD2V).
    ("visibility", "Visibility"),
    # Shown only while the Form is for invitees (segment AD2N).
    ("invitees", "Invitees"),
    ("form", "Form"),
    ("panels", "Panels"),
    ("emails", "Emails"),
)
OPERATIONS_PAGES: tuple[tuple[str, str], ...] = (
    ("dossiers", "Dossiers"),
    ("evaluations", "Evaluations"),
    ("messages", "Messages"),
    ("extract", "Extract data"),
)


def exercise_nav(exercise_id: str, current: str) -> Mapping[str, Any]:
    """An exercise's chrome (ruling 14, segment AD1D): Home, then the
    Setup and Operations rows, each tab's path, and the page showing
    (``current``: "" for Home, else a path segment)."""
    base = f"/operator/exercises/{exercise_id}"

    def row(pages: tuple[tuple[str, str], ...]) -> list[Mapping[str, Any]]:
        return [
            {"label": label, "path": f"{base}/{key}", "on": key == current} for key, label in pages
        ]

    # The Invitees tab only while the Form is for invitees (segment AD2N);
    # its page answers either way.
    from applydesk import invitees

    shown = tuple(p for p in SETUP_PAGES if p[0] != "invitees" or invitees.tab_shown(exercise_id))
    setup, operations = row(shown), row(OPERATIONS_PAGES)
    return {
        "home": {"label": "Exercise Home", "path": base, "on": current == ""},
        "setup": setup,
        "operations": operations,
        "setup_on": any(t["on"] for t in setup),
        "operations_on": any(t["on"] for t in operations),
    }


def initials(label: str) -> str:
    parts = [p for p in label.replace("@", " ").split() if p[:1].isalpha()]
    return "".join(p[0] for p in parts[:2]).upper() or "?"


def viewer_is_super_admin(request: Request) -> bool:
    return gate_viewer(request).is_super_admin


def render(
    request: Request,
    template: str,
    *,
    area: str,
    nav: Mapping[str, Any] | None = None,
    status_code: int = 200,
    **context: Any,
) -> Response:
    """A page in the shared bar (`cordware/spec/header_chrome.md`): the app icon,
    the workspace's top line over ``area``, the switcher and the account
    menu; on an exercise's pages, ``nav``, its chrome (ruling 14)."""
    viewer = current_identity(request)
    operator = is_operator(request)
    super_admin = viewer_is_super_admin(request)
    admin = super_admin or gate_viewer(request).is_admin
    return templates.TemplateResponse(
        request,
        template,
        {
            "app_name": APP_NAME,
            # Operator work surfaces, Admin's included (AD1U Item 1): Review
            # Robin's left-aligned wide layout, not the participant's column.
            "operator_page": app_path(request).startswith(("/operator", "/admin")),
            "area": area,
            "places": [
                p
                for p in PLACES
                if (operator or not p["operators"])
                and (viewer is not None or not p.get("participants"))
            ],
            # The account menu's Admin, for the super-admin, carrying the
            # page to come back to; omitted on the Admin pages (§4).
            "admin_entry": admin and not app_path(request).startswith("/admin"),
            "viewer_is_admin": admin and not super_admin,
            # AD1U Item 6: Settings is an operator's, as Review Robin's.
            "settings_entry": operator,
            "here_path": app_path(request),
            "nav": nav,
            "top_line": institution_name(),
            "viewer": viewer,
            "initials": initials(viewer.display_label) if viewer else "?",
            **context,
        },
        status_code=status_code,
    )


class Pictures(TypedDict):
    """What `_answer_value.html` reads of an application's pictures."""

    pictures: dict[str, str]
    pictures_gone: dict[str, str]


def pictures_at(
    request: Request, held: Mapping[str, photos.Held], base: str, zone: str, *, named: bool = False
) -> Pictures:
    """What `_answer_value.html` reads: ``pictures``, each picture held by
    question key, at its route under ``base`` (segment AD4E), and
    ``pictures_gone``, the words in place of each deleted when the exercise
    was archived (segment AD3, R9); ``named`` for its applicant's own page."""
    return {
        "pictures": {
            key: url_path(request, f"{base}{key}.jpg")
            for key, h in held.items()
            if h.deleted_at is None
        },
        "pictures_gone": {
            key: h.gone(zone, named=named) for key, h in held.items() if h.deleted_at is not None
        },
    }


def picture_response(request: Request, kept: Any) -> Response:
    """A kept picture (segment AD4E, `photos.Kept`), never cached and never
    at a public URL: each route decides who reads it. An unchanged one
    answers 304 to its ETag."""
    if kept is None:
        from fastapi import HTTPException

        raise HTTPException(status_code=404)
    etag = f'"{kept.sha256}"'
    headers = {"Cache-Control": "private, no-store", "ETag": etag}
    if request.headers.get("if-none-match") == etag:
        return Response(status_code=304, headers=headers)
    return Response(kept.content, media_type=kept.content_type, headers=headers)
