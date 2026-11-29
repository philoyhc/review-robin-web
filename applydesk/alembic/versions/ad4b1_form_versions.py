"""AD4B: the form as published

Revision ID: ad4b1formversions
Revises: ad2i1invitees
Create Date: 2026-11-29

Segment AD4B (`applydesk/guide/segment_AD4B_form_as_published.md`): a
form frozen when its stage is published, one row per version, and the
version an application answers. Nothing existing is frozen here: a
published form's first version is written by the next Process save that
keeps its stage Published.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "ad4b1formversions"
down_revision: str | Sequence[str] | None = "ad2i1invitees"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "form_version",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("exercise_id", sa.Integer(), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("form_revision", sa.Integer(), nullable=False),
        sa.Column("frozen", sa.JSON(), nullable=False),
        sa.Column("frozen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("frozen_by_id", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(["exercise_id"], ["exercise.id"], name="fk_form_version_exercise"),
        sa.ForeignKeyConstraint(["frozen_by_id"], ["person.id"], name="fk_form_version_frozen_by"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("exercise_id", "number", name="uq_form_version_number"),
    )
    with op.batch_alter_table("form_version", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_form_version_exercise_id"), ["exercise_id"], unique=False
        )
    with op.batch_alter_table("application", schema=None) as batch_op:
        batch_op.add_column(sa.Column("form_version_id", sa.Integer(), nullable=True))
        batch_op.create_index(
            batch_op.f("ix_application_form_version_id"), ["form_version_id"], unique=False
        )
        batch_op.create_foreign_key(
            "fk_application_form_version", "form_version", ["form_version_id"], ["id"]
        )


def downgrade() -> None:
    with op.batch_alter_table("application", schema=None) as batch_op:
        batch_op.drop_constraint("fk_application_form_version", type_="foreignkey")
        batch_op.drop_index(batch_op.f("ix_application_form_version_id"))
        batch_op.drop_column("form_version_id")
    with op.batch_alter_table("form_version", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_form_version_exercise_id"))
    op.drop_table("form_version")
