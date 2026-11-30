"""AD2Z: a gate's own Shown to candidates

Revision ID: ad2z2gateshown
Revises: ad2z1stagekind
Create Date: 2026-11-30

Segment AD2Z rung 7e (`applydesk/guide/segment_AD2Z_one_item_stages.md`,
author, 2026-11-30): a gate among several says of itself whether it is on
the candidates' timeline; its stage is shown while one of them is. Every
gate there already takes its stage's value.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "ad2z2gateshown"
down_revision: str | Sequence[str] | None = "ad2z1stagekind"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("gate", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column("shown", sa.Boolean(), nullable=False, server_default=sa.true())
        )
    # A gate there already takes its stage's, so a hidden stage's gates stay
    # hidden (Codex on #4321); a new gate defaults to shown.
    op.execute(
        "UPDATE gate SET shown = (SELECT stage.shown FROM stage WHERE stage.id = gate.stage_id)"
    )


def downgrade() -> None:
    with op.batch_alter_table("gate", schema=None) as batch_op:
        batch_op.drop_column("shown")
