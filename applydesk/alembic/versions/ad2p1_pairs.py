"""AD2P: a gate's pairs, and each dossier's standing at it

Revision ID: ad2p1pairs
Revises: ad2h1cells
Create Date: 2026-12-02

Segment AD2P (`applydesk/guide/segment_AD2P_pairs.md`): one row per
evaluator on a dossier at a gate (``pair``), each dossier's standing at the
gate (``gate_dossier``: approved, edited by hand, flagged) and the gate's
own revision (``gate.pairs_revision``). Existing gates hold no pairs.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "ad2p1pairs"
down_revision: str | Sequence[str] | None = "ad2h1cells"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "pair",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("gate_id", sa.Integer(), nullable=False),
        sa.Column("dossier_id", sa.Integer(), nullable=False),
        sa.Column("person_id", sa.Integer(), nullable=False),
        sa.Column("source_kind", sa.String(16), nullable=False),
        sa.Column("source_ref", sa.String(40), nullable=False),
        sa.Column("source_rank", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("made_by", sa.String(8), nullable=False),
        sa.Column("made_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["gate_id"], ["gate.id"], name="fk_pair_gate"),
        sa.ForeignKeyConstraint(["dossier_id"], ["dossier.id"], name="fk_pair_dossier"),
        sa.ForeignKeyConstraint(["person_id"], ["person.id"], name="fk_pair_person"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("gate_id", "dossier_id", "person_id", name="uq_pair_triple"),
    )
    op.create_index("ix_pair_gate_id", "pair", ["gate_id"])
    op.create_index("ix_pair_dossier_id", "pair", ["dossier_id"])
    op.create_index("ix_pair_person_id", "pair", ["person_id"])
    op.create_table(
        "gate_dossier",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("gate_id", sa.Integer(), nullable=False),
        sa.Column("dossier_id", sa.Integer(), nullable=False),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("approved_by_id", sa.Integer(), nullable=True),
        sa.Column("edited_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("flagged", sa.Text(), nullable=False, server_default=""),
        sa.ForeignKeyConstraint(["gate_id"], ["gate.id"], name="fk_gate_dossier_gate"),
        sa.ForeignKeyConstraint(["dossier_id"], ["dossier.id"], name="fk_gate_dossier_dossier"),
        sa.ForeignKeyConstraint(
            ["approved_by_id"], ["person.id"], name="fk_gate_dossier_approved_by"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("gate_id", "dossier_id", name="uq_gate_dossier_pair"),
    )
    op.create_index("ix_gate_dossier_gate_id", "gate_dossier", ["gate_id"])
    op.create_index("ix_gate_dossier_dossier_id", "gate_dossier", ["dossier_id"])
    with op.batch_alter_table("gate", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column("pairs_revision", sa.Integer(), nullable=False, server_default="0")
        )


def downgrade() -> None:
    with op.batch_alter_table("gate", schema=None) as batch_op:
        batch_op.drop_column("pairs_revision")
    op.drop_index("ix_gate_dossier_dossier_id", table_name="gate_dossier")
    op.drop_index("ix_gate_dossier_gate_id", table_name="gate_dossier")
    op.drop_table("gate_dossier")
    op.drop_index("ix_pair_person_id", table_name="pair")
    op.drop_index("ix_pair_dossier_id", table_name="pair")
    op.drop_index("ix_pair_gate_id", table_name="pair")
    op.drop_table("pair")
