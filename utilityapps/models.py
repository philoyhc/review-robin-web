"""Utilities' tables (segments U4, U5 and U8)."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import (
    DateTime,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from utilityapps.db import Base


def _now() -> datetime:
    return datetime.now(UTC)


class PhotoPocPhoto(Base):
    """One saved photo of the photo upload proof of concept: the server's
    own re-encoded crop, never the upload (`utilityapps/guide/archive/
    segment_U4_photo_poc.md`, Semantics)."""

    __tablename__ = "photo_poc_photos"
    __table_args__ = (UniqueConstraint("public_id", name="uq_photo_poc_photos_public_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    public_id: Mapped[str] = mapped_column(String(16), nullable=False)
    uploaded_by: Mapped[str] = mapped_column(String(320), nullable=False)
    #: The uploader's Entra object ID, lower-cased (segment U8): whose photo
    #: it is for a granted user. Null on photos saved before U8, which only
    #: the super-admin sees.
    uploaded_by_oid: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_now
    )
    content_type: Mapped[str] = mapped_column(String(32), nullable=False)
    width: Mapped[int] = mapped_column(Integer, nullable=False)
    height: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    content: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)


class MailPocSend(Base):
    """One message the mail proof of concept queued: sent by the clock at
    ``send_at`` with nobody signed in (`utilityapps/guide/
    segment_U5_scheduled_mail_poc.md`, Semantics). ``status`` is one of
    `STATUSES`; a row is claimed (``pending`` → ``sending``) before it is
    sent, so it is sent at most once."""

    STATUSES = ("pending", "sending", "sent", "failed")

    __tablename__ = "mail_poc_sends"
    __table_args__ = (Index("ix_mail_poc_sends_status_send_at", "status", "send_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    #: The rows one *Schedule* made share it (up to five times).
    batch_id: Mapped[str] = mapped_column(String(16), nullable=False)
    created_by: Mapped[str] = mapped_column(String(320), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_now
    )
    send_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    #: The addressees, one per line.
    to_addresses: Mapped[str] = mapped_column(Text, nullable=False)
    subject: Mapped[str] = mapped_column(String(200), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="pending")
    claimed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    #: A failure's reason (`AppMailError.reason`): no address, no token.
    error: Mapped[str | None] = mapped_column(String(200), nullable=True)
    #: Graph's ``request-id`` for the send.
    request_id: Mapped[str | None] = mapped_column(String(64), nullable=True)


class DiagnosticEvent(Base):
    """One step a Utilities tool took, for its diagnostics log (segment
    U5): what happened, the status, the service's error identifier and
    the request IDs IT needs. Never a token, a secret, a message body or
    an address. Written by `utilityapps.diaglog` only; ``source`` names
    the tool, so later tools can share the table."""

    __tablename__ = "diagnostic_events"
    __table_args__ = (Index("ix_diagnostic_events_at", "at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_now)
    source: Mapped[str] = mapped_column(String(32), nullable=False)
    event: Mapped[str] = mapped_column(String(32), nullable=False)
    outcome: Mapped[str] = mapped_column(String(16), nullable=False)
    status: Mapped[int | None] = mapped_column(Integer, nullable=True)
    code: Mapped[str | None] = mapped_column(String(80), nullable=True)
    request_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    client_request_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    credential: Mapped[str | None] = mapped_column(String(32), nullable=True)
    recipients: Mapped[int | None] = mapped_column(Integer, nullable=True)
    #: What the step belongs to, such as a send row's ID; never personal.
    ref: Mapped[str | None] = mapped_column(String(32), nullable=True)


class UtilityUser(Base):
    """A person the super-admin added on the Admin page (segment U8): bound
    by their Entra object ID, never by an address (`cordware/spec/
    identity.md` "Matching a person"); ``email`` and ``name`` are the
    directory's snapshots for display. ``public_id`` names the row in
    URLs."""

    #: The longest name kept.
    NAME_LENGTH = 200

    __tablename__ = "utility_users"
    __table_args__ = (
        UniqueConstraint("public_id", name="uq_utility_users_public_id"),
        UniqueConstraint("object_id", name="uq_utility_users_object_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    public_id: Mapped[str] = mapped_column(String(16), nullable=False)
    #: Lower-cased and stripped, as Review Robin compares them.
    object_id: Mapped[str] = mapped_column(String(64), nullable=False)
    tenant_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    email: Mapped[str] = mapped_column(String(320), nullable=False)
    name: Mapped[str] = mapped_column(String(NAME_LENGTH), nullable=False)
    #: The adding super-admin's object ID, or their email where none.
    added_by: Mapped[str] = mapped_column(String(320), nullable=False)
    added_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_now
    )


class UtilityGrant(Base):
    """One tool a listed user may use: a key from `utilityapps/tools.py`.
    A key no longer in that registry is ignored, not an error."""

    __tablename__ = "utility_grants"
    __table_args__ = (UniqueConstraint("user_id", "tool_key", name="uq_utility_grants_user_tool"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("utility_users.id", ondelete="CASCADE", name="fk_utility_grants_user_id"),
        nullable=False,
    )
    tool_key: Mapped[str] = mapped_column(String(40), nullable=False)
    granted_by: Mapped[str] = mapped_column(String(320), nullable=False)
    granted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_now
    )
