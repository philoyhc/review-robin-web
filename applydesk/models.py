"""Apply Desk's tables (segment AD2A): people, exercises, who operates
them, and the audit trail; an exercise's settings and tags (AD2B); its
timeline, gates, outcomes and Create dossiers (AD2C); its panels and roster
(AD2E); its form's cards (AD2D); its email ticks and templates (AD2L).
The rest of an exercise still comes from `applydesk/sample_data.py` until
the series' later segments (`applydesk/guide/ad2_series.md`)."""

from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
    false,
    text,
    true,
)
from sqlalchemy.orm import Mapped, mapped_column, validates

from applydesk.db import Base


def _now() -> datetime:
    return datetime.now(UTC)


class Person(Base):
    """Someone Apply Desk knows (ruling 73), bound by tenant and object ID
    once known; until then *pending*, found by `email_key` (the casefolded
    email) and bound at first sign-in. Email, UPN and name are snapshots.
    The operator allowlist is on the row (ruling 75): `may_operate`, set by
    the platform super-admin."""

    __tablename__ = "person"
    __table_args__ = (
        UniqueConstraint("tenant_id", "object_id", name="uq_person_tenant_object"),
        # One pending person per address (Codex on #4110); bound people may
        # share an address, theirs being a snapshot only.
        Index(
            "uq_person_pending_email",
            "email_key",
            unique=True,
            sqlite_where=text("object_id IS NULL"),
            postgresql_where=text("object_id IS NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    tenant_id: Mapped[str | None] = mapped_column(String(64))
    object_id: Mapped[str | None] = mapped_column(String(64))
    email: Mapped[str | None] = mapped_column(String(320))
    email_key: Mapped[str | None] = mapped_column(String(320), index=True)
    upn: Mapped[str | None] = mapped_column(String(320))
    display_name: Mapped[str | None] = mapped_column(String(255))
    # The casefolded name the people searches match (segment AD2E, AD-127):
    # SQLite's `lower()` is ASCII-only, so "émile" missed "Émile" there.
    # Kept in step with `display_name` by `_name_key` below. Three times the
    # name's width: casefolding lengthens some letters ("ß" is "ss"), at
    # most to three (Codex on #4169).
    display_name_key: Mapped[str | None] = mapped_column(String(765), index=True)
    bound_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # When they first signed in (segment AD2W): a directory pick is bound
    # without signing in, so `bound_at` is not it.
    first_signed_in_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_now
    )
    may_operate: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=false()
    )
    admitted_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("person.id", name="fk_person_admitted_by")
    )
    admitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # An Admin (segment AD2M): reaches the Admin pages and keeps the
    # operator list; made and unmade by the super-admin. An Admin is always
    # on the operator list too (Promote puts them there; Revoke refuses one).
    is_admin: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=false()
    )

    @validates("display_name")
    def _name_key(self, _key: str, value: str | None) -> str | None:
        self.display_name_key = value.casefold() if value else None
        return value

    @property
    def bound(self) -> bool:
        """Whether the person is tied to an account (tenant and object ID)."""
        return self.object_id is not None

    @property
    def label(self) -> str:
        """How pages name the person: their name, else their address."""
        return self.display_name or self.email or "Unknown person"


class Exercise(Base):
    """An exercise: its public ID (AD-53: unique per table) and its own
    settings (segment AD2B). `revision` 0 means no settings are recorded
    yet (a row AD2A made); the pages then keep the sample's. NULL is unset,
    never the text "Not set" (AD-60); a NULL help contact or timezone takes
    the operator settings' default (AD-54). Nothing is hard-deleted
    (ruling 74): `archived_at` and `deleted_at`."""

    __tablename__ = "exercise"
    __table_args__ = (
        UniqueConstraint("public_id", name="uq_exercise_public_id"),
        # One live exercise per code, ignoring case; archiving or deleting
        # frees it (segment AD2B).
        Index(
            "uq_exercise_live_code",
            "code_key",
            unique=True,
            sqlite_where=text(
                "code_key IS NOT NULL AND archived_at IS NULL AND deleted_at IS NULL"
            ),
            postgresql_where=text(
                "code_key IS NOT NULL AND archived_at IS NULL AND deleted_at IS NULL"
            ),
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    public_id: Mapped[str] = mapped_column(String(16), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_now
    )
    name: Mapped[str | None] = mapped_column(String(200))
    code: Mapped[str | None] = mapped_column(String(40))
    code_key: Mapped[str | None] = mapped_column(String(40))  # the code, casefolded
    description: Mapped[str | None] = mapped_column(Text)
    eligibility: Mapped[str | None] = mapped_column(String(16))  # "open", "invitation"
    blind: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=false()
    )
    help_contact: Mapped[str | None] = mapped_column(String(320))
    timezone: Mapped[str | None] = mapped_column(String(64))
    # *Results expected* (ruling 40): applicants' estimate, as typed.
    expected_outcome: Mapped[str | None] = mapped_column(String(80))
    created_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("person.id", name="fk_exercise_created_by")
    )
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # An Owner's *Close exercise* (segment AD3, R8), cleared by *Reopen*.
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    closed_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("person.id", name="fk_exercise_closed_by")
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revision: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    # Process's own revision (segment AD2C): 0 until its timeline is first
    # saved, the pages keeping the sample's; a Details save leaves it be.
    process_revision: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    # Panels' own revision (segment AD2E): 0 until its panels are first
    # saved, the pages keeping the sample's.
    panels_revision: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    # The form's heading and its own revision (segment AD2D): 0 until Form
    # is first saved, the pages keeping the sample's form.
    form_title: Mapped[str | None] = mapped_column(String(200))
    form_description: Mapped[str | None] = mapped_column(Text)
    form_revision: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    # The Dossiers grid's own revision (segment AD2H): a *Lock* sends the
    # one its page opened at, and one from an older page is refused.
    dossiers_revision: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    # Whether Process has recorded its email ticks (segment AD2L): until
    # then a sample keeps its own.
    sends_saved: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=false()
    )
    # How many dossiers one person may hold (segment AD2K, ruling 83), set
    # on the item that populates them: 1 to ``candidates.MAX_PER_PERSON``.
    dossiers_per_person: Mapped[int] = mapped_column(
        Integer, nullable=False, default=1, server_default="1"
    )


