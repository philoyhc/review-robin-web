"""AD2T: a gate's Review Robin state, its transfers and its progress

Revision ID: ad2t1gatelifecycle
Revises: ad2p1pairs
Create Date: 2026-12-03

Segment AD2T (`applydesk/guide/segment_AD2T_gate_lifecycle.md`): the gate's
Review Robin state with when each step happened and its own revision
(``gate.rr_state`` and the rest), one row per transfer keeping what it sent
(``gate_transfer``), and each evaluator's progress as the last pull
reported it (``gate_progress``). Existing gates hold none.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "ad2t1gatelifecycle"
down_revision: str | Sequence[str] | None = "ad2p1pairs"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_STEPS = ("set_up_at", "sent_at", "opened_at", "closed_at", "detached_at", "concluded_at")


def upgrade() -> None:
    with op.batch_alter_table("gate", schema=None) as batch_op:
        batch_op.add_column(sa.Column("rr_state", sa.String(16), nullable=False, server_default=""))
        for step in _STEPS:
            batch_op.add_column(sa.Column(step, sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(
            sa.Column("rr_revision", sa.Integer(), nullable=False, server_default="0")
        )
    op.create_table(
        "gate_transfer",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("gate_id", sa.Integer(), nullable=False),
        sa.Column("transfer_id", sa.String(36), nullable=False),
        sa.Column("kind", sa.String(8), nullable=False),
        sa.Column("session_name", sa.String(255), nullable=False),
        sa.Column("session_code", sa.String(64), nullable=False),
        sa.Column("digest", sa.String(64), nullable=False),
        sa.Column("reviewers_csv", sa.Text(), nullable=False),
        sa.Column("reviewees_csv", sa.Text(), nullable=False),
        sa.Column("relationships_csv", sa.Text(), nullable=False),
        sa.Column("settings_csv", sa.Text(), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("session_home_url", sa.Text(), nullable=False),
        sa.Column("made_by_id", sa.Integer(), nullable=True),
        sa.Column("made_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["gate_id"], ["gate.id"], name="fk_gate_transfer_gate"),
        sa.ForeignKeyConstraint(["made_by_id"], ["person.id"], name="fk_gate_transfer_made_by"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("transfer_id", name="uq_gate_transfer_transfer_id"),
    )
    op.create_index("ix_gate_transfer_gate_id", "gate_transfer", ["gate_id"])
    op.create_table(
        "gate_progress",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("gate_id", sa.Integer(), nullable=False),
        sa.Column("person_id", sa.Integer(), nullable=False),
        sa.Column("pairs", sa.Integer(), nullable=False),
        sa.Column("done", sa.Integer(), nullable=False),
        sa.Column("pulled_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["gate_id"], ["gate.id"], name="fk_gate_progress_gate"),
        sa.ForeignKeyConstraint(["person_id"], ["person.id"], name="fk_gate_progress_person"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("gate_id", "person_id", name="uq_gate_progress_pair"),
    )
    op.create_index("ix_gate_progress_gate_id", "gate_progress", ["gate_id"])
    op.create_index("ix_gate_progress_person_id", "gate_progress", ["person_id"])


def downgrade() -> None:
    op.drop_index("ix_gate_progress_person_id", table_name="gate_progress")
    op.drop_index("ix_gate_progress_gate_id", table_name="gate_progress")
    op.drop_table("gate_progress")
    op.drop_index("ix_gate_transfer_gate_id", table_name="gate_transfer")
    op.drop_table("gate_transfer")
    with op.batch_alter_table("gate", schema=None) as batch_op:
        batch_op.drop_column("rr_revision")
        for step in reversed(_STEPS):
            batch_op.drop_column(step)
        batch_op.drop_column("rr_state")
