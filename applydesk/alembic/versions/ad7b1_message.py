"""AD7B: the emails an exercise sends

Revision ID: ad7b1message
Revises: ad7a4releasereaches
Create Date: 2027-01-01

``message``: one email to one person, queued with what caused it and sent by
the clock. Nothing is queued for what happened before this: a submission made
earlier has no receipt.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "ad7b1message"
down_revision: str | Sequence[str] | None = "ad7a4releasereaches"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "message",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("exercise_id", sa.Integer(), nullable=False),
        sa.Column("person_id", sa.Integer(), nullable=False),
        sa.Column("application_id", sa.Integer(), nullable=True),
        sa.Column("kind", sa.String(24), nullable=False),
        sa.Column("item", sa.String(40), nullable=False),
        sa.Column("audience", sa.String(16), nullable=False),
        sa.Column("occasion", sa.String(160), nullable=False),
        sa.Column("state", sa.String(16), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("queued_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("claimed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("why", sa.String(24), nullable=False),
        sa.Column("address", sa.String(320), nullable=False),
        sa.Column("subject", sa.Text(), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(["exercise_id"], ["exercise.id"], name="fk_message_exercise"),
        sa.ForeignKeyConstraint(["person_id"], ["person.id"], name="fk_message_person"),
        sa.ForeignKeyConstraint(
            ["application_id"], ["application.id"], name="fk_message_application"
        ),
        sa.UniqueConstraint("occasion", name="uq_message_occasion"),
    )
    op.create_index("ix_message_exercise_id", "message", ["exercise_id"])
    op.create_index("ix_message_state_due", "message", ["state", "due_at"])
    op.create_index("ix_message_claimed_at", "message", ["claimed_at"])


def downgrade() -> None:
    op.drop_index("ix_message_claimed_at", table_name="message")
    op.drop_index("ix_message_state_due", table_name="message")
    op.drop_index("ix_message_exercise_id", table_name="message")
    op.drop_table("message")
