"""AD3 rung 7: *Results expected*, and the changes people are told about

Revision ID: ad3d1exercisechange
Revises: ad3c1picturedeleted
Create Date: 2026-12-30

Segment AD3 (`applydesk/guide/segment_AD3_exercise_lifecycle.md`, R5, R6;
ruling 40): ``exercise.expected_outcome`` is typed on Details, and
``exercise_change`` holds each change until it is told. The three samples
whose settings are recorded already take the estimate their pages showed;
no other exercise has one.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "ad3d1exercisechange"
down_revision: str | Sequence[str] | None = "ad3c1picturedeleted"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_SAMPLES = {
    "wa9juxbc2t": "December 2026",
    "k7mfr3pq8z": "December 2026",
    "r6tm4kq9wz": "Early March 2027",
}
_UNTOLD = sa.text("told_at IS NULL AND dismissed_at IS NULL")


def upgrade() -> None:
    with op.batch_alter_table("exercise") as batch:
        batch.add_column(sa.Column("expected_outcome", sa.String(80), nullable=True))
    exercise = sa.table(
        "exercise",
        sa.column("public_id", sa.String),
        sa.column("revision", sa.Integer),
        sa.column("expected_outcome", sa.String),
    )
    for public_id, expected in _SAMPLES.items():
        op.execute(
            exercise.update()
            .where(exercise.c.public_id == public_id, exercise.c.revision >= 1)
            .values(expected_outcome=expected)
        )
    op.create_table(
        "exercise_change",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("exercise_id", sa.Integer(), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("before", sa.String(80), nullable=False),
        sa.Column("after", sa.String(80), nullable=False),
        sa.Column("changed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("changed_by_id", sa.Integer(), nullable=True),
        sa.Column("told_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("dismissed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["exercise_id"], ["exercise.id"], name="fk_exercise_change_exercise"
        ),
        sa.ForeignKeyConstraint(
            ["changed_by_id"], ["person.id"], name="fk_exercise_change_changed_by"
        ),
    )
    op.create_index("ix_exercise_change_exercise_id", "exercise_change", ["exercise_id"])
    op.create_index(
        "uq_exercise_change_untold",
        "exercise_change",
        ["exercise_id", "kind"],
        unique=True,
        sqlite_where=_UNTOLD,
        postgresql_where=_UNTOLD,
    )


def downgrade() -> None:
    op.drop_index("uq_exercise_change_untold", table_name="exercise_change")
    op.drop_index("ix_exercise_change_exercise_id", table_name="exercise_change")
    op.drop_table("exercise_change")
    with op.batch_alter_table("exercise") as batch:
        batch.drop_column("expected_outcome")
