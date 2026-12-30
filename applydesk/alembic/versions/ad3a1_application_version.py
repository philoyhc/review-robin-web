"""AD3 rung 2: every submitted version kept, and the one a gate was sent

Revision ID: ad3a1applicationversion
Revises: ad4f1applicationdossier
Create Date: 2026-12-30

Segment AD3 (`applydesk/guide/segment_AD3_exercise_lifecycle.md`, R3):
``application_version`` holds each submit's answers, numbered per
application, and ``gate_transfer.versions`` which one each dossier entered
with. An application submitted or withdrawn before this takes version 1
from what it holds now, any earlier one having been overwritten; one with
no answers kept (a sample's, which are derived) takes none. A transfer
from before this has no note.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import sqlalchemy as sa
from alembic import op

revision: str = "ad3a1applicationversion"
down_revision: str | Sequence[str] | None = "ad4f1applicationdossier"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    kept = op.create_table(
        "application_version",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("application_id", sa.Integer(), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("answers", sa.JSON(), nullable=False),
        sa.Column("pictures", sa.JSON(), nullable=False),
        sa.Column("form_version_id", sa.Integer(), nullable=True),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["application_id"], ["application.id"], name="fk_application_version_application"
        ),
        sa.ForeignKeyConstraint(
            ["form_version_id"], ["form_version.id"], name="fk_application_version_form_version"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("application_id", "number", name="uq_application_version_number"),
    )
    op.create_index(
        "ix_application_version_application_id", "application_version", ["application_id"]
    )
    op.create_index(
        "ix_application_version_form_version_id", "application_version", ["form_version_id"]
    )
    with op.batch_alter_table("gate_transfer") as batch:
        batch.add_column(sa.Column("versions", sa.JSON(), nullable=True))
    _backfill(op.get_bind(), kept)


def _backfill(conn: sa.Connection, kept: sa.Table) -> None:
    application = sa.table(
        "application",
        sa.column("id", sa.Integer()),
        sa.column("state", sa.String()),
        sa.column("submitted_at", sa.DateTime(timezone=True)),
        sa.column("answers", sa.JSON()),
        sa.column("form_version_id", sa.Integer()),
    )
    photo = sa.table(
        "application_photo",
        sa.column("application_id", sa.Integer()),
        sa.column("question_key", sa.String()),
        sa.column("sha256", sa.String()),
    )
    pictures: dict[int, dict[str, str]] = {}
    for owner, key, sha in conn.execute(
        sa.select(photo.c.application_id, photo.c.question_key, photo.c.sha256)
    ):
        pictures.setdefault(owner, {})[key] = sha
    rows: list[dict[str, Any]] = [
        {
            "application_id": row.id,
            "number": 1,
            "answers": row.answers,
            "pictures": pictures.get(row.id, {}),
            "form_version_id": row.form_version_id,
            "submitted_at": row.submitted_at,
        }
        for row in conn.execute(
            sa.select(application)
            .where(
                application.c.state.in_(("submitted", "withdrawn")),
                application.c.submitted_at.is_not(None),
            )
            .order_by(application.c.id)
        )
        if row.answers is not None
    ]
    if rows:
        conn.execute(sa.insert(kept), rows)


def downgrade() -> None:
    with op.batch_alter_table("gate_transfer") as batch:
        batch.drop_column("versions")
    op.drop_index("ix_application_version_form_version_id", table_name="application_version")
    op.drop_index("ix_application_version_application_id", table_name="application_version")
    op.drop_table("application_version")
