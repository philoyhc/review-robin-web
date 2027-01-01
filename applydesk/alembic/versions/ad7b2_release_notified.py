"""AD7B: which releases have had their emails queued

Revision ID: ad7b2releasenotified
Revises: ad7b1message
Create Date: 2027-01-01

``outcome_release.notified_at``: when a release's outcome notices were
queued, empty until it opens. Every release made before this counts as dealt
with, one still to open included, as its operator was told it emails nobody.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "ad7b2releasenotified"
down_revision: str | Sequence[str] | None = "ad7b1message"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "outcome_release", sa.Column("notified_at", sa.DateTime(timezone=True), nullable=True)
    )
    release = sa.table("outcome_release", sa.column("notified_at"), sa.column("released_at"))
    op.execute(sa.update(release).values(notified_at=release.c.released_at))


def downgrade() -> None:
    op.drop_column("outcome_release", "notified_at")
