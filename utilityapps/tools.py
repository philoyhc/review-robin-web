"""Utilities' tools, in the order the index shows them (segment U7, the
author's mock-up of 2026-12-07). One entry per tool: the index renders
from this list alone, and the admin work will grant from it."""

from __future__ import annotations

from dataclasses import dataclass

from cordware.identity import Identity


@dataclass(frozen=True)
class Tool:
    """A tool's card: its name, its first page within the mount (None
    while it is coming), its kind chip and a line or two about it."""

    name: str
    path: str | None
    kind: str
    blurb: str

    @property
    def coming(self) -> bool:
        return self.path is None


TOOLS: tuple[Tool, ...] = (
    Tool(
        "Email Address Checker",
        "/email-check/",
        "Tool",
        "Upload a CSV of addresses; get it back with each address checked against the"
        " directory, its primary email, and the addresses that belong to the same account.",
    ),
    Tool(
        "Calibrator",
        None,
        "Coming",
        "Upload a cohort's marks with a weight per column; set a target mean, spread and"
        " bounds, see the calibrated marks live, tweak by hand, and export.",
    ),
    Tool(
        "Mail proof of concept",
        "/mail-poc/",
        "Proof of concept",
        "Send as Cordware's notifications mailbox to picked people at set times, with"
        " nobody signed in; check the token and the mailbox scope.",
    ),
    Tool(
        "Photo proof of concept",
        "/photo-poc/",
        "Proof of concept",
        "Upload a photo, crop it to a 4:5 frame with zoom and rotate, and keep it in"
        " Utilities' own database.",
    ),
    Tool(
        "Interop proof of concept",
        "/interop-poc/",
        "Proof of concept",
        "A working model of an application that hands work to Review Robin.",
    ),
    Tool(
        "Telegram egress probe",
        "/diagnostics/telegram-egress",
        "Diagnostic",
        "Checks, from inside the running App Service, whether Telegram's API can be reached.",
    ),
)


def tools_for(viewer: Identity) -> tuple[Tool, ...]:
    """The tools a viewer is shown: every one, built or coming, for the
    platform super-admin, whose access every tool's gate checks
    (`utilityapps/access.py`); none for anyone else until tools can be
    granted (segment U7, "Semantics")."""
    return TOOLS if viewer.is_super_admin else ()
