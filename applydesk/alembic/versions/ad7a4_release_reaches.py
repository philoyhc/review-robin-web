"""AD7A: whom an outcome's release reaches

Revision ID: ad7a4releasereaches
Revises: ad7a3outcometexts
Create Date: 2026-12-31

``outcome.reaches_applicants`` and ``reaches_evaluators``: Process's *Update
timeline* ticks. Each outcome there now keeps whom its release reached until
this: whom Process emails for it, or applicants where it emails nobody. The
sample whose Process was never saved emails evaluators its second outcome.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "ad7a4releasereaches"
down_revision: str | Sequence[str] | None = "ad7a3outcometexts"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_EMAILED = (
    "EXISTS (SELECT 1 FROM email_send WHERE email_send.exercise_id = outcome.exercise_id"
    " AND email_send.item = outcome.key AND email_send.audience = '{to}'"
    " AND email_send.retired_at IS NULL)"
)
_SAVED = (
    "EXISTS (SELECT 1 FROM exercise WHERE exercise.id = outcome.exercise_id"
    " AND exercise.sends_saved IS TRUE)"
)
_SAMPLE = (
    "outcome.key = 'o2' AND EXISTS (SELECT 1 FROM exercise WHERE exercise.id ="
    " outcome.exercise_id AND exercise.public_id = 'wa9juxbc2t'"
    " AND exercise.sends_saved IS NOT TRUE)"
)


def upgrade() -> None:
    op.add_column(
        "outcome",
        sa.Column("reaches_applicants", sa.Boolean(), nullable=False, server_default=sa.true()),
    )
    op.add_column(
        "outcome",
        sa.Column("reaches_evaluators", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    evaluators, applicants = (_EMAILED.format(to=to) for to in ("Evaluators", "Applicants"))
    outcome = sa.table("outcome", sa.column("reaches_applicants"), sa.column("reaches_evaluators"))
    op.execute(
        sa.update(outcome)
        .where(sa.text(f"({_SAVED} AND {evaluators}) OR ({_SAMPLE})"))
        .values(reaches_evaluators=sa.true())
    )
    op.execute(
        sa.update(outcome)
        .where(sa.text(f"{_SAVED} AND {evaluators} AND NOT {applicants}"))
        .values(reaches_applicants=sa.false())
    )


def downgrade() -> None:
    with op.batch_alter_table("outcome") as batch:
        batch.drop_column("reaches_evaluators")
        batch.drop_column("reaches_applicants")
