"""U8: the people the super-admin added, and the tools each may use

Revision ID: u8a1grants01
Revises: u5a1mailpoc01
Create Date: 2026-12-07
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "u8a1grants01"
down_revision = "u5a1mailpoc01"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "utility_users",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("public_id", sa.String(16), nullable=False),
        sa.Column("object_id", sa.String(64), nullable=False),
        sa.Column("tenant_id", sa.String(64), nullable=True),
        sa.Column("email", sa.String(320), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("added_by", sa.String(320), nullable=False),
        sa.Column("added_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("public_id", name="uq_utility_users_public_id"),
        sa.UniqueConstraint("object_id", name="uq_utility_users_object_id"),
    )
    op.create_table(
        "utility_grants",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("utility_users.id", ondelete="CASCADE", name="fk_utility_grants_user_id"),
            nullable=False,
        ),
        sa.Column("tool_key", sa.String(40), nullable=False),
        sa.Column("granted_by", sa.String(320), nullable=False),
        sa.Column("granted_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("user_id", "tool_key", name="uq_utility_grants_user_tool"),
    )


def downgrade() -> None:
    op.drop_table("utility_grants")
    op.drop_table("utility_users")
