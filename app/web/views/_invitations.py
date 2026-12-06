"""Manage Invitations page row builder — Segment 11C Part 1's
consolidated reviewer-centric view at
``/operator/sessions/{id}/invitations``.

Slice 3 of the §12.B ladder (``guide/archive/major_refactor.md``).

Owns the ``InvitationsRow`` dataclass and ``build_invitations_rows``
adapter that joins per-reviewer progress (from
``monitoring.per_reviewer_progress``) with the latest invitation
outbox row's status — in a single batched outbox query
rather than firing N queries per row.

Filter / search helpers (`filter_invitations_rows`,
`invitations_search_options`) and the related
`INVITATIONS_STATUS_OPTIONS` constant live in ``_filters.py``
(PR 4) — they're shared between Invitations and Responses.

Source range in pre-PR-3 ``_legacy.py``: lines 1272-1389.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy.orm import Session

from app.db.models import Invitation, Reviewer, ReviewSession
from app.services import invitations as invitations_service
from app.services import monitoring


@dataclass(frozen=True)
class InvitationsRow:
    reviewer: Reviewer
    invitation: Invitation | None
    email_status: str
    """The latest invitation outbox row's status, or ``"not sent"`` when
    no outbox row exists for this reviewer's invitation or the
    invitation is back at ``pending`` (a regenerate rotated its token):
    ``"not sent"`` or one of ``EMAIL_OUTBOX_STATUSES`` (``"queued"``,
    ``"sending"``, ``"sent"``, ``"failed"``)."""
    email_sent_at: datetime | None
    review_progress_state: str
    """``"not started"`` / ``"in progress"`` / ``"submitted"`` —
    pill_state from ``monitoring.ReviewerProgress``."""
    review_progress_done: int
    review_progress_total: int
    required_fields_done: int
    required_fields_total: int
    last_reminder_at: datetime | None

    @property
    def is_incomplete(self) -> bool:
        # Delegate the "not submitted" rule to the single source (V5).
        return monitoring.is_incomplete_state(self.review_progress_state)

    @property
    def summary_state(self) -> str:
        """Single derived state for the Manage Invitations status filter.

        Collapses the otherwise-orthogonal Email Status + Review
        Progress columns into one bucket the operator filters on.
        Mirrors `spec/operations_pages.md` "Bulk actions" (Groups),
        whose four groups are this filter's.
        """
        # Submitted wins over not invited: a reviewer who submitted by a
        # link that didn't come from an invitation email is *Submitted*
        # (author, 2026-12-05). Any other reviewer whose invitation email
        # was not sent is *Not yet invited*, whatever their progress; so is
        # one whose send failed and who never opened it or started
        # (2026-12-06; `invitations.is_invited`).
        if self.review_progress_state == "submitted":
            return "submitted"
        reached = invitations_service.was_reached(self.invitation, self.review_progress_state)
        if not invitations_service.is_invited(self.email_status, reached=reached):
            return "not_sent"
        if self.review_progress_state == "in progress":
            return "in_progress"
        return "not_started"


def build_invitations_rows(db: Session, review_session: ReviewSession) -> list[InvitationsRow]:
    progress_rows = monitoring.per_reviewer_progress(db, review_session)
    latest_outbox = invitations_service.latest_invitation_outbox_by_reviewer(db, review_session.id)
    out: list[InvitationsRow] = []
    for p in progress_rows:
        outbox_row = latest_outbox.get(p.reviewer.id)
        invitation = p.invitation
        email_sent_at: datetime | None = invitation.sent_at if invitation is not None else None
        email_status = invitations_service.invitation_email_status(invitation, outbox_row)
        out.append(
            InvitationsRow(
                reviewer=p.reviewer,
                invitation=p.invitation,
                email_status=email_status,
                email_sent_at=email_sent_at,
                review_progress_state=p.pill_state,
                review_progress_done=p.completed_count,
                review_progress_total=p.assignment_count,
                required_fields_done=p.required_done,
                required_fields_total=p.required_total,
                last_reminder_at=p.last_reminder_at,
            )
        )
    return out
