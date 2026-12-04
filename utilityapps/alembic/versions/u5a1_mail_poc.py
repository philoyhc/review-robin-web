"""U5: the mail proof of concept's sends, and the diagnostics log

Revision ID: u5a1mailpoc01
Revises: u4a1photopoc01
Create Date: 2026-12-04
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "u5a1mailpoc01"
down_revision = "u4a1photopoc01"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "mail_poc_sends",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("batch_id", sa.String(16), nullable=False),
        sa.Column("created_by", sa.String(320), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("send_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("to_addresses", sa.Text(), nullable=False),
        sa.Column("subject", sa.String(200), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("claimed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("error", sa.String(200), nullable=True),
        sa.Column("request_id", sa.String(64), nullable=True),
    )
    op.create_index("ix_mail_poc_sends_status_send_at", "mail_poc_sends", ["status", "send_at"])
    op.create_table(
        "diagnostic_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("source", sa.String(32), nullable=False),
        sa.Column("event", sa.String(32), nullable=False),
        sa.Column("outcome", sa.String(16), nullable=False),
        sa.Column("status", sa.Integer(), nullable=True),
        sa.Column("code", sa.String(80), nullable=True),
        sa.Column("request_id", sa.String(64), nullable=True),
        sa.Column("client_request_id", sa.String(64), nullable=True),
        sa.Column("duration_ms", sa.Integer(), nullable=True),
        sa.Column("credential", sa.String(32), nullable=True),
        sa.Column("recipients", sa.Integer(), nullable=True),
        sa.Column("ref", sa.String(32), nullable=True),
    )
    op.create_index("ix_diagnostic_events_at", "diagnostic_events", ["at"])


def downgrade() -> None:
    op.drop_index("ix_diagnostic_events_at", table_name="diagnostic_events")
    op.drop_table("diagnostic_events")
    op.drop_index("ix_mail_poc_sends_status_send_at", table_name="mail_poc_sends")
    op.drop_table("mail_poc_sends")
