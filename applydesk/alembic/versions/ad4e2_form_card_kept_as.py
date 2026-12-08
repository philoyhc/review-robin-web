"""AD4E: a photo question's Kept as

Revision ID: ad4e2formcardkeptas
Revises: ad4e1applicationphoto
Create Date: 2026-12-08

Segment AD4E (`applydesk/guide/segment_AD4E_photo_answer.md`): how a photo
question's answer is kept, ``photo`` (600 px on the longer side) or
``document`` (1754 px, a readable A4 page). Existing cards are photos.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "ad4e2formcardkeptas"
down_revision: str | Sequence[str] | None = "ad4e1applicationphoto"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("form_card") as batch:
        batch.add_column(
            sa.Column("kept_as", sa.String(10), nullable=False, server_default="photo")
        )


def downgrade() -> None:
    with op.batch_alter_table("form_card") as batch:
        batch.drop_column("kept_as")
