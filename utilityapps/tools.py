"""Utilities' tools, in the order the index shows them (segment U7, the
author's mock-up of 2026-12-07). One entry per tool: the index renders
from this list, and the Admin page grants from it (segment U8)."""

from __future__ import annotations

from dataclasses import dataclass

from cordware.identity import Identity


@dataclass(frozen=True)
class Tool:
    """A tool's card: its stable ``key`` (stored with each grant, never
    renamed once granted), its name, its first page within the mount (None
    while it is coming), its kind chip, a line or two about it, and
    whether the Admin page offers it to grant (segment U8, the author's
    Q1: all but the Interop and Mail proofs of concept)."""

    key: str
    name: str
    path: str | None
    kind: str
    blurb: str
    grantable: bool = True

    @property
    def coming(self) -> bool:
        return self.path is None


TOOLS: tuple[Tool, ...] = (
    Tool(
        "email_check",
        "Email Address Checker",
        "/email-check/",
        "Tool",
        "Upload a CSV of addresses; get it back with each address checked against the"
        " directory, its primary email, and the addresses that belong to the same account.",
    ),
    Tool(
        "calibrator",
        "Calibrator",
        None,
        "Coming",
        "Upload a cohort's marks with a weight per column; set a target mean, spread and"
        " bounds, see the calibrated marks live, tweak by hand, and export.",
    ),
    Tool(
        "mail_poc",
        "Mail proof of concept",
        "/mail-poc/",
        "Proof of concept",
        "Send as Cordware's notifications mailbox to picked people at set times, with"
        " nobody signed in; check the token and the mailbox scope.",
        grantable=False,
    ),
    Tool(
        "photo_poc",
        "Photo proof of concept",
        "/photo-poc/",
        "Proof of concept",
        "Upload a photo, crop it to a 4:5 frame with zoom and rotate, and keep it in"
        " Utilities' own database.",
    ),
    Tool(
        "interop_poc",
        "Interop proof of concept",
        "/interop-poc/",
        "Proof of concept",
        "A working model of an application that hands work to Review Robin.",
        grantable=False,
    ),
    Tool(
        "telegram_egress",
        "Telegram egress probe",
        "/diagnostics/telegram-egress",
        "Diagnostic",
        "Checks, from inside the running App Service, whether Telegram's API can be reached.",
    ),
)


#: The grantable tools' keys, the Admin page's columns.
GRANTABLE: tuple[str, ...] = tuple(t.key for t in TOOLS if t.grantable)


def tool(key: str) -> Tool | None:
    return next((t for t in TOOLS if t.key == key), None)


def tools_for(viewer: Identity, granted: frozenset[str]) -> tuple[Tool, ...]:
    """The cards a viewer is shown: every tool, built or coming, for the
    platform super-admin; for a listed user, the granted tools (segment
    U8). A tool the viewer may not use is never named."""
    if viewer.is_super_admin:
        return TOOLS
    return tuple(t for t in TOOLS if t.grantable and t.key in granted)
