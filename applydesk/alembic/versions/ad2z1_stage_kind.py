"""AD2Z: a stage's kind; the form's window and an outcome's date on its stage

Revision ID: ad2z1stagekind
Revises: ad4c1answers
Create Date: 2026-11-29

Segment AD2Z (`applydesk/guide/segment_AD2Z_one_item_stages.md`): a stage
holds one item, the Form, Create dossiers or an outcome, or holds gates.
Its ``kind`` says which ("" while it is empty), in place of ``holds_form``
and ``holds_candidates``. A single-item stage's dates are its item's: the
form's window is its stage's (``form_opens_at`` and ``form_closes_at``
go), an outcome's one date is its stage's ``ends_at`` (``outcome.due_at``
goes), and Create dossiers is undated. Rows are carried over before the
columns go; the downgrade carries them back.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "ad2z1stagekind"
down_revision: str | Sequence[str] | None = "ad4c1answers"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("stage", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column("kind", sa.String(length=16), nullable=False, server_default="")
        )
    op.execute("UPDATE stage SET kind = 'form' WHERE holds_form IS TRUE")
    op.execute("UPDATE stage SET kind = 'candidates' WHERE kind = '' AND holds_candidates IS TRUE")
    op.execute(
        "UPDATE stage SET kind = 'gates' WHERE kind = '' AND EXISTS ("
        "SELECT 1 FROM gate WHERE gate.stage_id = stage.id AND gate.retired_at IS NULL)"
    )
    op.execute(
        "UPDATE stage SET kind = 'outcome' WHERE kind = '' AND EXISTS ("
        "SELECT 1 FROM outcome WHERE outcome.stage_id = stage.id"
        " AND outcome.retired_at IS NULL)"
    )
    # The form's own window becomes its stage's; an outcome's date its
    # stage's end; Create dossiers loses its dates.
    op.execute(
        "UPDATE stage SET starts_at = COALESCE(form_opens_at, starts_at),"
        " ends_at = COALESCE(form_closes_at, ends_at) WHERE kind = 'form'"
    )
    op.execute(
        "UPDATE stage SET starts_at = NULL, ends_at = (SELECT MIN(outcome.due_at) FROM outcome"
        " WHERE outcome.stage_id = stage.id AND outcome.retired_at IS NULL)"
        " WHERE kind = 'outcome'"
    )
    op.execute("UPDATE stage SET starts_at = NULL, ends_at = NULL WHERE kind = 'candidates'")
    with op.batch_alter_table("stage", schema=None) as batch_op:
        batch_op.drop_column("form_closes_at")
        batch_op.drop_column("form_opens_at")
        batch_op.drop_column("holds_candidates")
        batch_op.drop_column("holds_form")
    with op.batch_alter_table("outcome", schema=None) as batch_op:
        batch_op.drop_column("due_at")


def downgrade() -> None:
    with op.batch_alter_table("outcome", schema=None) as batch_op:
        batch_op.add_column(sa.Column("due_at", sa.DateTime(timezone=True), nullable=True))
    with op.batch_alter_table("stage", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column("holds_form", sa.Boolean(), nullable=False, server_default=sa.false())
        )
        batch_op.add_column(
            sa.Column("holds_candidates", sa.Boolean(), nullable=False, server_default=sa.false())
        )
        batch_op.add_column(sa.Column("form_opens_at", sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(sa.Column("form_closes_at", sa.DateTime(timezone=True), nullable=True))
    op.execute("UPDATE stage SET holds_form = TRUE WHERE kind = 'form'")
    op.execute("UPDATE stage SET holds_candidates = TRUE WHERE kind = 'candidates'")
    op.execute(
        "UPDATE outcome SET due_at = (SELECT stage.ends_at FROM stage"
        " WHERE stage.id = outcome.stage_id)"
    )
    with op.batch_alter_table("stage", schema=None) as batch_op:
        batch_op.drop_column("kind")
