"""AD7A: each result that stopped showing, kept

Revision ID: ad7a2resultchange
Revises: ad7a1timedrelease
Create Date: 2026-12-31

``result_change``: one row for each released result a *Lock* corrected or
withdrew, with what it said, from when to when, who changed it and why.
``outcome_decision.result_at``: when its result became what it is; empty for
one set before this, which reads as shown since its release.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "ad7a2resultchange"
down_revision: str | Sequence[str] | None = "ad7a1timedrelease"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "outcome_decision", sa.Column("result_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.create_table(
        "result_change",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("dossier_id", sa.Integer(), nullable=False),
        sa.Column("outcome_id", sa.Integer(), nullable=False),
        sa.Column("value_id", sa.Integer(), nullable=False),
        sa.Column("label", sa.String(200), nullable=False),
        sa.Column("to_applicant", sa.Boolean(), nullable=False),
        sa.Column("shown_from", sa.DateTime(timezone=True), nullable=False),
        sa.Column("shown_until", sa.DateTime(timezone=True), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("reason", sa.String(500), nullable=False),
        sa.Column("changed_by_id", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(["dossier_id"], ["dossier.id"], name="fk_result_change_dossier"),
        sa.ForeignKeyConstraint(["outcome_id"], ["outcome.id"], name="fk_result_change_outcome"),
        sa.ForeignKeyConstraint(["value_id"], ["outcome_value.id"], name="fk_result_change_value"),
        sa.ForeignKeyConstraint(["changed_by_id"], ["person.id"], name="fk_result_change_by"),
    )
    op.create_index("ix_result_change_dossier_id", "result_change", ["dossier_id"])
    op.create_index("ix_result_change_outcome_id", "result_change", ["outcome_id"])


def downgrade() -> None:
    op.drop_index("ix_result_change_outcome_id", table_name="result_change")
    op.drop_index("ix_result_change_dossier_id", table_name="result_change")
    op.drop_table("result_change")
    with op.batch_alter_table("outcome_decision") as batch:
        batch.drop_column("result_at")
