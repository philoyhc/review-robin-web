"""The Invitations table card's Bulk actions block (segment 20T,
`guide/segment_20T_invitations_bulk.md`, mockup approved 2026-12-05).

A collapsible block at the top of the toolbar's left pane. It picks
reviewers by the table's status groups (`INVITATIONS_STATUS_OPTIONS`),
every reviewer in a group and never the rows of one page, and offers the
actions of the session's phase:

- Activated and before the review's end: *Close now* / *Open now* (20U);
- Closed and before responses release: *Extend End…* / *Remove
  extensions* (20S).

In any other phase there is no block. This adapter counts each group and,
within it, the reviewers already closed early and already extended, so
the count line can say who an action reaches.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.db.models import ReviewSession
from app.services import reviewer_end
from app.services import session_lifecycle as lifecycle

from ._filters import INVITATIONS_STATUS_OPTIONS
from ._invitations import InvitationsRow

#: The phase that offers *Close now* / *Open now*.
PHASE_OPEN = "open"
#: The phase that offers *Extend End…* / *Remove extensions*.
PHASE_CLOSED = "closed"

#: Ticked by default: every group but *Submitted*, which is everyone who
#: hasn't submitted (author, 2026-12-05).
DEFAULT_UNTICKED = frozenset({"submitted"})


@dataclass(frozen=True)
class BulkGroup:
    key: str
    label: str
    count: int
    #: Reviewers in the group closed with *Close now* (20U).
    closed: int
    #: Reviewers in the group with an End of their own that counts (20S).
    extended: int
    ticked: bool


@dataclass(frozen=True)
class BulkActions:
    phase: str
    groups: tuple[BulkGroup, ...]


def bulk_phase(review_session: ReviewSession) -> str | None:
    """Which pair of actions the session's phase offers, or ``None``."""
    if reviewer_end.close_open_refusal(review_session) is None:
        return PHASE_OPEN
    if lifecycle.reviewer_end_refusal(review_session) is None:
        return PHASE_CLOSED
    return None


def build_bulk_actions(
    review_session: ReviewSession, rows: list[InvitationsRow]
) -> BulkActions | None:
    """The block's groups and phase, from every row of the table (not
    one page's), or ``None`` when the phase offers no bulk action."""
    phase = bulk_phase(review_session)
    if phase is None:
        return None
    groups: list[BulkGroup] = []
    for key, label in INVITATIONS_STATUS_OPTIONS:
        members = [row.reviewer for row in rows if row.summary_state == key]
        groups.append(
            BulkGroup(
                key=key,
                label=label,
                count=len(members),
                closed=sum(1 for r in members if lifecycle.reviewer_closed_early(r)),
                extended=sum(
                    1
                    for r in members
                    if lifecycle.reviewer_end_applies(review_session, r) is not None
                ),
                ticked=key not in DEFAULT_UNTICKED,
            )
        )
    return BulkActions(phase=phase, groups=tuple(groups))
