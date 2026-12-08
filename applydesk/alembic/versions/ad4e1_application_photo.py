"""AD4E: a photo question's answer

Revision ID: ad4e1applicationphoto
Revises: ad2t1gatelifecycle
Create Date: 2026-12-08

Segment AD4E (`applydesk/guide/segment_AD4E_photo_answer.md`): the JPEG the
server keeps for each photo question an application answers, one row per
application and question key. Existing applications hold none.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "ad4e1applicationphoto"
down_revision: str | Sequence[str] | None = "ad2t1gatelifecycle"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "application_photo",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("application_id", sa.Integer(), nullable=False),
        sa.Column("question_key", sa.String(length=16), nullable=False),
        sa.Column("file_name", sa.String(length=255), nullable=False, server_default=""),
        sa.Column("kept_as", sa.String(length=10), nullable=False),
        sa.Column("content_type", sa.String(length=32), nullable=False),
        sa.Column("width", sa.Integer(), nullable=False),
        sa.Column("height", sa.Integer(), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("content", sa.LargeBinary(), nullable=False),
        sa.Column("saved_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["application_id"], ["application.id"], name="fk_application_photo_application"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("application_id", "question_key", name="uq_application_photo_question"),
    )
    op.create_index("ix_application_photo_application_id", "application_photo", ["application_id"])


def downgrade() -> None:
    op.drop_index("ix_application_photo_application_id", table_name="application_photo")
    op.drop_table("application_photo")
