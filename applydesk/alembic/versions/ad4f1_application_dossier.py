"""AD4F: an application names its dossier

Revision ID: ad4f1applicationdossier
Revises: ad6d1sessionround
Create Date: 2026-12-30

Segment AD4F (`applydesk/guide/segment_AD4F_later_form.md`): where a Form
follows Create dossiers, an application is for one of the dossiers made,
picked when it is started (``application.dossier_id``). Every existing
application keeps NULL: none was started for a dossier.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "ad4f1applicationdossier"
down_revision: str | Sequence[str] | None = "ad6d1sessionround"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("application") as batch:
        batch.add_column(sa.Column("dossier_id", sa.Integer(), nullable=True))
        batch.create_foreign_key(
            "fk_application_dossier", "dossier", ["dossier_id"], ["id"], use_alter=True
        )
        batch.create_index("ix_application_dossier_id", ["dossier_id"], unique=False)


def downgrade() -> None:
    with op.batch_alter_table("application") as batch:
        batch.drop_index("ix_application_dossier_id")
        batch.drop_constraint("fk_application_dossier", type_="foreignkey")
        batch.drop_column("dossier_id")
