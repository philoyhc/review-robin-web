"""AD4G: a dossier's own fields

Revision ID: ad4g1dossierfields
Revises: ad2z2gateshown
Create Date: 2026-12-01

Segment AD4G (`applydesk/guide/segment_AD4G_dossier_fields.md`): the fields
a *Create dossiers* dossier carries, one row each, keyed ``d<n>`` for life;
and each entry's values, by key, on ``candidate.fields``. Existing entries
hold none.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "ad4g1dossierfields"
down_revision: str | Sequence[str] | None = "ad2z2gateshown"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "dossier_field",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("exercise_id", sa.Integer(), nullable=False),
        sa.Column("key", sa.String(length=16), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("label", sa.String(length=200), nullable=False),
        sa.Column("type", sa.String(length=16), nullable=False),
        sa.Column("min", sa.String(length=40), nullable=False),
        sa.Column("max", sa.String(length=40), nullable=False),
        sa.Column("step", sa.String(length=40), nullable=False),
        sa.Column("options", sa.Text(), nullable=False),
        sa.Column("exclusive", sa.Boolean(), nullable=False),
        sa.Column("required", sa.Boolean(), nullable=False),
        sa.Column("shown", sa.Boolean(), nullable=False),
        sa.Column("retired_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["exercise_id"], ["exercise.id"], name="fk_dossier_field_exercise"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("exercise_id", "key", name="uq_dossier_field_key"),
    )
    with op.batch_alter_table("dossier_field", schema=None) as batch_op:
        batch_op.create_index("ix_dossier_field_exercise_id", ["exercise_id"], unique=False)
    with op.batch_alter_table("candidate", schema=None) as batch_op:
        batch_op.add_column(sa.Column("fields", sa.JSON(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("candidate", schema=None) as batch_op:
        batch_op.drop_column("fields")
    with op.batch_alter_table("dossier_field", schema=None) as batch_op:
        batch_op.drop_index("ix_dossier_field_exercise_id")
    op.drop_table("dossier_field")
