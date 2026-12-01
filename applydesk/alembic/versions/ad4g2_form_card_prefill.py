"""AD4G: a Form question drawn from a dossier field

Revision ID: ad4g2formcardprefill
Revises: ad4g1dossierfields
Create Date: 2026-12-01

Segment AD4G rung 6 (`applydesk/guide/segment_AD4G_dossier_fields.md`): a
question names the dossier field it draws on (``prefill``, the field's
``d<n>`` key) and how (``prefill_mode``: ``edit``, pre-filled and
editable, or ``show``, displayed and taking no answer); both "" on a
question that draws on none, as every existing one.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "ad4g2formcardprefill"
down_revision: str | Sequence[str] | None = "ad4g1dossierfields"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("form_card") as batch:
        batch.add_column(sa.Column("prefill", sa.String(16), nullable=False, server_default=""))
        batch.add_column(sa.Column("prefill_mode", sa.String(8), nullable=False, server_default=""))


def downgrade() -> None:
    with op.batch_alter_table("form_card") as batch:
        batch.drop_column("prefill_mode")
        batch.drop_column("prefill")
