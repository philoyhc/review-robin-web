"""AD3 rung 6: a picture deleted when its exercise is archived

Revision ID: ad3c1picturedeleted
Revises: ad3b1exerciseclosed
Create Date: 2026-12-30

Segment AD3 (`applydesk/guide/segment_AD3_exercise_lifecycle.md`, R9):
``application_photo.content`` may be NULL, and is exactly when
``deleted_at`` is set. No picture is deleted here: an exercise archived
before this keeps its own. The downgrade removes the rows of pictures
already deleted, as the older table cannot hold a picture without one.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "ad3c1picturedeleted"
down_revision: str | Sequence[str] | None = "ad3b1exerciseclosed"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("application_photo") as batch:
        batch.add_column(sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True))
        batch.alter_column("content", existing_type=sa.LargeBinary(), nullable=True)
        batch.create_check_constraint(
            "ck_application_photo_deleted", "(content IS NULL) = (deleted_at IS NOT NULL)"
        )


def downgrade() -> None:
    op.execute("DELETE FROM application_photo WHERE content IS NULL")
    with op.batch_alter_table("application_photo") as batch:
        batch.drop_constraint("ck_application_photo_deleted", type_="check")
        batch.alter_column("content", existing_type=sa.LargeBinary(), nullable=False)
        batch.drop_column("deleted_at")
