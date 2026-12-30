"""AD3 rung 5: when an exercise was closed, and by whom

Revision ID: ad3b1exerciseclosed
Revises: ad3a1applicationversion
Create Date: 2026-12-30

Segment AD3 (`applydesk/guide/segment_AD3_exercise_lifecycle.md`, R8):
``exercise.closed_at`` is an Owner's *Close exercise*, cleared by *Reopen
exercise*, and ``closed_by_id`` the person Home names. Every exercise
from before this is not closed; an archived one stays as it is.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "ad3b1exerciseclosed"
down_revision: str | Sequence[str] | None = "ad3a1applicationversion"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("exercise") as batch:
        batch.add_column(sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True))
        batch.add_column(sa.Column("closed_by_id", sa.Integer(), nullable=True))
        batch.create_foreign_key("fk_exercise_closed_by", "person", ["closed_by_id"], ["id"])


def downgrade() -> None:
    with op.batch_alter_table("exercise") as batch:
        batch.drop_constraint("fk_exercise_closed_by", type_="foreignkey")
        batch.drop_column("closed_by_id")
        batch.drop_column("closed_at")
