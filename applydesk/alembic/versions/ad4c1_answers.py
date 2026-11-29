"""AD4C: an application's answers

Revision ID: ad4c1answers
Revises: ad4b1formversions
Create Date: 2026-11-29

Segment AD4C (`applydesk/guide/segment_AD4C_drafts_and_submit.md`): the
applicant's answers stored on their application, by question key, and a
revision every save raises, so a save from an older page is refused.
Existing applications (the seed's) keep none: their answers stay derived.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "ad4c1answers"
down_revision: str | Sequence[str] | None = "ad4b1formversions"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("application", schema=None) as batch_op:
        batch_op.add_column(sa.Column("answers", sa.JSON(), nullable=True))
        batch_op.add_column(sa.Column("revision", sa.Integer(), nullable=False, server_default="0"))


def downgrade() -> None:
    with op.batch_alter_table("application", schema=None) as batch_op:
        batch_op.drop_column("revision")
        batch_op.drop_column("answers")
