"""AD3: when a change first moved from what people knew

Revision ID: ad3e1changesince
Revises: ad3d1exercisechange
Create Date: 2026-12-31

``exercise_change.since``, so that a closing date moved and then moved
back is told to those who began applying in between (the author,
2026-12-31). An entry already there takes its last change's time, so
someone who began between two earlier moves is not told. An entry moved
back leaves the one-untold-per-kind index, so the next move starts another.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "ad3e1changesince"
down_revision: str | Sequence[str] | None = "ad3d1exercisechange"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


_INDEX = "uq_exercise_change_untold"
_UNTOLD = "told_at IS NULL AND dismissed_at IS NULL"


def _index(where: str) -> None:
    op.create_index(
        _INDEX,
        "exercise_change",
        ["exercise_id", "kind"],
        unique=True,
        sqlite_where=sa.text(where),
        postgresql_where=sa.text(where),
    )


def upgrade() -> None:
    op.drop_index(_INDEX, table_name="exercise_change")
    op.add_column("exercise_change", sa.Column("since", sa.DateTime(timezone=True), nullable=True))
    op.execute(sa.text("UPDATE exercise_change SET since = changed_at"))
    with op.batch_alter_table("exercise_change") as batch:
        batch.alter_column("since", existing_type=sa.DateTime(timezone=True), nullable=False)
    _index(f'{_UNTOLD} AND "before" <> "after"')


def downgrade() -> None:
    # One moved back has no place in the older table, which took it off.
    op.execute(sa.text('DELETE FROM exercise_change WHERE "before" = "after"'))
    op.drop_index(_INDEX, table_name="exercise_change")
    with op.batch_alter_table("exercise_change") as batch:
        batch.drop_column("since")
    _index(_UNTOLD)
