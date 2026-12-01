"""AD2H: the Dossiers grid's cells

Revision ID: ad2h1cells
Revises: ad4g2formcardprefill
Create Date: 2026-12-01

Segment AD2H (`applydesk/guide/segment_AD2H_gate_entries.md`): a dossier's
entry at a gate (``gate_entry``), a gate's finished results for it
(``gate_result_value``), and its value at an outcome (``outcome_decision``),
each with how it was set, by whom and when; a release withdrawn
(``outcome_release.withdrawn_at``); and the grid's own revision
(``exercise.dossiers_revision``). Existing exercises hold no cells.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "ad2h1cells"
down_revision: str | Sequence[str] | None = "ad4g2formcardprefill"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "gate_entry",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("dossier_id", sa.Integer(), nullable=False),
        sa.Column("gate_id", sa.Integer(), nullable=False),
        sa.Column("entered", sa.Boolean(), nullable=False),
        sa.Column("how", sa.String(8), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False, server_default=""),
        sa.Column("set_by_id", sa.Integer(), nullable=True),
        sa.Column("set_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["dossier_id"], ["dossier.id"], name="fk_gate_entry_dossier"),
        sa.ForeignKeyConstraint(["gate_id"], ["gate.id"], name="fk_gate_entry_gate"),
        sa.ForeignKeyConstraint(["set_by_id"], ["person.id"], name="fk_gate_entry_by"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("dossier_id", "gate_id", name="uq_gate_entry_pair"),
    )
    op.create_index("ix_gate_entry_dossier_id", "gate_entry", ["dossier_id"])
    op.create_index("ix_gate_entry_gate_id", "gate_entry", ["gate_id"])
    op.create_table(
        "gate_result_value",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("dossier_id", sa.Integer(), nullable=False),
        sa.Column("gate_result_id", sa.Integer(), nullable=False),
        sa.Column("number", sa.Float(), nullable=True),
        sa.Column("text", sa.Text(), nullable=False, server_default=""),
        sa.Column("set_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["dossier_id"], ["dossier.id"], name="fk_gate_result_value_dossier"
        ),
        sa.ForeignKeyConstraint(
            ["gate_result_id"], ["gate_result.id"], name="fk_gate_result_value_result"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("dossier_id", "gate_result_id", name="uq_gate_result_value_pair"),
    )
    op.create_index("ix_gate_result_value_dossier_id", "gate_result_value", ["dossier_id"])
    op.create_index("ix_gate_result_value_gate_result_id", "gate_result_value", ["gate_result_id"])
    op.create_table(
        "outcome_decision",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("dossier_id", sa.Integer(), nullable=False),
        sa.Column("outcome_id", sa.Integer(), nullable=False),
        sa.Column("value_id", sa.Integer(), nullable=False),
        sa.Column("how", sa.String(8), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False, server_default=""),
        sa.Column("set_by_id", sa.Integer(), nullable=True),
        sa.Column("set_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["dossier_id"], ["dossier.id"], name="fk_outcome_decision_dossier"),
        sa.ForeignKeyConstraint(["outcome_id"], ["outcome.id"], name="fk_outcome_decision_outcome"),
        sa.ForeignKeyConstraint(
            ["value_id"], ["outcome_value.id"], name="fk_outcome_decision_value"
        ),
        sa.ForeignKeyConstraint(["set_by_id"], ["person.id"], name="fk_outcome_decision_by"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("dossier_id", "outcome_id", name="uq_outcome_decision_pair"),
    )
    op.create_index("ix_outcome_decision_dossier_id", "outcome_decision", ["dossier_id"])
    op.create_index("ix_outcome_decision_outcome_id", "outcome_decision", ["outcome_id"])
    with op.batch_alter_table("outcome_release") as batch:
        batch.add_column(sa.Column("withdrawn_at", sa.DateTime(timezone=True), nullable=True))
    with op.batch_alter_table("exercise") as batch:
        batch.add_column(
            sa.Column("dossiers_revision", sa.Integer(), nullable=False, server_default="0")
        )


def downgrade() -> None:
    with op.batch_alter_table("exercise") as batch:
        batch.drop_column("dossiers_revision")
    with op.batch_alter_table("outcome_release") as batch:
        batch.drop_column("withdrawn_at")
    op.drop_index("ix_outcome_decision_outcome_id", table_name="outcome_decision")
    op.drop_index("ix_outcome_decision_dossier_id", table_name="outcome_decision")
    op.drop_table("outcome_decision")
    op.drop_index("ix_gate_result_value_gate_result_id", table_name="gate_result_value")
    op.drop_index("ix_gate_result_value_dossier_id", table_name="gate_result_value")
    op.drop_table("gate_result_value")
    op.drop_index("ix_gate_entry_gate_id", table_name="gate_entry")
    op.drop_index("ix_gate_entry_dossier_id", table_name="gate_entry")
    op.drop_table("gate_entry")
