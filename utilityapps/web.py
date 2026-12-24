"""Templates and mount-aware URLs for Utilities, after Residential's
`residentialapps/web/urls.py`, which it may not import
(`utilityapps/spec/utilities.md` "Import boundaries").

The application is mounted at `/utilities`, the ``root_path`` in the ASGI
scope. Templates write app-relative paths through ``url()``, which adds
the prefix once; ``host_url()`` marks a path that is the host's (the
landing page, ``/``) and emits it unchanged.
"""

from __future__ import annotations

from pathlib import Path
from typing import Protocol

from fastapi.templating import Jinja2Templates
from jinja2 import pass_context
from jinja2.runtime import Context
from starlette.requests import HTTPConnection, Request

from cordware.identity import Identity, current_identity, fake_switches, institution_name


def url_path(request: HTTPConnection, path: str) -> str:
    """An app-relative ``path`` with the mount's prefix; anything else
    (``#…``, ``?…``, ``//…``, Easy Auth's ``/.auth/…``) unchanged."""
    if path.startswith("/") and not path.startswith(("//", "/.auth/")):
        return request.scope.get("root_path", "").rstrip("/") + path
    return path


def own_path(back: str) -> bool:
    """Whether ``back`` is a path under the application: one leading
    slash, not Easy Auth's ``/.auth/…`` (the host's, which signs a person
    out or in), no backslash, control character or trailing space (a
    browser reads the first as a slash and drops the others), and no ``.``
    or ``..`` segment, plain or as ``%2e``, which it resolves off the mount."""
    if not back.startswith("/") or back.startswith(("//", "/.auth/")):
        return False
    path = back.split("?", 1)[0].split("#", 1)[0]
    if "\\" in path or back.endswith(" ") or any(c < " " for c in back):
        return False
    return all(seg.lower().replace("%2e", ".") not in (".", "..") for seg in path.split("/"))


templates = Jinja2Templates(directory=str(Path(__file__).resolve().parent / "templates"))


@pass_context
def _url(context: Context, path: str) -> str:
    return url_path(context["request"], path)


def _host_url(path: str) -> str:
    return path


class _HasGlobals(Protocol):
    globals: dict[str, object]


def _add_globals(env: _HasGlobals, **values: object) -> None:
    """Jinja infers `Environment.globals` from a literal, partly untyped:
    it is reached through this, typed once."""
    env.globals.update(values)


#: The switcher's places, in order (`cordware/spec/header_chrome.md` §3).
#: Admin joins them with the grant work (segment U7, "Semantics").
PLACES: tuple[tuple[str, str], ...] = (("All tools", "/"),)


def initials(label: str) -> str:
    """The avatar's letters: the first two words' initials, as Apply Desk's."""
    parts = [p for p in label.replace("@", " ").split() if p[:1].isalpha()]
    return "".join(p[0] for p in parts[:2]).upper() or "?"


def app_path(request: HTTPConnection) -> str:
    """The request's path within the mount, ``/`` for the index."""
    root = request.scope.get("root_path", "").rstrip("/")
    path = request.url.path
    return path[len(root) :] or "/" if root and path.startswith(root) else path


def chrome(request: Request) -> dict[str, object]:
    """What the bar needs on every page (segment U7): the viewer, or None,
    their initials, the workspace's top line, the switcher's places with
    the current one marked, and the account menu's entries, each omitted
    on its own page (`cordware/spec/header_chrome.md` §4, segment 21G)."""
    viewer: Identity | None = current_identity(request)
    here = app_path(request)
    return {
        "viewer": viewer,
        "initials": initials(viewer.display_label) if viewer else "?",
        "top_line": institution_name(),
        # The account menu's Admin (`cordware/spec/header_chrome.md` §4):
        # the super-admin's, omitted on the Admin page itself.
        "admin_entry": bool(viewer and viewer.is_super_admin) and not here.startswith("/admin"),
        "about_entry": here != "/about",
        # Where About goes back to: this page, or for a result a form
        # posted (`/calibrator/load`, `/diagnostics/telegram-egress/run`),
        # the tool's own page above it, which a GET reaches (Codex on #4486).
        "here": here if request.method == "GET" else here.rsplit("/", 1)[0] or "/",
        "places": [
            {"label": label, "path": path, "current": here == path} for label, path in PLACES
        ],
    }


_add_globals(
    templates.env, url=_url, host_url=_host_url, chrome=chrome, fake_switches=fake_switches
)
