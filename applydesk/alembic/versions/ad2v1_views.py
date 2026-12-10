"""AD2V: who sees what of a dossier

Revision ID: ad2v1views
Revises: ad4e2formcardkeptas
Create Date: 2026-12-10

Segment AD2V rung 3 (`applydesk/guide/segment_AD2V_dossier_visibility.md`;
ruling 79): the views an exercise's Visibility page saves (``visibility``,
its revision; ``view_item``, the items each view shows; ``view_mode``, how
an outcome's view follows the previous one's), and a ceiling on each form
question and dossier field (ruling 71), "" for no limit. Nothing is
written: until an exercise's views are saved, each gate's view is read
from *Shown to evaluators*, as before.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "ad2v1views"
down_revision: str | Sequence[str] | None = "ad4e2formcardkeptas"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "visibility",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column(
            "exercise_id",
            sa.Integer,
            sa.ForeignKey("exercise.id", name="fk_visibility_exercise"),
            nullable=False,
            unique=True,
        ),
        sa.Column("revision", sa.Integer, nullable=False, server_default="0"),
        sa.Column("saved_at", sa.DateTime(timezone=True)),
    )
    op.create_table(
        "view_item",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column(
            "exercise_id",
            sa.Integer,
            sa.ForeignKey("exercise.id", name="fk_view_item_exercise"),
            nullable=False,
        ),
        sa.Column("view", sa.String(48), nullable=False),
        sa.Column("item", sa.String(64), nullable=False),
        sa.UniqueConstraint("exercise_id", "view", "item", name="uq_view_item"),
    )
    op.create_index("ix_view_item_exercise_id", "view_item", ["exercise_id"])
    op.create_table(
        "view_mode",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column(
            "exercise_id",
            sa.Integer,
            sa.ForeignKey("exercise.id", name="fk_view_mode_exercise"),
            nullable=False,
        ),
        sa.Column("view", sa.String(48), nullable=False),
        sa.Column("mode", sa.String(8), nullable=False, server_default="continue"),
        sa.UniqueConstraint("exercise_id", "view", name="uq_view_mode"),
    )
    op.create_index("ix_view_mode_exercise_id", "view_mode", ["exercise_id"])
    for table in ("form_card", "dossier_field"):
        with op.batch_alter_table(table) as batch:
            batch.add_column(sa.Column("ceiling", sa.String(16), nullable=False, server_default=""))


def downgrade() -> None:
    for table in ("dossier_field", "form_card"):
        with op.batch_alter_table(table) as batch:
            batch.drop_column("ceiling")
    op.drop_index("ix_view_mode_exercise_id", table_name="view_mode")
    op.drop_table("view_mode")
    op.drop_index("ix_view_item_exercise_id", table_name="view_item")
    op.drop_table("view_item")
    op.drop_table("visibility")
