"""AD2V: the Shown to evaluators switch retired

Revision ID: ad2v2shownretired
Revises: ad2v1views
Create Date: 2026-12-10

Segment AD2V rung 7 (`applydesk/guide/segment_AD2V_dossier_visibility.md`):
who reads a form question or dossier field is the Visibility page's. Each
exercise whose views were never saved keeps what the switch showed as its
seed (``view_item`` rows under the view ``*``), every gate's view until
the first save: its form's questions *Shown to evaluators*, retired ones
too, so a question only an answered version asks is still read. Then
``form_card.shown`` and ``dossier_field.shown`` are dropped. Dossier
fields are not seeded, as before: no evaluator page draws them.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "ad2v2shownretired"
down_revision: str | Sequence[str] | None = "ad2v1views"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        "INSERT INTO view_item (exercise_id, view, item)"
        " SELECT DISTINCT fc.exercise_id, '*', fc.key FROM form_card fc"
        " WHERE fc.shown IS TRUE AND fc.kind = 'field' AND fc.type <> 'text'"
        " AND fc.label <> '' AND fc.key <> ''"
        " AND NOT EXISTS (SELECT 1 FROM visibility v WHERE v.exercise_id = fc.exercise_id)"
        " AND NOT EXISTS (SELECT 1 FROM view_item vi WHERE vi.exercise_id = fc.exercise_id"
        " AND vi.view = '*' AND vi.item = fc.key)"
    )
    with op.batch_alter_table("form_card") as batch:
        batch.drop_column("shown")
    with op.batch_alter_table("dossier_field") as batch:
        batch.drop_column("shown")


def downgrade() -> None:
    with op.batch_alter_table("dossier_field") as batch:
        batch.add_column(
            sa.Column("shown", sa.Boolean(), nullable=False, server_default=sa.false())
        )
    with op.batch_alter_table("form_card") as batch:
        batch.add_column(
            sa.Column("shown", sa.Boolean(), nullable=False, server_default=sa.false())
        )
    op.execute(
        "UPDATE form_card SET shown = TRUE WHERE EXISTS (SELECT 1 FROM view_item vi"
        " WHERE vi.exercise_id = form_card.exercise_id AND vi.view = '*'"
        " AND vi.item = form_card.key)"
    )
    op.execute("DELETE FROM view_item WHERE view = '*'")
