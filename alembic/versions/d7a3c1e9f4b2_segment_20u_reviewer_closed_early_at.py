"""reviewers.closed_early_at: one reviewer closed before the session's End

Segment 20U rung 2 (``guide/segment_20U_reviewer_early_end.md``): an
operator's *Close now* on a reviewer's Invitation card stamps the moment;
until *Open now* (or a later End of their own) clears it, that reviewer
may not save or submit. Null on every existing reviewer. The downgrade
drops it.

Revision ID: d7a3c1e9f4b2
Revises: c4e2a9f7d1b3
Create Date: 2026-12-05
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "d7a3c1e9f4b2"
down_revision: str | Sequence[str] | None = "c4e2a9f7d1b3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("reviewers") as batch:
        batch.add_column(sa.Column("closed_early_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("reviewers") as batch:
        batch.drop_column("closed_early_at")
