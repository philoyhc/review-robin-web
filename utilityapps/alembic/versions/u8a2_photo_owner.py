"""U8: a photo's owner by Entra object ID

Revision ID: u8a2photooid01
Revises: u8a1grants01
Create Date: 2026-12-07
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "u8a2photooid01"
down_revision = "u8a1grants01"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("photo_poc_photos", sa.Column("uploaded_by_oid", sa.String(64), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("photo_poc_photos") as batch:
        batch.drop_column("uploaded_by_oid")
