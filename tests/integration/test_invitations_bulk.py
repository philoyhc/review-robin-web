"""The Invitations table card's Bulk actions block (segment 20T rung 3,
scaffold; `guide/segment_20T_invitations_bulk.md`).

Collapsed by default, at the top of the toolbar's left pane above Show
columns. Its groups are the table's status groups, with counts over every
row; the phase decides the pair of actions, and other phases show none."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.db.models import ReviewSession

from .test_reviewer_refused_writes import _ready_session


def _page(client: TestClient, review_session: ReviewSession, query: str = "") -> str:
    return client.get(f"/operator/sessions/{review_session.public_id}/invitations{query}").text


def _block(page: str) -> str:
    start = page.index("data-bulk-actions")
    return page[start : page.index("</details>", start)]


def test_activated_offers_close_and_open_collapsed(client: TestClient, db: Session) -> None:
    review_session = _ready_session(client, db, code="bulk-open")
    page = _page(client, review_session)
    assert '<details class="bulk-actions" data-bulk-actions>' in page  # closed by default
    block = _block(page)
    assert "data-bulk-close-now" in block and "data-bulk-open-now" in block
    assert "data-bulk-extend" not in block
    # Above Show columns, in the left pane.
    assert page.index("data-bulk-actions") < page.index("toolbar-pane toolbar-right")


def test_groups_carry_counts_and_the_default(client: TestClient, db: Session) -> None:
    review_session = _ready_session(client, db, code="bulk-groups")
    block = _block(_page(client, review_session))
    for label in ("Not yet sent", "Sent, not started", "In progress", "Submitted"):
        assert label in block
    submitted = block[block.index('value="submitted"') :]
    assert "checked" not in submitted[: submitted.index(">")]
    not_started = block[block.index('value="not_started"') :]
    assert "checked" in not_started[: not_started.index(">")]


def test_closed_offers_extend_and_remove(client: TestClient, db: Session) -> None:
    review_session = _ready_session(client, db, code="bulk-closed")
    client.post(f"/operator/sessions/{review_session.public_id}/workflow/close")
    block = _block(_page(client, review_session))
    assert "data-bulk-extend" in block and "data-bulk-remove" in block
    assert "data-bulk-close-now" not in block
    opened = _page(client, review_session, "?bulk=extend")
    assert '<details class="bulk-actions" data-bulk-actions open>' in opened
    assert "data-bulk-extend-form" in _block(opened)


def test_no_block_in_other_phases(client: TestClient, db: Session) -> None:
    review_session = _ready_session(client, db, code="bulk-none")
    review_session.deadline = datetime.now(UTC) - timedelta(minutes=1)
    db.commit()
    client.post(f"/operator/sessions/{review_session.public_id}/workflow/close")
    review_session.responses_release_at = datetime.now(UTC) - timedelta(minutes=1)
    db.commit()
    assert "data-bulk-actions" not in _page(client, review_session)