class ExerciseChange(Base):
    """A change to a published exercise that people are told about (segment
    AD3, R5 and R6; `changes`): its ``kind``, what it was when people last
    knew and what it is now, when it first moved from that (``since``), when
    and by whom it last moved. One entry per
    kind (a closing date moved back, its ``before`` and ``after`` alike, apart)
    until it is told (those told together share their ``told_at``), or dismissed
    with *Nothing to send* (segment AD7B)."""

    __tablename__ = "exercise_change"
    __table_args__ = (
        Index(
            "uq_exercise_change_untold",
            "exercise_id",
            "kind",
            unique=True,
            sqlite_where=text('told_at IS NULL AND dismissed_at IS NULL AND "before" <> "after"'),
            postgresql_where=text(
                'told_at IS NULL AND dismissed_at IS NULL AND "before" <> "after"'
            ),
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    exercise_id: Mapped[int] = mapped_column(
        ForeignKey("exercise.id", name="fk_exercise_change_exercise"), nullable=False, index=True
    )
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    before: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    after: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    since: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    changed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    changed_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("person.id", name="fk_exercise_change_changed_by")
    )
    told_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    dismissed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ExerciseTag(Base):
    """One tag on an exercise (segment AD2B): kept in the case first typed,
    unique per exercise ignoring case."""

    __tablename__ = "exercise_tag"
    __table_args__ = (UniqueConstraint("exercise_id", "label_key", name="uq_exercise_tag_label"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    exercise_id: Mapped[int] = mapped_column(
        ForeignKey("exercise.id", name="fk_exercise_tag_exercise"), nullable=False, index=True
    )
    label: Mapped[str] = mapped_column(String(40), nullable=False)
    label_key: Mapped[str] = mapped_column(String(40), nullable=False)


class ExerciseOperator(Base):
    """A person's grant on an exercise (ruling 73): one row per pair, its
    Owners marked. Removal sets `removed_at`; re-adding clears it. An
    exercise has one or more Owners (segment AD2M: an Admin or the
    super-admin adopting one becomes an Owner beside the others); every
    change to them runs under the exercise's row lock
    (`applydesk/operators.py`), which replaced the one-Owner index."""

    __tablename__ = "exercise_operator"
    __table_args__ = (
        UniqueConstraint("exercise_id", "person_id", name="uq_exercise_operator_pair"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    exercise_id: Mapped[int] = mapped_column(
        ForeignKey("exercise.id", name="fk_exercise_operator_exercise"), nullable=False
    )
    person_id: Mapped[int] = mapped_column(
        ForeignKey("person.id", name="fk_exercise_operator_person"), nullable=False
    )
    is_owner: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=false()
    )
    added_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("person.id", name="fk_exercise_operator_added_by")
    )
    added_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_now
    )
    removed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


def _exercise_fk(table: str) -> Mapped[int]:
    return mapped_column(
        ForeignKey("exercise.id", name=f"fk_{table}_exercise"), nullable=False, index=True
    )


class Stage(Base):
    """A stage of an exercise's timeline (segment AD2C, rulings 15 and
    35): its place, name and dates (NULL unset), its status, whether
    applicants see it, and, on the stage holding the form, the form's
    state (AD-59). ``kind`` is what it holds (segment AD2Z): "form",
    "candidates", "outcome" or "gates", "" while empty. A single-item
    stage's dates are its item's: the form's window, an outcome's one date
    (``ends_at``, no start), none for Create dossiers. ``key`` is stable
    across saves (``s<n>``). Retired, never deleted (ruling 74)."""

    __tablename__ = "stage"
    __table_args__ = (UniqueConstraint("exercise_id", "key", name="uq_stage_key"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    exercise_id: Mapped[int] = _exercise_fk("stage")
    key: Mapped[str] = mapped_column(String(16), nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    name: Mapped[str | None] = mapped_column(String(200))
    starts_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ends_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="draft")
    shown: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    kind: Mapped[str] = mapped_column(String(16), nullable=False, default="", server_default="")
    # "draft", "open" or "closed" on the stage holding the form (ruling 24).
    form_state: Mapped[str | None] = mapped_column(String(8))
    form_opened_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    form_closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    retired_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Gate(Base):
    """A gate (rulings 21, 27, 28): its ``key`` unique per exercise and never
    reused, its handle in URLs and file names (ruling 37, AD-48); its
    number is computed for display. ``rule`` is validated JSON whose
    references are keys (AD-62)."""

    __tablename__ = "gate"
    __table_args__ = (UniqueConstraint("exercise_id", "key", name="uq_gate_key"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    exercise_id: Mapped[int] = _exercise_fk("gate")
    stage_id: Mapped[int] = mapped_column(
        ForeignKey("stage.id", name="fk_gate_stage"), nullable=False, index=True
    )
    key: Mapped[str] = mapped_column(String(16), nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    label: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    via: Mapped[str] = mapped_column(String(16), nullable=False, default="RRW")
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    confidential: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    # On the candidates' timeline (segment AD2Z rung 7e): a gate among
    # several says so of itself; its stage is shown while one of them is.
    shown: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    mode: Mapped[str] = mapped_column(String(16), nullable=False, default="automatic")
    total_min: Mapped[int | None] = mapped_column(Integer)
    total_max: Mapped[int | None] = mapped_column(Integer)
    review_from: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    review_to: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    rule: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    retired_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Segment AD2P: how many times its pairs have changed; the gate page
    # sends the one it opened at, and a stale change is refused.
    pairs_revision: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    # Segment AD2T: its Review Robin session's state as last known (""
    # none yet, else one of ``RR_STATES``), when each step happened, and
    # how many times the card's steps have changed it (a stale step is
    # refused). *Not ready* and *Ready* are derived, never stored.
    rr_state: Mapped[str] = mapped_column(String(16), nullable=False, default="", server_default="")
    set_up_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    opened_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    detached_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    concluded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    rr_revision: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    # Segment AD6D: which of its Review Robin sessions is current, 1 for the
    # first; a detached gate's new set-up starts the next.
    rr_round: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")


#: A gate's Review Robin states (segment AD2T), in the order they come.
RR_STATES = ("set_up", "sent", "opened", "closed", "detached", "results_in")
#: Those in which its Review Robin session has opened (`workflow.gate_opened`).
RR_OPENED = ("opened", "closed", "detached", "results_in")


class GateTransfer(Base):
    """One transfer to Review Robin (segment AD2T; ruling 24): a set-up,
    a send or a re-send, the sender's ``transfer_id``, the session's name
    and code, the receipt, and what it sent, the bundle's four files as
    CSV text with their digest. A gate's latest send is its frozen copy."""

    __tablename__ = "gate_transfer"
    __table_args__ = (UniqueConstraint("transfer_id", name="uq_gate_transfer_transfer_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    gate_id: Mapped[int] = mapped_column(
        ForeignKey("gate.id", name="fk_gate_transfer_gate"), nullable=False, index=True
    )
    transfer_id: Mapped[str] = mapped_column(String(36), nullable=False)
    kind: Mapped[str] = mapped_column(String(8), nullable=False)
    session_name: Mapped[str] = mapped_column(String(255), nullable=False)
    session_code: Mapped[str] = mapped_column(String(64), nullable=False)
    digest: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    reviewers_csv: Mapped[str] = mapped_column(Text, nullable=False, default="")
    reviewees_csv: Mapped[str] = mapped_column(Text, nullable=False, default="")
    relationships_csv: Mapped[str] = mapped_column(Text, nullable=False, default="")
    settings_csv: Mapped[str] = mapped_column(Text, nullable=False, default="")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    session_home_url: Mapped[str] = mapped_column(Text, nullable=False, default="")
    made_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("person.id", name="fk_gate_transfer_made_by")
    )
    made_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    # Segment AD6D: the gate's session round the transfer belongs to.
    session_round: Mapped[int] = mapped_column(
        Integer, nullable=False, default=1, server_default="1"
    )
    #: Which version of its application each dossier entered with (segment
    #: AD3, R3), by Dossier ID: ``{"application": <ID>, "version": <n>}``. One
    #: with no version kept is left out. None for a set-up, which sends no
    #: dossiers, and for a transfer from before versions.
    versions: Mapped[dict[str, Any] | None] = mapped_column(JSON)


class GateProgress(Base):
    """One evaluator's progress at a gate as the last pull reported it
    (segment AD2T; AD-32): their pairs and how many are done. The gate's
    line is counted from these rows, never kept as text."""

    __tablename__ = "gate_progress"
    __table_args__ = (UniqueConstraint("gate_id", "person_id", name="uq_gate_progress_pair"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    gate_id: Mapped[int] = mapped_column(
        ForeignKey("gate.id", name="fk_gate_progress_gate"), nullable=False, index=True
    )
    person_id: Mapped[int] = mapped_column(
        ForeignKey("person.id", name="fk_gate_progress_person"), nullable=False, index=True
    )
    pairs: Mapped[int] = mapped_column(Integer, nullable=False)
    done: Mapped[int] = mapped_column(Integer, nullable=False)
    pulled_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class GateField(Base):
    """A response field evaluators answer (ruling 28), by a stable key
    Review Robin reports under (AD-51)."""

    __tablename__ = "gate_field"
    __table_args__ = (UniqueConstraint("gate_id", "key", name="uq_gate_field_key"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    gate_id: Mapped[int] = mapped_column(
        ForeignKey("gate.id", name="fk_gate_field_gate"), nullable=False, index=True
    )
    key: Mapped[str] = mapped_column(String(16), nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    label: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    type: Mapped[str] = mapped_column(String(16), nullable=False, default="integer")
    min: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    max: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    step: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    options: Mapped[str] = mapped_column(Text, nullable=False, default="")
    # A bounded Integer or Decimal answered as Review Robin's scale (segment
    # AD2S): ``type`` stays the number type, as Review Robin's does, and the
    # labels read ``start|middle|end``, "" for none.
    scale: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    scale_labels: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    required: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    help: Mapped[str] = mapped_column(Text, nullable=False, default="")
    retired_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class GateResult(Base):
    """One of a gate's results (ruling 21): position 1 is the headline; the
    field it collates by FK, never a copy of it (AD-51)."""

    __tablename__ = "gate_result"
    __table_args__ = (UniqueConstraint("gate_id", "key", name="uq_gate_result_key"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    gate_id: Mapped[int] = mapped_column(
        ForeignKey("gate.id", name="fk_gate_result_gate"), nullable=False, index=True
    )
    key: Mapped[str] = mapped_column(String(16), nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    field_id: Mapped[int | None] = mapped_column(
        ForeignKey("gate_field.id", name="fk_gate_result_field")
    )
    derive: Mapped[str] = mapped_column(String(16), nullable=False, default="mean")
    value: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    at_least: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    ignore_zero: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    retired_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class GateSource(Base):
    """One of a gate's ranked evaluator sources (ruling 27): ``ref`` a panel
    key or a Form question until AD2E and AD2D store those. Rewritten
    with its gate on each save."""

    __tablename__ = "gate_source"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    gate_id: Mapped[int] = mapped_column(
        ForeignKey("gate.id", name="fk_gate_source_gate"), nullable=False, index=True
    )
    rank: Mapped[int] = mapped_column(Integer, nullable=False)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    ref: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    min: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    max: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    all_members: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class Outcome(Base):
    """An outcome (rulings 13, 14, 38): its key unique per exercise and never
    reused, its rule; *Decided* is derived, never stored. Its one date is
    its stage's ``ends_at`` (segment AD2Z: an outcome is a stage of its own)."""

    __tablename__ = "outcome"
    __table_args__ = (UniqueConstraint("exercise_id", "key", name="uq_outcome_key"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    exercise_id: Mapped[int] = _exercise_fk("outcome")
    stage_id: Mapped[int] = mapped_column(
        ForeignKey("stage.id", name="fk_outcome_stage"), nullable=False, index=True
    )
    key: Mapped[str] = mapped_column(String(16), nullable=False)
    label: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    rule: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    # Who its release reaches (segment AD7A, R8): Process's *Update timeline*
    # ticks, read when it is released; one already made keeps its own rows.
    reaches_applicants: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=true()
    )
    reaches_evaluators: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=false()
    )
    retired_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class OutcomeValue(Base):
    """A value an outcome decides (AD-57): rules name it by key, kept
    while its label stands or is renamed on Process (the page carries each
    value's key, `process_store`); ``advances`` says whether it takes the
    application on."""

    __tablename__ = "outcome_value"
    __table_args__ = (UniqueConstraint("outcome_id", "key", name="uq_outcome_value_key"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    outcome_id: Mapped[int] = mapped_column(
        ForeignKey("outcome.id", name="fk_outcome_value_outcome"), nullable=False, index=True
    )
    key: Mapped[str] = mapped_column(String(16), nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    label: Mapped[str] = mapped_column(String(200), nullable=False)
    advances: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    retired_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class OutcomeWeight(Base):
    """A gate result's weight in an outcome's combined result: the gate by
    FK, the result by its key on it ("" reads its first, ruling 21).
    Rewritten with its outcome on each save."""

    __tablename__ = "outcome_weight"
    __table_args__ = (
        UniqueConstraint("outcome_id", "gate_id", "result_key", name="uq_outcome_weight_pair"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    outcome_id: Mapped[int] = mapped_column(
        ForeignKey("outcome.id", name="fk_outcome_weight_outcome"), nullable=False, index=True
    )
    gate_id: Mapped[int] = mapped_column(
        ForeignKey("gate.id", name="fk_outcome_weight_gate"), nullable=False
    )
    result_key: Mapped[str] = mapped_column(String(16), nullable=False, default="")
    weight: Mapped[float] = mapped_column(Float, nullable=False)


class OutcomeRelease(Base):
    """An outcome released to one audience (``applicants`` or ``reviewers``),
    by whom and when (ruling 38): written only by a release (AD2F's
    *Release*). Whom it opens to, and what, is ruling 79's views (AD2V).
    One live row per outcome and audience; one withdrawn is kept, and a
    release made again is a new row (segment AD7A)."""

    __tablename__ = "outcome_release"
    __table_args__ = (
        Index(
            "uq_outcome_release_live",
            "outcome_id",
            "audience",
            unique=True,
            sqlite_where=text("withdrawn_at IS NULL"),
            postgresql_where=text("withdrawn_at IS NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    outcome_id: Mapped[int] = mapped_column(
        ForeignKey("outcome.id", name="fk_outcome_release_outcome"), nullable=False, index=True
    )
    audience: Mapped[str] = mapped_column(String(16), nullable=False)
    released_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    released_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("person.id", name="fk_outcome_release_by")
    )
    # When it opens (segment AD7A): empty, from ``released_at``. Until then
    # it reads as unreleased to all but operators.
    opens_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # When its emails were queued (segment AD7B), once it opened; empty until.
    notified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # A release withdrawn (unticked) deletes nothing (segment AD2H).
    withdrawn_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Why it was withdrawn, for operators only (segment AD7A).
    reason: Mapped[str] = mapped_column(String(500), nullable=False, default="", server_default="")


#: How a cell was set (segment AD2H): by its column's rule, by hand, by a
#: CSV, or recorded by the seed from a sample.
CELL_HOW = ("rule", "hand", "csv", "seed")


#: How a pair was made (segment AD2P): proposed by the fill, or by hand.
PAIR_MADE_BY = ("fill", "hand")


class Pair(Base):
    """One evaluator on one dossier at one gate (segment AD2P; ruling 27):
    the source that gave them (``source_kind`` ``panel`` with the panel's
    key, or ``nominated`` with the question's, and ``source_rank`` its row
    among the gate's sources), their place among the
    dossier's evaluators, and how and when the pair was made. Proposed
    once by the fill (`pairs.reconcile`), then kept: a change recomputes
    only the dossiers it touches (ruling 82)."""

    __tablename__ = "pair"
    __table_args__ = (
        UniqueConstraint("gate_id", "dossier_id", "person_id", name="uq_pair_triple"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    gate_id: Mapped[int] = mapped_column(
        ForeignKey("gate.id", name="fk_pair_gate"), nullable=False, index=True
    )
    dossier_id: Mapped[int] = mapped_column(
        ForeignKey("dossier.id", name="fk_pair_dossier"), nullable=False, index=True
    )
    person_id: Mapped[int] = mapped_column(
        ForeignKey("person.id", name="fk_pair_person"), nullable=False, index=True
    )
    source_kind: Mapped[str] = mapped_column(String(16), nullable=False)
    source_ref: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    # The source row's place among the gate's sources (Codex on #4354): a
    # panel named on two rows is two sources, each with its own min and max.
    source_rank: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    made_by: Mapped[str] = mapped_column(String(8), nullable=False)
    made_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class GateDossier(Base):
    """A dossier's standing at a gate (segment AD2P): approved (ruling 34),
    edited by hand (a removal too, so the fill never puts a pair back),
    and ``flagged``, why a change that touched it left it alone (ruling
    82). One row per gate and dossier, made when first needed."""

    __tablename__ = "gate_dossier"
    __table_args__ = (UniqueConstraint("gate_id", "dossier_id", name="uq_gate_dossier_pair"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    gate_id: Mapped[int] = mapped_column(
        ForeignKey("gate.id", name="fk_gate_dossier_gate"), nullable=False, index=True
    )
    dossier_id: Mapped[int] = mapped_column(
        ForeignKey("dossier.id", name="fk_gate_dossier_dossier"), nullable=False, index=True
    )
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    approved_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("person.id", name="fk_gate_dossier_approved_by")
    )
    edited_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    flagged: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")


class GateEntry(Base):
    """A dossier at a gate (segment AD2H; AD-58): *Entered* or *Not
    entered*, how it was set, by whom and when. No row is *—*."""

    __tablename__ = "gate_entry"
    __table_args__ = (UniqueConstraint("dossier_id", "gate_id", name="uq_gate_entry_pair"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    dossier_id: Mapped[int] = mapped_column(
        ForeignKey("dossier.id", name="fk_gate_entry_dossier"), nullable=False, index=True
    )
    gate_id: Mapped[int] = mapped_column(
        ForeignKey("gate.id", name="fk_gate_entry_gate"), nullable=False, index=True
    )
    entered: Mapped[bool] = mapped_column(Boolean, nullable=False)
    how: Mapped[str] = mapped_column(String(8), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    set_by_id: Mapped[int | None] = mapped_column(ForeignKey("person.id", name="fk_gate_entry_by"))
    set_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class GateResultValue(Base):
    """A gate's finished result for a dossier, one row per result (segment
    AD2H; ruling 21): a number for a mean or a share, text for a list's
    value or joined comments. Results arrive (the seed, AD6's pull); the
    grid never writes them."""

    __tablename__ = "gate_result_value"
    __table_args__ = (
        UniqueConstraint("dossier_id", "gate_result_id", name="uq_gate_result_value_pair"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    dossier_id: Mapped[int] = mapped_column(
        ForeignKey("dossier.id", name="fk_gate_result_value_dossier"), nullable=False, index=True
    )
    gate_result_id: Mapped[int] = mapped_column(
        ForeignKey("gate_result.id", name="fk_gate_result_value_result"), nullable=False, index=True
    )
    number: Mapped[float | None] = mapped_column(Float)
    text: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    set_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class OutcomeDecision(Base):
    """A dossier's value at an outcome (segment AD2H; AD-58), one of its
    values by FK, how it was set, by whom and when. No row is *Pending*."""

    __tablename__ = "outcome_decision"
    __table_args__ = (
        UniqueConstraint("dossier_id", "outcome_id", name="uq_outcome_decision_pair"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    dossier_id: Mapped[int] = mapped_column(
        ForeignKey("dossier.id", name="fk_outcome_decision_dossier"), nullable=False, index=True
    )
    outcome_id: Mapped[int] = mapped_column(
        ForeignKey("outcome.id", name="fk_outcome_decision_outcome"), nullable=False, index=True
    )
    value_id: Mapped[int] = mapped_column(
        ForeignKey("outcome_value.id", name="fk_outcome_decision_value"), nullable=False
    )
    how: Mapped[str] = mapped_column(String(8), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    set_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("person.id", name="fk_outcome_decision_by")
    )
    set_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    # When the result became what it is (segment AD7A): ``set_at`` moves with
    # how it was set too. Empty for one set before this was kept.
    result_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class OutcomeText(Base):
    """What a dossier's applicant reads under its result at an outcome
    (segment AD7A, R7): a note and next steps, plain text, "" for none. Apart
    from `OutcomeDecision`, as one written while the outcome is *Pending* is
    kept, shown to nobody. No row is neither. Operators and the applicant
    read it; evaluators never do."""

    __tablename__ = "outcome_text"
    __table_args__ = (UniqueConstraint("dossier_id", "outcome_id", name="uq_outcome_text_pair"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    dossier_id: Mapped[int] = mapped_column(
        ForeignKey("dossier.id", name="fk_outcome_text_dossier"), nullable=False, index=True
    )
    outcome_id: Mapped[int] = mapped_column(
        ForeignKey("outcome.id", name="fk_outcome_text_outcome"), nullable=False, index=True
    )
    note: Mapped[str] = mapped_column(Text, nullable=False)
    next_steps: Mapped[str] = mapped_column(Text, nullable=False)
    set_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("person.id", name="fk_outcome_text_by")
    )
    set_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class ResultChange(Base):
    """A released result that stopped showing (segment AD7A, R4, R5): what
    it said, from when to when, whether its applicant could read it, and
    who changed it and why. ``kind`` is ``corrected``, another result in its
    place, or ``withdrawn``, none. Written in the transaction that changes
    it (`cells.save`); never changed after."""

    __tablename__ = "result_change"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    dossier_id: Mapped[int] = mapped_column(
        ForeignKey("dossier.id", name="fk_result_change_dossier"), nullable=False, index=True
    )
    outcome_id: Mapped[int] = mapped_column(
        ForeignKey("outcome.id", name="fk_result_change_outcome"), nullable=False, index=True
    )
    value_id: Mapped[int] = mapped_column(
        ForeignKey("outcome_value.id", name="fk_result_change_value"), nullable=False
    )
    # The value as it read then: its row may be renamed since.
    label: Mapped[str] = mapped_column(String(200), nullable=False)
    note: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    next_steps: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    to_applicant: Mapped[bool] = mapped_column(Boolean, nullable=False)
    shown_from: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    shown_until: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    reason: Mapped[str] = mapped_column(String(500), nullable=False)
    changed_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("person.id", name="fk_result_change_by")
    )


class Invitee(Base):
    """Someone a Form invites (ruling 84, segment AD2I): a person who may
    submit, up to the exercise's dossiers per person, their dossiers made
    only as they submit. Listed once per exercise (``uq_invitee_pair``);
    removing sets ``removed_at``, adding again clears it."""

    __tablename__ = "invitee"
    __table_args__ = (UniqueConstraint("exercise_id", "person_id", name="uq_invitee_pair"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    exercise_id: Mapped[int] = _exercise_fk("invitee")
    person_id: Mapped[int] = mapped_column(
        ForeignKey("person.id", name="fk_invitee_person"), nullable=False
    )
    via: Mapped[str] = mapped_column(String(8), nullable=False)  # "search" or "csv"
    added_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("person.id", name="fk_invitee_added_by")
    )
    added_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_now
    )
    removed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Candidate(Base):
    """One entry on an exercise's *Create dossiers* list (rulings 77, 83):
    someone added by hand, through the people search or a CSV, one dossier
    each, so a person may hold several, with no most per person (author,
    2026-11-27; ``dossiers_per_person`` is the Form's). Removing an entry
    sets ``removed_at``; adding the person again is a new entry."""

    __tablename__ = "candidate"
    __table_args__ = (Index("ix_candidate_person", "exercise_id", "person_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    exercise_id: Mapped[int] = _exercise_fk("candidate")
    person_id: Mapped[int] = mapped_column(
        ForeignKey("person.id", name="fk_candidate_person"), nullable=False
    )
    via: Mapped[str] = mapped_column(String(8), nullable=False)  # "search" or "csv"
    # What tells one entry of a person's from another, as the CSV gave it.
    title: Mapped[str] = mapped_column(String(300), nullable=False, default="", server_default="")
    added_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("person.id", name="fk_candidate_added_by")
    )
    added_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_now
    )
    removed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Its dossier fields' values by key (segment AD4G): ``{"d1": "Physics"}``,
    # a list for a choose-any; filled only by a CSV upload.
    fields: Mapped[dict[str, Any] | None] = mapped_column(JSON)


class DossierField(Base):
    """One field a *Create dossiers* dossier carries (segment AD4G): a label,
    a type of the Form's (String, Integer, Decimal, List), its bounds or
    options, *Required* and *Shown to evaluators*. ``key`` is ``d<n>``,
    minted by the server and never reused; removing one sets
    ``retired_at`` (ruling 74)."""

    __tablename__ = "dossier_field"
    __table_args__ = (UniqueConstraint("exercise_id", "key", name="uq_dossier_field_key"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    exercise_id: Mapped[int] = _exercise_fk("dossier_field")
    key: Mapped[str] = mapped_column(String(16), nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    label: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    type: Mapped[str] = mapped_column(String(16), nullable=False, default="string")
    min: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    max: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    step: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    options: Mapped[str] = mapped_column(Text, nullable=False, default="")
    exclusive: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    required: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    # Segment AD2V (ruling 71): as a form question's.
    ceiling: Mapped[str] = mapped_column(String(16), nullable=False, default="", server_default="")
    retired_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Application(Base):
    """One application to an exercise (segment AD2J; AD-38): its applicant a
    person (ruling 73), its name as they gave it, and its state, `draft`,
    `submitted` or `withdrawn`, with the time of each move. A withdrawn
    application keeps its `submitted_at`. ``form_revision`` is the
    exercise's when it was submitted. Rows are in the order applications
    came in (``id``); nothing is deleted (ruling 74)."""

    __tablename__ = "application"
    __table_args__ = (UniqueConstraint("public_id", name="uq_application_public_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    public_id: Mapped[str] = mapped_column(String(10), nullable=False)
    exercise_id: Mapped[int] = _exercise_fk("application")
    person_id: Mapped[int] = mapped_column(
        ForeignKey("person.id", name="fk_application_person"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    title: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    state: Mapped[str] = mapped_column(String(10), nullable=False)  # draft, submitted, withdrawn
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_now
    )
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    withdrawn_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    withdraw_reason: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    form_revision: Mapped[int | None] = mapped_column(Integer)
    #: The frozen form this application answers (segment AD4B); None for an
    #: application from before versions, or a sample's.
    form_version_id: Mapped[int | None] = mapped_column(
        ForeignKey("form_version.id", name="fk_application_form_version"), index=True
    )
    #: The applicant's answers by question key (segment AD4C): text, or a
    #: list for *Choose any* and *Select people*. None until first saved
    #: (a sample's answers are derived, `sample_data.answers`).
    answers: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    #: Raised by every save: a save from an older page is refused (AD4C).
    revision: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    #: The Create dossiers dossier it is for, picked at *Start* where the
    #: Form follows that item, and never changed (segment AD4F); None where
    #: the Form is first (`Dossier.application_id` points back instead).
    #: ``use_alter``: the two tables name each other.
    dossier_id: Mapped[int | None] = mapped_column(
        ForeignKey("dossier.id", name="fk_application_dossier", use_alter=True), index=True
    )


class ApplicationVersion(Base):
    """An application as it was submitted (segment AD3, R3): one row per
    submit, numbered 1, 2, … per application, written with the submit and
    never changed, though the application goes back to a draft and is
    submitted again. ``pictures`` is each photo question's `sha256`, not the
    picture: a replaced one is not kept. A sample's application has none."""

    __tablename__ = "application_version"
    __table_args__ = (
        UniqueConstraint("application_id", "number", name="uq_application_version_number"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    application_id: Mapped[int] = mapped_column(
        ForeignKey("application.id", name="fk_application_version_application"),
        nullable=False,
        index=True,
    )
    number: Mapped[int] = mapped_column(Integer, nullable=False)
    answers: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    pictures: Mapped[dict[str, str]] = mapped_column(JSON, nullable=False)
    form_version_id: Mapped[int | None] = mapped_column(
        ForeignKey("form_version.id", name="fk_application_version_form_version"), index=True
    )
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class ApplicationPhoto(Base):
    """A photo question's answer (segment AD4E): the JPEG the server made
    from the applicant's upload and frame, one per application and question
    key. The original upload is never kept. A draft's photo is replaced in
    place and removed outright, as it was never submitted (AD4E, Judgment
    calls); a submitted application's is kept with its answers until its
    exercise is archived or deleted, when ``content`` goes for good and ``deleted_at`` is
    set, the rest of the row staying (segment AD3, R9)."""

    __tablename__ = "application_photo"
    __table_args__ = (
        CheckConstraint(
            "(content IS NULL) = (deleted_at IS NOT NULL)", name="ck_application_photo_deleted"
        ),
        UniqueConstraint("application_id", "question_key", name="uq_application_photo_question"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    application_id: Mapped[int] = mapped_column(
        ForeignKey("application.id", name="fk_application_photo_application"),
        nullable=False,
        index=True,
    )
    question_key: Mapped[str] = mapped_column(String(16), nullable=False)
    #: The upload's own name, as the applicant's device gave it (shown, and
    #: Extract's cell); never a path.
    file_name: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    #: ``photo`` or ``document``: the size it was kept at (AD4E *Kept as*).
    kept_as: Mapped[str] = mapped_column(String(10), nullable=False)
    content_type: Mapped[str] = mapped_column(String(32), nullable=False)
    width: Mapped[int] = mapped_column(Integer, nullable=False)
    height: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    content: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    saved_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_now
    )


class Dossier(Base):
    """The record a panel opens about one candidate's one entry (segment
    AD2F; rulings 25, 26, 32, 81): its own public ID, never the
    application's, and its source, a Create dossiers entry or an application,
    each at most once. A later Form's applications name the dossier they are
    for (``application.dossier_id``, segment AD4F). Retiring sets ``retired_at`` (ruling 74)."""

    __tablename__ = "dossier"
    __table_args__ = (
        UniqueConstraint("public_id", name="uq_dossier_public_id"),
        UniqueConstraint("application_id", name="uq_dossier_application"),
        UniqueConstraint("candidate_id", name="uq_dossier_candidate"),
        CheckConstraint(
            "application_id IS NOT NULL OR candidate_id IS NOT NULL", name="ck_dossier_a_source"
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    public_id: Mapped[str] = mapped_column(String(10), nullable=False)
    exercise_id: Mapped[int] = _exercise_fk("dossier")
    application_id: Mapped[int | None] = mapped_column(
        ForeignKey("application.id", name="fk_dossier_application")
    )
    candidate_id: Mapped[int | None] = mapped_column(
        ForeignKey("candidate.id", name="fk_dossier_candidate")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_now
    )
    retired_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Panel(Base):
    """A named roster an exercise keeps (segment AD2E; rulings 4, 19, 39):
    keyed per exercise (``panel-<n>``, minted by the server, never reused),
    named uniquely among its live panels; retiring sets ``retired_at``
    (ruling 74)."""

    __tablename__ = "panel"
    __table_args__ = (
        UniqueConstraint("exercise_id", "key", name="uq_panel_key"),
        Index(
            "uq_panel_live_name",
            "exercise_id",
            "name_key",
            unique=True,
            sqlite_where=text("retired_at IS NULL"),
            postgresql_where=text("retired_at IS NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    exercise_id: Mapped[int] = _exercise_fk("panel")
    key: Mapped[str] = mapped_column(String(40), nullable=False)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    name_key: Mapped[str] = mapped_column(String(240), nullable=False)  # casefolded: 3 x 80
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    retired_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class RosterEntry(Base):
    """Someone on an exercise's Panels table (ruling 20), on a panel or on
    none: the name as typed and the note, one per person (AD-50). Removing
    them sets ``retired_at``; adding them again clears it."""

    __tablename__ = "roster_entry"
    __table_args__ = (UniqueConstraint("exercise_id", "person_id", name="uq_roster_entry_pair"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    exercise_id: Mapped[int] = _exercise_fk("roster_entry")
    person_id: Mapped[int] = mapped_column(
        ForeignKey("person.id", name="fk_roster_entry_person"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    note: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    retired_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class PanelMember(Base):
    """A roster entry on a panel; unticking sets ``retired_at``, ticking
    again clears it."""

    __tablename__ = "panel_member"
    __table_args__ = (UniqueConstraint("panel_id", "roster_entry_id", name="uq_panel_member_pair"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    panel_id: Mapped[int] = mapped_column(
        ForeignKey("panel.id", name="fk_panel_member_panel"), nullable=False, index=True
    )
    roster_entry_id: Mapped[int] = mapped_column(
        ForeignKey("roster_entry.id", name="fk_panel_member_entry"), nullable=False, index=True
    )
    retired_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class FormCard(Base):
    """One card of an exercise's form (segment AD2D; AD-45): a field, a
    section or a page break, in the form's order. ``key`` is stable across
    saves and renames (``q<n>``, minted by the server, never reused), so a
    rule names a question by it. The text widths are Form's own checks;
    ``pool`` is ``institution`` or a panel's key. Removing a card sets
    ``retired_at`` (ruling 74)."""

    __tablename__ = "form_card"
    __table_args__ = (UniqueConstraint("exercise_id", "key", name="uq_form_card_key"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    exercise_id: Mapped[int] = _exercise_fk("form_card")
    key: Mapped[str] = mapped_column(String(40), nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)  # field, section, pagebreak
    type: Mapped[str] = mapped_column(String(16), nullable=False, default="string")
    label: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    help: Mapped[str] = mapped_column(Text, nullable=False, default="")
    min: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    max: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    step: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    options: Mapped[str] = mapped_column(Text, nullable=False, default="")
    exclusive: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    ratio_w: Mapped[str] = mapped_column(String(6), nullable=False, default="4")
    ratio_h: Mapped[str] = mapped_column(String(6), nullable=False, default="5")
    # Segment AD4E: a photo's *Kept as*, ``photo`` (600 px on the longer
    # side) or ``document`` (1754 px, a readable A4 page).
    kept_as: Mapped[str] = mapped_column(
        String(10), nullable=False, default="photo", server_default="photo"
    )
    pool: Mapped[str] = mapped_column(String(80), nullable=False, default="institution")
    required: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    # Segment AD2V (ruling 71): the views it may never reach, ``evaluators``,
    # ``candidates`` or ``both``; "" for no limit.
    ceiling: Mapped[str] = mapped_column(String(16), nullable=False, default="", server_default="")
    # Segment AD4G: the dossier field it draws on (its ``d<n>`` key) and
    # how, ``edit`` (pre-filled, editable) or ``show`` (displayed only);
    # both "" for none.
    prefill: Mapped[str] = mapped_column(String(16), nullable=False, default="", server_default="")
    prefill_mode: Mapped[str] = mapped_column(
        String(8), nullable=False, default="", server_default=""
    )
    retired_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class FormVersion(Base):
    """A form as it was published (segment AD4B): frozen when the stage
    holding the Form is published, numbered 1, 2, … per exercise. ``frozen``
    holds the form's title and description and its live cards' fields in
    order, keys included, as `form_store` builds them for the pages. A
    version is written once and never changed or deleted (ruling 74);
    ``form_revision`` is the exercise's it froze, so publishing an unedited
    form again reuses it."""

    __tablename__ = "form_version"
    __table_args__ = (UniqueConstraint("exercise_id", "number", name="uq_form_version_number"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    exercise_id: Mapped[int] = _exercise_fk("form_version")
    number: Mapped[int] = mapped_column(Integer, nullable=False)
    form_revision: Mapped[int] = mapped_column(Integer, nullable=False)
    frozen: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    frozen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_now
    )
    frozen_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("person.id", name="fk_form_version_frozen_by")
    )


class EmailSend(Base):
    """One email Process ticks (segment AD2L; rulings 16, 65): ``item`` is
    ``receipt``, ``reminder`` or an outcome's key, ``audience``
    ``Applicants`` or ``Evaluators``. Recorded with Process's save; an
    unticked one is retired (ruling 74)."""

    __tablename__ = "email_send"
    __table_args__ = (
        UniqueConstraint("exercise_id", "item", "audience", name="uq_email_send_pair"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    exercise_id: Mapped[int] = _exercise_fk("email_send")
    item: Mapped[str] = mapped_column(String(40), nullable=False)
    audience: Mapped[str] = mapped_column(String(16), nullable=False)
    retired_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class EmailTemplate(Base):
    """An email's template (segment AD2L; ruling 54), by the item and
    audience it is owed for: its subject and body as its Emails card last
    saved them, and ``version``, how many times it was saved, which a card
    sends back so a save from an older page is refused."""

    __tablename__ = "email_template"
    __table_args__ = (
        UniqueConstraint("exercise_id", "item", "audience", name="uq_email_template_pair"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    exercise_id: Mapped[int] = _exercise_fk("email_template")
    item: Mapped[str] = mapped_column(String(40), nullable=False)
    audience: Mapped[str] = mapped_column(String(16), nullable=False)
    subject: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    body: Mapped[str] = mapped_column(Text, nullable=False, default="")
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    saved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Message(Base):
    """One email to one person (segment AD7B), queued in the transaction of
    what caused it and sent by the clock (`mail_clock`). ``occasion`` names
    that cause and person, once ever, so nothing is queued twice. ``subject``,
    ``body`` and ``address`` are as sent, blank until the clock writes them;
    ``why`` is a key of `messages.WHY`. ``item`` and ``audience`` find its
    template."""

    __tablename__ = "message"
    __table_args__ = (
        UniqueConstraint("occasion", name="uq_message_occasion"),
        Index("ix_message_state_due", "state", "due_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    exercise_id: Mapped[int] = mapped_column(
        ForeignKey("exercise.id", name="fk_message_exercise"), nullable=False, index=True
    )
    person_id: Mapped[int] = mapped_column(
        ForeignKey("person.id", name="fk_message_person"), nullable=False
    )
    application_id: Mapped[int | None] = mapped_column(
        ForeignKey("application.id", name="fk_message_application")
    )
    kind: Mapped[str] = mapped_column(String(24), nullable=False)
    item: Mapped[str] = mapped_column(String(40), nullable=False)
    audience: Mapped[str] = mapped_column(String(16), nullable=False)
    occasion: Mapped[str] = mapped_column(String(160), nullable=False)
    state: Mapped[str] = mapped_column(String(16), nullable=False, default="waiting")
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    queued_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_now
    )
    due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_now)
    claimed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    why: Mapped[str] = mapped_column(String(24), nullable=False, default="")
    address: Mapped[str] = mapped_column(String(320), nullable=False, default="")
    subject: Mapped[str] = mapped_column(Text, nullable=False, default="")
    body: Mapped[str] = mapped_column(Text, nullable=False, default="")


class TimelineEntry(Base):
    """What an operator added to the timeline (segment AD7B, R8; `entries`):
    a milestone ``on_day``, else an announcement. ``audience`` is a key of
    `entries.AUDIENCES`, ``emailed`` how many emails were queued as it was
    posted. Never edited; taken down, its row stays."""

    __tablename__ = "timeline_entry"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    exercise_id: Mapped[int] = mapped_column(
        ForeignKey("exercise.id", name="fk_timeline_entry_exercise"), nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    on_day: Mapped[date | None] = mapped_column(Date)
    audience: Mapped[str] = mapped_column(String(16), nullable=False)
    emailed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    posted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    posted_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("person.id", name="fk_timeline_entry_posted_by")
    )
    taken_down_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    taken_down_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("person.id", name="fk_timeline_entry_taken_down_by")
    )


class AuditEvent(Base):
    """One audited change, in Review Robin's envelope (ruling 74): its type,
    who, on which exercise, and `detail`, validated against the event
    type's schema on write (`applydesk/audit.py`, rung 3)."""

    __tablename__ = "audit_event"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_now)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    actor_id: Mapped[int | None] = mapped_column(
        ForeignKey("person.id", name="fk_audit_event_actor")
    )
    exercise_id: Mapped[int | None] = mapped_column(
        ForeignKey("exercise.id", name="fk_audit_event_exercise"), index=True
    )
    detail: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)


class Visibility(Base):
    """An exercise's views saved on its Visibility page (segment AD2V,
    ruling 79): their revision, which a save names and is refused past.
    Until an exercise has this row, each gate's view is the items *Shown to
    evaluators* and each outcome's is empty (`visibility.of`)."""

    __tablename__ = "visibility"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    exercise_id: Mapped[int] = mapped_column(
        ForeignKey("exercise.id", name="fk_visibility_exercise"), nullable=False, unique=True
    )
    revision: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    saved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ViewItem(Base):
    """One item a view shows (segment AD2V): ``view`` is a gate's key, or
    ``<outcome key>:candidates`` / ``:evaluators``, or ``*``, the seed every
    gate's view reads until the views are first saved (the *Shown to
    evaluators* switch it replaced); ``item`` a dossier item's key (``q<n>``,
    ``d<n>``, ``<gate>.<result>``, ``<gate>.entry``, ``<outcome>.reason``)."""

    __tablename__ = "view_item"
    __table_args__ = (UniqueConstraint("exercise_id", "view", "item", name="uq_view_item"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    exercise_id: Mapped[int] = _exercise_fk("view_item")
    view: Mapped[str] = mapped_column(String(48), nullable=False)
    item: Mapped[str] = mapped_column(String(64), nullable=False)


class ViewMode(Base):
    """How an outcome's view follows the previous outcome's for the same
    audience (ruling 79): ``continue``, ``add`` or ``reset``. An outcome view
    with no row continues."""

    __tablename__ = "view_mode"
    __table_args__ = (UniqueConstraint("exercise_id", "view", name="uq_view_mode"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    exercise_id: Mapped[int] = _exercise_fk("view_mode")
    view: Mapped[str] = mapped_column(String(48), nullable=False)
    mode: Mapped[str] = mapped_column(
        String(8), nullable=False, default="continue", server_default="continue"
    )
