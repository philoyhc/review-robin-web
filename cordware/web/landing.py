"""The host's landing page at `/` (segment 21D; v0.8 §1).

It wears Cordware's top bar, as every application does
(`cordware/spec/header_chrome.md`), and shows the mounted applications as
cards in the registry's order, each its icon, its name (the link) and a
line about it, three across, with the sign-in details as a card of their
own in the fourth column (author, 2026-12-07). Each application gates its
own routes, so the page requires no identity; an application whose pages
answer only some people names its gate in the registry (`shown_to`), and
its card shows to them alone, so no card leads to a 404. A check that
fails hides its card. An application mounted at `/` owns `/`, and the
host adds nothing there.

For diagnosis it shows who the request is signed in as, if anyone: the
address the applications match on, the UPN and the mail beside it
(author, 2026-10-26 and 2026-10-31). The raw claims Easy Auth passed
are a super-admin's alone, since they carry session internals; never
for the fake identity. The details are the viewer's own sign-in, so the
page is never cached. The bar's account menu offers *About* and, on a
local run, *Switch to …* (segment 21G).
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import Response
from fastapi.templating import Jinja2Templates

from cordware.identity import (
    Identity,
    current_identity,
    extract_claims,
    fake_switches,
    institution_name,
)
from cordware.version import app_version

_templates = Jinja2Templates(directory=str(Path(__file__).parent / "templates"))
_templates.env.globals.update(  # pyright: ignore[reportUnknownMemberType]  -- Jinja types globals partly
    fake_switches=fake_switches
)
log = logging.getLogger("cordware")


@dataclass(frozen=True)
class LandingLink:
    """One mounted application as the landing page shows it."""

    title: str
    path: str
    icon: str = ""
    blurb: str = ""
    shown_to: Callable[[Identity | None], bool] | None = None

    def shown(self, identity: Identity | None) -> bool:
        """Whether this card shows to ``identity``; a check that fails hides it."""
        if self.shown_to is None:
            return True
        try:
            return bool(self.shown_to(identity))
        except Exception:  # an application's gate; the page must still render
            log.exception("landing: the check for %s failed; its card is hidden", self.title)
            return False

    @property
    def href(self) -> str:
        """The application's root, with the slash its own `/` route needs."""
        return self.path if self.path.endswith("/") else f"{self.path}/"


def add_landing_page(host: FastAPI, links: Sequence[LandingLink]) -> None:
    """Register `/` on ``host`` unless an application is mounted there.

    Call it before mounting, so the host's `/` answers ahead of a mount."""
    if any(link.path == "/" for link in links):
        return

    @host.get("/", include_in_schema=False, name="cordware_landing")
    def landing(request: Request) -> Response:
        root = request.scope.get("root_path", "")
        identity = current_identity(request)
        show_claims = identity is not None and not identity.is_fake and identity.is_super_admin
        response = _templates.TemplateResponse(
            request,
            "landing.html",
            {
                "links": [
                    (link.title, f"{root}{link.href}", link.icon, link.blurb)
                    for link in links
                    if link.shown(identity)
                ],
                "any_mounted": bool(links),
                "identity": identity,
                "initials": initials(identity.display_label) if identity else "?",
                "top_line": institution_name(),
                "claims": extract_claims(request) if show_claims else [],
                "root": root,
            },
        )
        response.headers["Cache-Control"] = "no-store"
        return response

    @host.get("/about", include_in_schema=False, name="cordware_about")
    def about(request: Request) -> Response:
        """The host's About (segment 21G): what Cordware is, and its own
        version, ``CORDWARE_VERSION``: only a change to the host moves it
        (author, 2026-12-17)."""
        identity = current_identity(request)
        return _templates.TemplateResponse(
            request,
            "about.html",
            {
                "identity": identity,
                "initials": initials(identity.display_label) if identity else "?",
                "top_line": institution_name(),
                "root": request.scope.get("root_path", ""),
                "on_about": True,
                "version": app_version("cordware"),
            },
        )


def initials(label: str) -> str:
    """The avatar's letters: the first two words' initials, as the
    applications' bars draw them."""
    parts = [p for p in label.replace("@", " ").split() if p[:1].isalpha()]
    return "".join(p[0] for p in parts[:2]).upper() or "?"
