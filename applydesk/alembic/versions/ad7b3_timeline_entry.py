"""AD7B: what an operator adds to an exercise's timeline

Revision ID: ad7b3timelineentry
Revises: ad7b2releasenotified
Create Date: 2027-01-01

``timeline_entry``: an announcement, or with a date a milestone. Taken down
rather than edited or deleted.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "ad7b3timelineentry"
down_revision: str | Sequence[str] | None = "ad7b2releasenotified"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "timeline_entry",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("exercise_id", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("on_day", sa.Date(), nullable=True),
        sa.Column("audience", sa.String(16), nullable=False),
        sa.Column("emailed", sa.Integer(), nullable=False),
        sa.Column("posted_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("posted_by_id", sa.Integer(), nullable=True),
        sa.Column("taken_down_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("taken_down_by_id", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(
            ["exercise_id"], ["exercise.id"], name="fk_timeline_entry_exercise"
        ),
        sa.ForeignKeyConstraint(
            ["posted_by_id"], ["person.id"], name="fk_timeline_entry_posted_by"
        ),
        sa.ForeignKeyConstraint(
            ["taken_down_by_id"], ["person.id"], name="fk_timeline_entry_taken_down_by"
        ),
    )
    op.create_index("ix_timeline_entry_exercise_id", "timeline_entry", ["exercise_id"])


def downgrade() -> None:
    op.drop_index("ix_timeline_entry_exercise_id", table_name="timeline_entry")
    op.drop_table("timeline_entry")
