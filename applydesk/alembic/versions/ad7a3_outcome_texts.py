"""AD7A: a note and next steps under each result

Revision ID: ad7a3outcometexts
Revises: ad7a2resultchange
Create Date: 2026-12-31

``outcome_text``: what a dossier's applicant reads under its result at an
outcome. ``result_change.note`` and ``next_steps``: what a result that
stopped showing had under it; empty for one kept before this.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "ad7a3outcometexts"
down_revision: str | Sequence[str] | None = "ad7a2resultchange"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "outcome_text",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("dossier_id", sa.Integer(), nullable=False),
        sa.Column("outcome_id", sa.Integer(), nullable=False),
        sa.Column("note", sa.Text(), nullable=False),
        sa.Column("next_steps", sa.Text(), nullable=False),
        sa.Column("set_by_id", sa.Integer(), nullable=True),
        sa.Column("set_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["dossier_id"], ["dossier.id"], name="fk_outcome_text_dossier"),
        sa.ForeignKeyConstraint(["outcome_id"], ["outcome.id"], name="fk_outcome_text_outcome"),
        sa.ForeignKeyConstraint(["set_by_id"], ["person.id"], name="fk_outcome_text_by"),
        sa.UniqueConstraint("dossier_id", "outcome_id", name="uq_outcome_text_pair"),
    )
    op.create_index("ix_outcome_text_dossier_id", "outcome_text", ["dossier_id"])
    op.create_index("ix_outcome_text_outcome_id", "outcome_text", ["outcome_id"])
    for name in ("note", "next_steps"):
        op.add_column(
            "result_change", sa.Column(name, sa.Text(), nullable=False, server_default="")
        )


def downgrade() -> None:
    with op.batch_alter_table("result_change") as batch:
        batch.drop_column("next_steps")
        batch.drop_column("note")
    op.drop_index("ix_outcome_text_outcome_id", table_name="outcome_text")
    op.drop_index("ix_outcome_text_dossier_id", table_name="outcome_text")
    op.drop_table("outcome_text")
