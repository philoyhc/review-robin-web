"""reviewers.end_at: a reviewer's own End

Segment 20S rung 3 (``guide/segment_20S_reviewer_end.md``): once a session
has closed and before responses release, an operator sets one reviewer's
End, until which that reviewer alone saves and submits. Null on every
existing reviewer. The downgrade drops it.

Revision ID: c4e2a9f7d1b3
Revises: b8e4f0a3c5d9
Create Date: 2026-12-05
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c4e2a9f7d1b3"
down_revision: str | Sequence[str] | None = "b8e4f0a3c5d9"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("reviewers") as batch:
        batch.add_column(sa.Column("end_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("reviewers") as batch:
        batch.drop_column("end_at")
