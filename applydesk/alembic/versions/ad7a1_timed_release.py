"""AD7A: a release at a set time, and its withdrawals kept

Revision ID: ad7a1timedrelease
Revises: ad3e1changesince
Create Date: 2026-12-31

``outcome_release.opens_at`` (empty: open from when it was made) and
``reason``. One live row per outcome and audience, the withdrawn ones kept:
a release made again is a row of its own, so the unique pair becomes a
partial index over the live rows. Going down, only one row a pair may be
kept: the live one, else the newest; a release still waiting is dropped, as
the older code would read it as open.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "ad7a1timedrelease"
down_revision: str | Sequence[str] | None = "ad3e1changesince"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_PAIR = "uq_outcome_release_pair"
_LIVE = "uq_outcome_release_live"
_WHERE = "withdrawn_at IS NULL"


def upgrade() -> None:
    with op.batch_alter_table("outcome_release") as batch:
        batch.add_column(sa.Column("opens_at", sa.DateTime(timezone=True), nullable=True))
        batch.add_column(sa.Column("reason", sa.String(500), nullable=False, server_default=""))
        batch.drop_constraint(_PAIR, type_="unique")
    op.create_index(
        _LIVE,
        "outcome_release",
        ["outcome_id", "audience"],
        unique=True,
        sqlite_where=sa.text(_WHERE),
        postgresql_where=sa.text(_WHERE),
    )


def downgrade() -> None:
    op.execute(sa.text("DELETE FROM outcome_release WHERE opens_at > CURRENT_TIMESTAMP"))
    # One that opened at its time was released then, not when it was set.
    op.execute(
        sa.text("UPDATE outcome_release SET released_at = opens_at WHERE opens_at IS NOT NULL")
    )
    # Newer rows of a pair, or the live one, win over the rest.
    op.execute(
        sa.text(
            "DELETE FROM outcome_release WHERE EXISTS ("
            "SELECT 1 FROM outcome_release AS other"
            " WHERE other.outcome_id = outcome_release.outcome_id"
            " AND other.audience = outcome_release.audience"
            " AND other.id <> outcome_release.id"
            " AND (CASE WHEN other.withdrawn_at IS NULL THEN 1 ELSE 0 END"
            " > CASE WHEN outcome_release.withdrawn_at IS NULL THEN 1 ELSE 0 END"
            " OR (CASE WHEN other.withdrawn_at IS NULL THEN 1 ELSE 0 END"
            " = CASE WHEN outcome_release.withdrawn_at IS NULL THEN 1 ELSE 0 END"
            " AND other.id > outcome_release.id)))"
        )
    )
    op.drop_index(_LIVE, table_name="outcome_release")
    with op.batch_alter_table("outcome_release") as batch:
        batch.create_unique_constraint(_PAIR, ["outcome_id", "audience"])
        batch.drop_column("reason")
        batch.drop_column("opens_at")
