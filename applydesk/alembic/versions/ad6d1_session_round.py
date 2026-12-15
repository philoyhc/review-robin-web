"""AD6D: a gate's Review Robin session round

Revision ID: ad6d1sessionround
Revises: ad2v2shownretired
Create Date: 2026-12-16

Segment AD6D (`applydesk/guide/segment_AD6D_detached_new_session.md`): a
gate unlinked in Review Robin may set up a new session, so each transfer
carries the round it belongs to (``gate_transfer.session_round``) and the
gate its current one (``gate.rr_round``). Every existing row is round 1.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "ad6d1sessionround"
down_revision: str | Sequence[str] | None = "ad2v2shownretired"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("gate") as batch:
        batch.add_column(sa.Column("rr_round", sa.Integer(), nullable=False, server_default="1"))
    with op.batch_alter_table("gate_transfer") as batch:
        batch.add_column(
            sa.Column("session_round", sa.Integer(), nullable=False, server_default="1")
        )


def downgrade() -> None:
    with op.batch_alter_table("gate_transfer") as batch:
        batch.drop_column("session_round")
    with op.batch_alter_table("gate") as batch:
        batch.drop_column("rr_round")
