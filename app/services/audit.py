"""Audit event helpers.

`write_event` is the single emitter entrypoint; the typed
`audit.changes(...)` / `audit.snapshot(...)` / `audit.counts(...)`
/ `audit.set_changes(...)` payload constructors enforce the
canonical `detail` shape documented in
``spec/architecture.md`` "Audit-event detail schema".

Every emitted ``detail`` is validated against a per-event-type
schema in ``EVENT_SCHEMAS`` before the row is written. Under
``settings.audit_strict_mode`` (flipped on by ``tests/conftest.py``)
a shape violation raises ``AuditDetailValidationError``; in
production the violation logs a structured warning and the row
writes anyway — auditing is observability, and dropping audit
events because of a shape bug would hide the very mutations
we're auditing.
"""

from __future__ import annotations

import os
import warnings
from collections.abc import Generator, Mapping
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from typing import Any, cast

from pydantic import (
    BaseModel,
    ConfigDict,
    NonNegativeInt,
    ValidationError,
    field_validator,
)
from sqlalchemy import Select, select
from sqlalchemy.orm import Session

from app.config import settings
from app.db.models import AuditEvent, ReviewSession
from app.logging_config import get_logger

# Production's record of a detail that breaks its schema: the row writes
# through and this line reaches the host's JSON log (findings F2,
# 2026-10-22), which ``warnings.warn`` never did. The message names the
# event type and where the shape breaks, never a value.
_log = get_logger(__name__)


# --------------------------------------------------------------------------- #
# Payload envelopes
# --------------------------------------------------------------------------- #


class AuditPayload:
    """Marker base for the four canonical envelope dataclasses."""

    def to_dict(self) -> dict[str, Any]:  # pragma: no cover - overridden
        raise NotImplementedError


@dataclass(frozen=True)
class ChangesPayload(AuditPayload):
    """`{"changes": {field: [old, new]}}` for scalar-key updates."""

    pairs: dict[str, list[Any]]

    def to_dict(self) -> dict[str, Any]:
        return {"changes": {k: [_serialise(v[0]), _serialise(v[1])] for k, v in self.pairs.items()}}


@dataclass(frozen=True)
class SnapshotPayload(AuditPayload):
    """`{"snapshot": {col: value, ...}}` for full-state capture."""

    fields: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return {"snapshot": {k: _serialise(v) for k, v in self.fields.items()}}


@dataclass(frozen=True)
class CountsPayload(AuditPayload):
    """`{"counts": {label: int}}` for aggregate ops."""

    values: dict[str, int]

    def to_dict(self) -> dict[str, Any]:
        return {"counts": dict(self.values)}


@dataclass(frozen=True)
class SetChangesPayload(AuditPayload):
    """`{"set_changes": {"added": [...], "removed": [...], "updated": [...]}}`."""

    added: list[dict[str, Any]] = field(default_factory=list[dict[str, Any]])
    removed: list[dict[str, Any]] = field(default_factory=list[dict[str, Any]])
    updated: list[dict[str, Any]] = field(default_factory=list[dict[str, Any]])

    def to_dict(self) -> dict[str, Any]:
        return {
            "set_changes": {
                "added": list(self.added),
                "removed": list(self.removed),
                "updated": list(self.updated),
            }
        }


def changes(pairs: dict[str, list[Any]]) -> ChangesPayload:
    """Wrap a `{field: [old, new]}` dict in the canonical envelope."""
    return ChangesPayload(pairs=pairs)


def snapshot(fields: dict[str, Any]) -> SnapshotPayload:
    """Wrap a column-mirror dict in the canonical envelope."""
    return SnapshotPayload(fields=fields)


def counts(**values: int) -> CountsPayload:
    """Wrap keyword count values in the canonical envelope."""
    return CountsPayload(values=values)


def set_changes(
    *,
    added: list[dict[str, Any]] | None = None,
    removed: list[dict[str, Any]] | None = None,
    updated: list[dict[str, Any]] | None = None,
) -> SetChangesPayload:
    """Wrap an added/removed/updated triple in the canonical envelope."""
    return SetChangesPayload(
        added=list(added) if added else [],
        removed=list(removed) if removed else [],
        updated=list(updated) if updated else [],
    )


# --------------------------------------------------------------------------- #
# write_event
# --------------------------------------------------------------------------- #


_LEGACY_SENTINEL: Any = object()


def write_event(
    db: Session,
    *,
    event_type: str,
    summary: str,
    actor_user_id: int | None = None,
    session: ReviewSession | None | object = _LEGACY_SENTINEL,
    session_id: int | None = None,
    severity: str = "info",
    payload: AuditPayload | None = None,
    reason: str | None = None,
    refs: dict[str, int] | None = None,
    context: Mapping[str, str | int | bool] | None = None,
    detail: dict[str, Any] | None = None,
    correlation_id: str | None = None,
) -> AuditEvent:
    """Write an `AuditEvent` row.

    Two calling styles overlap during the Segment 11K migration window.

    Canonical (post-11K, every new emitter): pass `session=` (the row
    or `None`) plus exactly one `payload=` envelope and any combination
    of `reason=` / `refs=` / `context=`. The helper composes the
    canonical ``detail`` shape and derives the FK column + identity
    slots from `session`.

    Legacy (pre-migration): pass `session_id=` (or omit) and `detail=`
    directly; the helper writes the dict as-is. Emits a
    ``DeprecationWarning`` under pytest so unmigrated callsites surface
    in CI.
    """
    using_canonical = (
        session is not _LEGACY_SENTINEL
        or payload is not None
        or reason is not None
        or refs is not None
        or context is not None
    )
    if using_canonical and detail is not None:
        raise TypeError(
            "audit.write_event: pass either `detail=` (legacy) "
            "or `payload=` / `reason=` / `refs=` / `context=` "
            "(canonical), not both"
        )

    if using_canonical:
        context = _with_fired_by(event_type, context)
        canonical_session = (
            cast(ReviewSession | None, session) if session is not _LEGACY_SENTINEL else None
        )
        resolved_session_id, resolved_detail = _compose_canonical(
            session=canonical_session,
            payload=payload,
            reason=reason,
            refs=refs,
            context=context,
        )
        if canonical_session is None and session_id is not None:
            resolved_session_id = session_id
    else:
        if detail is not None and _is_test_env():
            warnings.warn(
                f"audit.write_event for {event_type!r} called via legacy "
                "detail= kwarg; migrate to payload= helpers per "
                'spec/architecture.md "Audit-event detail schema".',
                DeprecationWarning,
                stacklevel=2,
            )
        resolved_session_id = session_id
        resolved_detail = detail

    try:
        validate_detail(event_type, resolved_detail)
    except AuditDetailValidationError as exc:
        if _audit_strict_mode():
            raise
        _log.warning(
            "audit.write_event %s; writing the row anyway because "
            "settings.audit_strict_mode is False",
            exc.loggable,
            extra={"event": "audit.detail_schema_violation", "event_type": event_type},
        )

    event = AuditEvent(
        event_type=event_type,
        summary=summary,
        severity=severity,
        actor_user_id=actor_user_id,
        session_id=resolved_session_id,
        detail=resolved_detail,
        correlation_id=correlation_id,
    )
    db.add(event)
    db.flush()
    if event_type in _owner_reports().REPORTED:
        snapshot = resolved_detail.get("snapshot") if isinstance(resolved_detail, dict) else None
        _owner_reports().note(
            db,
            event_type=event_type,
            actor_user_id=actor_user_id,
            review_session=session if isinstance(session, ReviewSession) else None,
            snapshot=snapshot if isinstance(snapshot, dict) else None,
            target_user_id=(refs or {}).get("target_user_id"),
        )
    return event


def _owner_reports() -> Any:
    """``app.services.owner_reports``, imported late: it imports models
    and is imported by nothing this module needs (14C Item 4)."""
    from app.services import owner_reports

    return owner_reports


# --------------------------------------------------------------------------- #
# Internals
# --------------------------------------------------------------------------- #


#: Who fired a scheduled event (segment 14E): ``"clock"`` inside the
#: in-app clock's pass, unset on a page view or an operator's action.
_FIRED_BY: ContextVar[str | None] = ContextVar("audit_fired_by", default=None)


@contextmanager
def fired_by(source: str) -> Generator[None]:
    """Mark every event written inside the block as fired by
    ``source``: each one whose schema allows ``context`` carries
    ``context.fired_by``. The clock's pass runs inside
    ``fired_by("clock")``; an event written on a page view carries none.
    Not ``context.trigger``, which ``session.activated`` and
    ``session.scheduled_event_failed`` already use for which trigger
    ran."""
    token = _FIRED_BY.set(source)
    try:
        yield
    finally:
        _FIRED_BY.reset(token)


def _with_fired_by(
    event_type: str, context: Mapping[str, str | int | bool] | None
) -> Mapping[str, str | int | bool] | None:
    source = _FIRED_BY.get()
    schema = EVENT_SCHEMAS.get(event_type)
    if source is None or schema is None or "context" not in schema.allows:
        return context
    return {**(context or {}), "fired_by": source}


def _compose_canonical(
    *,
    session: ReviewSession | None,
    payload: AuditPayload | None,
    reason: str | None,
    refs: dict[str, int] | None,
    context: Mapping[str, str | int | bool] | None,
) -> tuple[int | None, dict[str, Any] | None]:
    body: dict[str, Any] = {}
    if session is not None:
        body["session_id"] = session.id
        body["session_code"] = session.code

    if payload is not None:
        body.update(payload.to_dict())
    if reason is not None:
        body["reason"] = reason
    if refs:
        body["refs"] = dict(refs)
    if context:
        body["context"] = dict(context)

    column_session_id = session.id if session is not None else None
    detail = body if body else None
    return column_session_id, detail


def _serialise(value: Any) -> Any:
    """Coerce datetimes / dates to ISO-8601 strings; pass everything else through."""
    if value is None:
        return None
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    return value


def _is_test_env() -> bool:
    return "PYTEST_CURRENT_TEST" in os.environ or "pytest" in os.environ.get("_", "")


# --------------------------------------------------------------------------- #
# Shape validation (Segment 11K PR 8)
# --------------------------------------------------------------------------- #


class AuditDetailValidationError(ValueError):
    """Raised when a written ``detail`` doesn't match the canonical
    envelope schema for its ``event_type``.

    Strict-mode-only by default — production lenient mode logs a
    structured warning and lets the write proceed (auditing is
    observability; dropping events would hide mutations).
    """

    def __init__(
        self,
        event_type: str,
        detail: dict[str, Any] | None,
        message: str,
        *,
        loggable: str | None = None,
    ) -> None:
        super().__init__(f"{event_type}: {message}")
        self.event_type = event_type
        self.detail = detail
        #: What the production log may carry: names the schema defines,
        #: never text derived from the payload (Codex on #3239).
        self.loggable = f"{event_type}: {loggable if loggable is not None else message}"


class _SetChangesShape(BaseModel):
    """Inner shape for the ``set_changes`` envelope."""

    model_config = ConfigDict(extra="forbid")
    added: list[dict[str, Any]] = []
    removed: list[dict[str, Any]] = []
    updated: list[dict[str, Any]] = []


class _CanonicalDetail(BaseModel):
    """Top-level structural shape of ``AuditEvent.detail``.

    ``extra="forbid"`` catches drift back into the pre-canonical
    idiosyncratic dicts (e.g. a top-level ``instrument_id`` would
    fail here — instrument IDs go in ``refs``). Each key carries
    its own value-shape validation; the per-event-type allowlist
    (``EVENT_SCHEMAS``) then narrows which keys may appear for a
    given emitter.
    """

    model_config = ConfigDict(extra="forbid")
    session_id: int | None = None
    session_code: str | None = None
    changes: dict[str, list[Any]] | None = None
    snapshot: dict[str, Any] | None = None
    # Non-negative, and ref keys end in ``_id``, as
    # ``spec/architecture.md`` "Audit-event detail schema" states
    # (findings F4, 2026-10-09).
    counts: dict[str, NonNegativeInt] | None = None
    set_changes: _SetChangesShape | None = None
    reason: str | None = None
    refs: dict[str, int] | None = None
    context: Mapping[str, str | int | bool] | None = None

    @field_validator("refs")
    @classmethod
    def _ref_keys_end_in_id(cls, value: dict[str, int] | None) -> dict[str, int] | None:
        if value is not None:
            bad = sorted(k for k in value if not k.endswith("_id"))
            if bad:
                raise ValueError(f"refs keys must end in _id: {bad}")
        return value


@dataclass(frozen=True)
class EventSchema:
    """Per-event-type allowlist of canonical detail keys.

    ``allows`` is the set of top-level keys that may appear in
    ``detail`` for this event type. Present keys must be a subset
    of ``allows``; not all allowed keys need to appear (e.g.
    ``instrument.closed`` allows ``context``, which the deadline path
    carries and the retired manual path never did).
    """

    allows: frozenset[str]


_IDENTITY: frozenset[str] = frozenset({"session_id", "session_code"})

# Registry of every event_type the codebase emits. Adding a new
# emitter requires adding its entry here so PR 8's validation gate
# can confirm the shape; ``test_every_event_type_has_a_schema``
# pins the registry to the actual emitters.
EVENT_SCHEMAS: dict[str, EventSchema] = {
    # PR 1 — session lifecycle
    "session.created": EventSchema(_IDENTITY | {"snapshot"}),
    "session.updated": EventSchema(_IDENTITY | {"changes"}),
    # ``context`` names a linked application's discard (segment 23J).
    "session.deleted": EventSchema(frozenset({"snapshot", "context"})),
    # Segment 23A: a session created from another application's rosters;
    # ``context`` carries the transfer and the sending application.
    "session.handoff_created": EventSchema(_IDENTITY | {"counts", "context"}),
    # ... and once its rosters have saved: the transfer is complete.
    "session.handoff_completed": EventSchema(_IDENTITY | {"counts", "context"}),
    "session.handoff_updated": EventSchema(_IDENTITY | {"counts", "context"}),
    "session.handoff_results_exported": EventSchema(_IDENTITY | {"counts", "context"}),
    # Segment 23E: a linked session made native by its operator.
    "session.unlinked": EventSchema(_IDENTITY | {"changes"}),
    "session.validated": EventSchema(_IDENTITY | {"counts"}),
    "session.invalidated": EventSchema(_IDENTITY | {"reason"}),
    "session.activated": EventSchema(_IDENTITY | {"counts", "context"}),
    "session.reverted_to_draft": EventSchema(_IDENTITY | {"counts"}),
    # The operator's Close session carries counts alone; End reached
    # (segment 14E) adds ``reason="deadline"`` and ``context.deadline``.
    "session.expired": EventSchema(_IDENTITY | {"counts", "reason", "context"}),
    # Segment 18G Part 1 — scheduled activation. The trigger emits
    # ``*_skipped`` on a one-shot precondition miss, ``*_retry`` on
    # a transient transition failure (up to 3 retries from audit-log
    # count), and ``*_failed_persistent`` on the 4th failure.
    # ``session.activated``'s existing ``context`` envelope grows a
    # ``trigger`` key (``operator`` / ``scheduled``); no schema change.
    # ``session.activation_scheduled`` fires when the operator sets /
    # changes / clears ``scheduled_activate_at`` via the Create / Edit
    # session forms (PR 1C).
    "session.scheduled_activation_skipped": EventSchema(_IDENTITY | {"reason", "context"}),
    "session.scheduled_activation_retry": EventSchema(_IDENTITY | {"reason", "context"}),
    "session.scheduled_activation_failed_persistent": EventSchema(
        _IDENTITY | {"reason", "context"}
    ),
    "session.activation_scheduled": EventSchema(_IDENTITY | {"changes"}),
    # Segment 18G Part 2 — auto-send invitations. Per-entry fire
    # tracking via ``context.offset_index`` + ``context.scheduled_at``
    # in both events; the fired event also carries
    # ``context.actual_fired_at`` so late-fires from observer lag are
    # observable. ``counts.sent`` (also in *_fired*) records how many
    # invitations were dispatched on the entry's fire.
    "session.scheduled_invites_skipped": EventSchema(_IDENTITY | {"reason", "context"}),
    "session.scheduled_invites_fired": EventSchema(_IDENTITY | {"counts", "context"}),
    # 14F rung 5b: an operator's Mark as done on a due invite prompt,
    # consumed on its anchor as a fired entry is (`due_actions`).
    "session.scheduled_invites_handled": EventSchema(_IDENTITY | {"context"}),
    # Segment 14G Item 1 — a due entry that raised: ``*_retry`` per
    # attempt, ``*_failed_persistent`` at activation's cap (consumed on
    # its anchor, `_fired`). Context as the entry's, plus the attempt.
    "session.scheduled_invites_retry": EventSchema(_IDENTITY | {"reason", "context"}),
    "session.scheduled_invites_failed_persistent": EventSchema(_IDENTITY | {"reason", "context"}),
    "session.scheduled_reminders_retry": EventSchema(_IDENTITY | {"reason", "context"}),
    "session.scheduled_reminders_failed_persistent": EventSchema(_IDENTITY | {"reason", "context"}),
    # Segment 18G PR 2B — dedicated edit event when the operator sets /
    # changes / clears the ``invite_offsets`` JSON list via the Create
    # / Edit Session forms. The general ``session.updated`` still
    # records the change in its diff envelope; this row makes it cheap
    # for the UI to surface "operator just changed the auto-send
    # schedule" captions / banners.
    "session.invite_schedule_updated": EventSchema(_IDENTITY | {"changes"}),
    # Segment 18G PR 3B — dedicated edit event for ``reminder_offsets``
    # changes (mirrors ``session.invite_schedule_updated``).
    "session.reminder_schedule_updated": EventSchema(_IDENTITY | {"changes"}),
    # Segment 18G Part 3 — auto-send reminders. Mirrors the Part 2
    # scheduled-invites family (per-offset fire tracking via
    # ``context.offset_index`` + ``context.scheduled_at`` + ``anchor_at``;
    # ``_fired`` also carries ``actual_fired_at`` for observer-lag
    # late-fires, and ``counts.sent`` for the batch size). Per-reviewer
    # dedup within a single offset's fire is layered on top via the
    # ``EmailOutbox.correlation_id`` row stamp (``reminder:{sid}:{rid}:{idx}``),
    # so a partial-failure re-pass doesn't double-send.
    "session.scheduled_reminders_skipped": EventSchema(_IDENTITY | {"reason", "context"}),
    "session.scheduled_reminders_fired": EventSchema(_IDENTITY | {"counts", "context"}),
    "session.scheduled_reminders_handled": EventSchema(_IDENTITY | {"context"}),
    # B20 (2026-10-02): a trigger that raised inside
    # ``observe_scheduled_events`` — rolled back and logged so the page
    # still renders. ``context.trigger`` names it (``invites`` /
    # ``activation`` / ``reminders``); ``reason`` carries the error.
    "session.scheduled_event_failed": EventSchema(_IDENTITY | {"reason", "context"}),
    # Segment 18A Part 3 — session archiving (draft ⇄ archived).
    "session.archived": EventSchema(_IDENTITY | {"changes"}),
    "session.unarchived": EventSchema(_IDENTITY | {"changes"}),
    # Segment 18C — operator-triggered selective purge.
    "session.responses_purged": EventSchema(_IDENTITY | {"counts"}),
    "session.rosters_purged": EventSchema(_IDENTITY | {"counts"}),
    "session.audit_log_purged": EventSchema(_IDENTITY | {"counts"}),
    # Segment 18A Part 2 — session tagging. The added / removed tag
    # string rides in ``context.tag``.
    "session.tag_added": EventSchema(_IDENTITY | {"context"}),
    "session.tag_removed": EventSchema(_IDENTITY | {"context"}),
    # Segment 18A Part 1 — session cloning. ``counts`` carries the
    # copied-entity tallies, ``refs.source_session_id`` the origin,
    # ``context.mode`` the clone mode (``all`` / ``config``).
    "session.cloned": EventSchema(_IDENTITY | {"counts", "refs", "context"}),
    # Findings P2 (2026-10-17) — the same clone, on the SOURCE session's
    # trail: ``refs.clone_session_id`` the copy, ``context.clone_code``
    # its code, ``context.mode`` the clone mode; the actor is the row's
    # ``actor_user_id``.
    "session.duplicated": EventSchema(_IDENTITY | {"refs", "context"}),
    # Segment 18P Group 2 — rehydrate a session from a complete extract
    # set. ``counts`` carries the reconstructed-entity tallies;
    # ``context.source_code`` / ``context.source_name`` name the origin
    # extract the new ``_REHYD`` session was rebuilt from.
    "session.rehydrated": EventSchema(_IDENTITY | {"counts", "context"}),
    # Workflow super-button (per spec/workflow_card.md). The
    # ``started`` event marks each Activate-session click; per-step
    # success continues to write the underlying ``session.validated``
    # / ``session.activated`` / ``assignments.generated`` events. The
    # ``failed`` event records which step failed (in
    # ``context.step``) and the operator-facing message
    # (``context.error_message``); see ``_workflow.py``.
    "session.workflow_run_started": EventSchema(_IDENTITY | {"context"}),
    "session.workflow_run_failed": EventSchema(_IDENTITY | {"context"}),
    # Per-instrument Open was removed (2026-10-01; accepting is
    # session-wide). Now emitted only by the deadline observer's heal,
    # ``reason="session_wide"``, when a live session still carries an
    # instrument the retired Close left shut.
    "instrument.opened": EventSchema(_IDENTITY | {"refs", "reason"}),
    "instrument.closed": EventSchema(_IDENTITY | {"refs", "reason", "context"}),
    # PR 2 — instruments
    "response_type.added": EventSchema(_IDENTITY | {"snapshot"}),
    "response_type.updated": EventSchema(_IDENTITY | {"changes", "refs", "context"}),
    "response_type.deleted": EventSchema(_IDENTITY | {"snapshot", "refs", "context"}),
    "instrument.created": EventSchema(_IDENTITY | {"snapshot", "refs", "context"}),
    "instrument.replicated": EventSchema(_IDENTITY | {"snapshot", "refs", "context"}),
    "instrument.deleted": EventSchema(_IDENTITY | {"snapshot", "refs"}),
    "instrument.display_field_added": EventSchema(_IDENTITY | {"snapshot", "refs"}),
    "instrument.display_field_updated": EventSchema(_IDENTITY | {"changes", "refs", "context"}),
    "instrument.display_field_deleted": EventSchema(_IDENTITY | {"snapshot", "refs", "context"}),
    "instrument.display_field_moved": EventSchema(_IDENTITY | {"refs", "context"}),
    "instrument.sort_fields_updated": EventSchema(_IDENTITY | {"changes", "refs"}),
    # Emitterless — ``pin_rule_set`` was deleted as a dead write path
    # with no route, template or test reaching it
    # (``guide/archive/findings_2026-09-13_spec_discrepancies.md`` NF-16). The key
    # stays registered because ``EVENT_SCHEMAS.keys()`` is what the
    # audit-log viewer offers as filter checkboxes and validates filter
    # input against (``views/_audit_log.py:163, 206``), so removing it
    # would make any historic row carrying this type unfilterable. Same
    # reasoning the retired ``instruments.no_rule_pinned`` validation
    # rule is kept for (``spec/validate_page.md``).
    "instrument.rule_pinned": EventSchema(_IDENTITY | {"changes", "refs"}),
    "instrument.group_boundary_updated": EventSchema(_IDENTITY | {"changes", "refs", "context"}),
    "instrument.column_widths_updated": EventSchema(_IDENTITY | {"changes", "refs"}),
    # Segment 19Y Item 1 — the instrument card's intro layout chip.
    "instrument.intro_layout_updated": EventSchema(_IDENTITY | {"changes", "refs"}),
    "instrument.response_layout_set": EventSchema(_IDENTITY | {"changes", "refs"}),
    "instrument.display_layout_set": EventSchema(_IDENTITY | {"changes", "refs"}),
    "instrument.linked_mode_set": EventSchema(_IDENTITY | {"changes", "refs"}),
    "instrument.branch_dropped": EventSchema(_IDENTITY | {"snapshot", "reason", "refs"}),
    "instrument.band2_state_updated": EventSchema(_IDENTITY | {"changes", "refs"}),
    "instrument.field_added": EventSchema(_IDENTITY | {"snapshot", "refs", "context"}),
    "instrument.field_updated": EventSchema(_IDENTITY | {"changes", "refs", "context"}),
    "instrument.field_deleted": EventSchema(_IDENTITY | {"snapshot", "refs", "context"}),
    "instrument.fields_reordered": EventSchema(_IDENTITY | {"changes", "refs"}),
    "instrument.display_fields_saved": EventSchema(_IDENTITY | {"set_changes", "refs"}),
    "instrument.response_fields_saved": EventSchema(_IDENTITY | {"set_changes", "refs"}),
    "instrument.described": EventSchema(_IDENTITY | {"changes", "refs"}),
    "instrument.short_label_updated": EventSchema(_IDENTITY | {"changes", "refs"}),
    # Segment 23F rung 7b: a linked application's re-send renames its
    # instrument (the gate's name).
    "instrument.renamed": EventSchema(_IDENTITY | {"changes", "refs"}),
    # Segment 20J: which Band 1 links are set now changes what Generate makes.
    "instrument.band1_links_set": EventSchema(_IDENTITY | {"changes", "refs"}),
    # ``instruments.bulk_accepting_responses`` +
    # ``instruments.bulk_visibility_when_closed`` retired in 18R Item 3
    # with their emitters (bulk_set_accepting / bulk_set_visibility).
    # Segment 18M PR 1 — instrument reorder + per-instrument page break.
    "instruments.reordered": EventSchema(_IDENTITY | {"changes"}),
    "instrument.page_break_set": EventSchema(_IDENTITY | {"changes", "refs"}),
    "instrument.page_break_cleared": EventSchema(_IDENTITY | {"changes", "refs"}),
    # PR 3 — invitations
    "invitations.generated": EventSchema(_IDENTITY | {"set_changes"}),
    "invitation.regenerated": EventSchema(_IDENTITY | {"refs"}),
    "invitations.regenerated": EventSchema(_IDENTITY | {"set_changes"}),
    "invitation.sent": EventSchema(_IDENTITY | {"refs", "context"}),
    # Segment 14G Item 1 — the scheduled pass queues an invitation email
    # without stamping the invitation sent (findings N10).
    "invitation.queued": EventSchema(_IDENTITY | {"refs", "context"}),
    # Segment 20S rung 4 — the drill-in's Resend invitation.
    "invitation.resent": EventSchema(_IDENTITY | {"refs"}),
    # 14F rung 2 — the dispatcher's stamps on an outbox row it sent or
    # failed to send (``app/services/email_dispatch.py``).
    "email.sent": EventSchema(_IDENTITY | {"refs", "context"}),
    "email.send_failed": EventSchema(_IDENTITY | {"reason", "refs", "context"}),
    # 14F rung 2b — Send a test to me, from the email composer.
    "email.test_sent": EventSchema(_IDENTITY | {"reason", "context"}),
    # G4 (2026-10-02) — the responses-received confirmation queued on a
    # reviewer's successful submit; stays ``queued`` until a transport
    # exists (work in progress awaiting Azure).
    "responses_received.queued": EventSchema(_IDENTITY | {"refs", "context"}),
    "invitation.opened": EventSchema(_IDENTITY | {"refs"}),
    # Findings M1: a per-row send the transport refused, its stamps put back.
    "invitation.send_reverted": EventSchema(_IDENTITY | {"changes", "refs"}),
    # 14F rung 3d: a reviewer's arrival on their review, by any link.
    "reviewer.opened": EventSchema(_IDENTITY | {"refs"}),
    "reminders.sent": EventSchema(_IDENTITY | {"set_changes", "context"}),
    # PR 4 — responses
    "responses.saved": EventSchema(_IDENTITY | {"counts", "refs"}),
    "responses.submitted": EventSchema(_IDENTITY | {"counts", "refs"}),
    "responses.recalled": EventSchema(_IDENTITY | {"counts", "refs"}),
    "responses.cleared": EventSchema(_IDENTITY | {"counts", "refs"}),
    "responses.deleted_all": EventSchema(_IDENTITY | {"counts"}),
    # PR 5 — assignments
    "assignments.generated": EventSchema(_IDENTITY | {"counts", "context", "refs"}),
    # Emitterless — the unreached delete-all route and its service
    # retired (findings B7, 2026-10-03). Kept registered so historic
    # rows stay filterable, as ``instrument.rule_pinned`` is.
    "assignments.deleted_all": EventSchema(_IDENTITY | {"counts", "refs"}),
    "assignments.instrument_self_reviews_active_set": EventSchema(
        _IDENTITY | {"counts", "context", "refs"}
    ),
    # Findings B7: a self-review recompute that moved ``include`` on a
    # reclassified row (``recompute_self_review_classification``).
    "assignments.include_reconciled": EventSchema(_IDENTITY | {"counts"}),
    "assignments.bulk_include_set": EventSchema(_IDENTITY | {"counts", "context"}),
    # Wave 5 PR 5.1 — RuleSet library tier retired. The schemas for
    # ``rule_set.created`` / ``.updated`` / ``.deleted`` and the
    # cross-tier ``session_rule_sets.materialised_from_library`` /
    # ``.saved_to_library`` / ``.added_from_library`` events no
    # longer accept new writes. Historical audit_events rows with
    # those event_type strings remain readable — strict-mode
    # validation only fires on write. Segment 18J Wave 2 PR iii-b3
    # similarly retired the parallel RTD library family
    # (operator_response_type_definitions table + its UI).
    # Wave 5 PR 5.2 — RuleSet seeding retired, so
    # ``session_rule_sets.materialised_from_seed`` is no longer
    # emitted. Historical rows with this event_type remain
    # readable; strict-mode validation only fires on write.
    # Session-tier RuleSet mutations from Band 1's inline editor.
    # ``session_rule_set.*`` (singular) is the per-row family that
    # stays — Band 1 writes through to ``session_rule_sets.rules_json``.
    "session_rule_set.created": EventSchema(_IDENTITY | {"snapshot", "refs", "context"}),
    "session_rule_set.updated": EventSchema(_IDENTITY | {"changes", "refs", "context"}),
    "session_rule_set.deleted": EventSchema(_IDENTITY | {"snapshot", "refs"}),
    "session_rule_set.exclude_self_reviews_set": EventSchema(_IDENTITY | {"changes", "refs"}),
    # PR 7 — settings
    "reviewers.imported": EventSchema(_IDENTITY | {"counts", "context"}),
    "reviewees.imported": EventSchema(_IDENTITY | {"counts", "context"}),
    "relationships.imported": EventSchema(_IDENTITY | {"counts", "context"}),
    "relationships.migrated_from_assignment_context": EventSchema(_IDENTITY | {"counts"}),
    "reviewers.deleted_all": EventSchema(_IDENTITY | {"counts"}),
    "reviewees.deleted_all": EventSchema(_IDENTITY | {"counts"}),
    # Segment 20F — an unchanged reviewer save that re-ran the symmetric
    # sync and changed reviewee rows (``reviewers.update_reviewer``).
    "reviewees.mirror_repaired": EventSchema(_IDENTITY | {"counts", "refs"}),
    "relationships.deleted_all": EventSchema(_IDENTITY | {"counts", "context"}),
    # Segment 15F PR 1 — per-row reviewer authoring + bulk status flips.
    # ``app/services/reviewers.py`` is the sole emitter; the inline-edit
    # form path always emits ``reviewer.updated`` (decision 13) while
    # the card's bulk buttons emit the two distinct
    # ``reviewer.bulk_inactivated`` / ``.bulk_reactivated`` events
    # (decision 12).
    "reviewer.created": EventSchema(_IDENTITY | {"snapshot"}),
    "reviewer.updated": EventSchema(_IDENTITY | {"changes", "refs"}),
    # Segment 20S: a reviewer's own End, set or removed on the drill-in.
    "reviewer.end_extended": EventSchema(_IDENTITY | {"changes", "refs"}),
    "reviewer.end_cleared": EventSchema(_IDENTITY | {"snapshot", "refs"}),
    "reviewer.closed_early": EventSchema(_IDENTITY | {"snapshot", "refs"}),
    "reviewer.reopened": EventSchema(_IDENTITY | {"snapshot", "refs", "reason"}),
    # Segment 20T: a bulk action's batch event, heading the per-reviewer ones.
    "reviewers.end_extended": EventSchema(_IDENTITY | {"counts", "context"}),
    "reviewers.end_cleared": EventSchema(_IDENTITY | {"counts", "context"}),
    "reviewers.closed_early": EventSchema(_IDENTITY | {"counts", "context"}),
    "reviewers.reopened": EventSchema(_IDENTITY | {"counts", "context"}),
    "reviewer.bulk_inactivated": EventSchema(_IDENTITY | {"snapshot"}),
    "reviewer.bulk_reactivated": EventSchema(_IDENTITY | {"snapshot"}),
    # Segment 15F PR 4 — per-row reviewee authoring + bulk status
    # flips. ``app/services/reviewees.py`` is the sole emitter.
    "reviewee.created": EventSchema(_IDENTITY | {"snapshot"}),
    "reviewee.updated": EventSchema(_IDENTITY | {"changes", "refs", "context"}),
    "reviewee.bulk_inactivated": EventSchema(_IDENTITY | {"snapshot"}),
    "reviewee.bulk_reactivated": EventSchema(_IDENTITY | {"snapshot"}),
    # Reviewee taps Acknowledge on /results to confirm they've seen
    # the responses written about them. Snapshot carries the
    # reviewee_id + acknowledged_at timestamp. Idempotent on the
    # service side (already-acknowledged is a no-op).
    "reviewee.results_acknowledged": EventSchema(_IDENTITY | {"snapshot"}),
    # Segment 15F PR 5 — per-row relationship authoring + bulk
    # status flips. ``app/services/relationships.py`` emits.
    "relationship.created": EventSchema(_IDENTITY | {"snapshot", "context"}),
    "relationship.updated": EventSchema(_IDENTITY | {"changes", "refs", "context"}),
    "relationship.bulk_inactivated": EventSchema(_IDENTITY | {"snapshot", "context"}),
    "relationship.bulk_reactivated": EventSchema(_IDENTITY | {"snapshot", "context"}),
    # Participant-model Phase 1 — event-schema allowlist entries
    # for the post-MVP arc. Registered here ahead of any emitter
    # (so adding the emitter in a later slice is a one-line code
    # change, not a schema decision). Mirrors the
    # ``reviewer.*`` / ``reviewers.*`` family naming for the
    # observer roster; the ``session.*`` and ``results.*``
    # additions are participant-model-specific. See
    # ``guide/archive/participant_model_upgrade.md`` §3.5.
    "observer.created": EventSchema(_IDENTITY | {"snapshot"}),
    "observer.updated": EventSchema(_IDENTITY | {"changes", "refs"}),
    "observer.cohort_rule_assigned": EventSchema(_IDENTITY | {"snapshot", "refs"}),
    "observer.bulk_inactivated": EventSchema(_IDENTITY | {"snapshot"}),
    "observer.bulk_reactivated": EventSchema(_IDENTITY | {"snapshot"}),
    "observers.imported": EventSchema(_IDENTITY | {"counts", "context"}),
    # Segment 20I Item 1 — the Upload card's recheck of a roster's
    # unmatched addresses: per-row counts, and why any went unchecked.
    "reviewers.directory_rechecked": EventSchema(_IDENTITY | {"counts", "context"}),
    "reviewees.directory_rechecked": EventSchema(_IDENTITY | {"counts", "context"}),
    "observers.directory_rechecked": EventSchema(_IDENTITY | {"counts", "context"}),
    "observers.deleted_all": EventSchema(_IDENTITY | {"counts"}),
    # Segment 19I Item 2 — the selection-driven delete on the four
    # roster Setup pages. Singular noun, matching the per-row
    # ``*.bulk_inactivated`` family rather than the roster-wide
    # ``*s.deleted_all``. ``counts`` rather than ``snapshot``: the
    # deleted ids point at nothing once the commit lands, so the
    # auditable facts are how many rows went and what went with them
    # (assignments and responses, counted for *these* rows).
    "reviewer.bulk_deleted": EventSchema(_IDENTITY | {"counts"}),
    "reviewee.bulk_deleted": EventSchema(_IDENTITY | {"counts", "context"}),
    "observer.bulk_deleted": EventSchema(_IDENTITY | {"counts"}),
    "relationship.bulk_deleted": EventSchema(_IDENTITY | {"counts", "context"}),
    "instrument.view_policy_set": EventSchema(_IDENTITY | {"changes", "refs"}),
    "session.schedule_set": EventSchema(_IDENTITY | {"changes"}),
    "session.feature_toggled": EventSchema(_IDENTITY | {"changes", "reason"}),
    # Participant-model S12 — operator-explicit release-window
    # buttons. ``session.responses_released`` fires when the operator
    # pressed "Release responses now" (carries the stamped
    # ``responses_release_at`` and a flag if a prior
    # ``responses_release_until`` was cleared). ``session.responses_release_stopped``
    # fires when the operator pressed "Stop release" (carries the
    # stamped ``responses_release_until``). Both ride the snapshot
    # envelope so the actual values are visible in the audit log
    # without a separate diff. Buttons + emitters land with the
    # Operations-row release controls (W14 follow-on).
    "session.responses_released": EventSchema(_IDENTITY | {"snapshot"}),
    # Segment 14E — the release window's start and end, stamped once per
    # crossing (``context.release_at`` / ``context.release_until`` names
    # the moment), and the deadline reached, once per crossing, with
    # ``counts.submitted`` of ``counts.assigned`` reviewers at that moment.
    # Each carries ``context.fired_by`` when the clock wrote it.
    "session.release_window_opened": EventSchema(_IDENTITY | {"context"}),
    "session.release_window_ended": EventSchema(_IDENTITY | {"context"}),
    "session.deadline_reached": EventSchema(_IDENTITY | {"counts", "context"}),
    "session.responses_release_stopped": EventSchema(_IDENTITY | {"snapshot"}),
    "results.released": EventSchema(_IDENTITY | {"snapshot"}),
    "results.acknowledged": EventSchema(_IDENTITY | {"snapshot", "refs"}),
    "operator_email_settings.updated": EventSchema(frozenset({"changes"})),
    "operator_email_settings.cleared": EventSchema(frozenset()),
    # Segment 18B PR 2 — per-operator default display timezone.
    # ``app/services/operator_settings.py`` emits.
    "operator.display_timezone_set": EventSchema(frozenset({"changes"})),
    # 14C Item 2 — the Email settings card's three toggles.
    "operator.email_preference_set": EventSchema(frozenset({"changes"})),
    # 14C Item 4 — a report email to another owner, sent or refused
    # (``reason`` is the refusal's kind). ``app/services/owner_reports.py``.
    "report.sent": EventSchema(_IDENTITY | {"counts", "context"}),
    "report.send_failed": EventSchema(_IDENTITY | {"counts", "reason", "context"}),
    # Segment 18B PR 3 — per-session display-timezone override.
    # ``app/services/sessions.py`` emits.
    "session.display_timezone_set": EventSchema(_IDENTITY | {"changes"}),
    # participant info Item 1 — what reviewers see of their own entry.
    "session.reviewer_self_fields_set": EventSchema(_IDENTITY | {"changes"}),
    # participant info Item 4 — what reviewees see of their own entry.
    "session.reviewee_self_fields_set": EventSchema(_IDENTITY | {"changes"}),
    # participant info Item 5 — what observers see of their own entry.
    "session.observer_self_fields_set": EventSchema(_IDENTITY | {"changes"}),
    # Segment 15A Slice 1 — per-session friendly-label resolver mutations.
    "session_field_label.set": EventSchema(_IDENTITY | {"changes", "context"}),
    "session_field_label.cleared": EventSchema(_IDENTITY | {"snapshot", "context"}),
    "email_template.updated": EventSchema(_IDENTITY | {"changes", "context"}),
    "email_template.reset": EventSchema(_IDENTITY | {"changes", "context"}),
    # Segment 12A-1 — Extract Data card downloads (read-only).
    "session.settings_extracted": EventSchema(_IDENTITY | {"counts"}),
    "session.reviewers_extracted": EventSchema(_IDENTITY | {"counts"}),
    "session.reviewees_extracted": EventSchema(_IDENTITY | {"counts"}),
    "session.responses_extracted": EventSchema(_IDENTITY | {"counts"}),
    # Segment 12A-3 PR 1 — Relationships export.
    "session.relationships_extracted": EventSchema(_IDENTITY | {"counts"}),
    # Observers extract — sibling of the per-entity CSV exports.
    "session.observers_extracted": EventSchema(_IDENTITY | {"counts"}),
    # Participant tokens extract — operator-side deanonymization
    # key. Same counts envelope as the per-entity extracts; the
    # body row count covers reviewers + reviewees combined.
    "session.participant_tokens_extracted": EventSchema(_IDENTITY | {"counts"}),
    # Segment 12A-3 PR 3 — Settings importer.
    "session.settings_imported": EventSchema(_IDENTITY | {"counts"}),
    # Segment 12B PR 1 — Audit-events export.
    "session.audit_log_extracted": EventSchema(_IDENTITY | {"counts", "context"}),
    # Segment 18D PR E1 — Zip-all bundle export. Split 2026-05-29
    # into setup-only (Session Home card) and responses-only
    # (Extract data Operations tab) when response-data extraction
    # moved off Session Home (per ``guide/archive/extract_data.md``). The
    # original ``session.bundle_extracted`` event type retires —
    # nothing in the live code paths emits it anymore.
    "session.setup_bundle_extracted": EventSchema(_IDENTITY | {"counts"}),
    # D28 (2026-10-03): the bundle passes each lens card through,
    # so ``context`` carries the metadata cards' self-review pools.
    "session.responses_bundle_extracted": EventSchema(_IDENTITY | {"counts", "context"}),
    "session.by_instrument_bundle_extracted": EventSchema(_IDENTITY | {"counts"}),
    # The Data shaper card's Zip all (findings D13, 2026-10-03).
    "session.data_shapes_bundle_extracted": EventSchema(_IDENTITY | {"counts"}),
    # Extract data tab — Data shaper card saved-shape
    # lifecycle. Per the wiring decisions in
    # ``spec/extract_data.md`` "Audit events":
    # ``snapshot`` mirrors the shape row's columns
    # (axis / instrument_id / response_field_id / name /
    # column_chip_slots) so the audit log can reconstruct
    # what existed pre-edit / pre-delete; ``refs.shape_id``
    # carries the row id. ``data_shape_extracted`` carries
    # ``counts.rows`` for the body row count.
    "session.data_shape_saved": EventSchema(_IDENTITY | {"snapshot", "refs"}),
    "session.data_shape_deleted": EventSchema(_IDENTITY | {"snapshot", "refs"}),
    "session.data_shape_extracted": EventSchema(_IDENTITY | {"counts", "refs", "context"}),
    # Extract data tab — Reviewer / Reviewee response metadata
    # cards. ``counts.rows`` carries the body row count
    # (header excluded); ``counts.instruments`` carries the chip
    # selection size (0 when no instruments were selected).
    # ``context.self_review_handling`` records the operator's
    # Self-review handling chip state (``include_self`` /
    # ``exclude_self`` / ``both``) per ``guide/archive/extract_data.md``
    # § *Self-review handling*. PR A wired the slot 2026-05-30.
    "session.reviewer_metadata_extracted": EventSchema(_IDENTITY | {"counts", "context"}),
    "session.reviewee_metadata_extracted": EventSchema(_IDENTITY | {"counts", "context"}),
    # Segment 16A PR 6 — workspace user-role management.
    # Workspace-scoped (no session identity); the actor is on the
    # audit row's ``actor_user_id`` slot, the target user goes
    # through ``refs.target_user_id``.
    "workspace.user_invited": EventSchema(frozenset({"snapshot", "refs"})),
    # Findings P5: a sign-in whose email finds no row but whose Entra
    # object id does moves that row to the new email. No actor — the
    # sign-in did it — and ``changes.email`` carries old -> new.
    "workspace.user_email_changed": EventSchema(frozenset({"changes", "refs"})),
    # Findings P5: the new email was held by a row never signed in to
    # (an invite), folded into the principal-id row. ``changes`` carries
    # the email and any flag the fold raised; ``refs`` names both rows
    # (``absorbed_user_id`` is deleted); ``context.memberships_moved``.
    "workspace.user_absorbed": EventSchema(frozenset({"changes", "refs", "context"})),
    # Findings P5: a sign-in recorded its principal id on the invited
    # row its email matched; that identity decides the row from then on.
    "workspace.user_principal_recorded": EventSchema(frozenset({"changes", "refs"})),
    "workspace.operator_admitted": EventSchema(frozenset({"changes", "refs"})),
    "workspace.operator_revoked": EventSchema(frozenset({"changes", "refs"})),
    "workspace.user_removed": EventSchema(frozenset({"snapshot", "refs"})),
    "workspace.user_detached_from_all_sessions": EventSchema(
        frozenset({"counts", "refs", "context"})
    ),
    "sys_admin.role_promoted": EventSchema(frozenset({"changes", "refs"})),
    "sys_admin.role_demoted": EventSchema(frozenset({"changes", "refs"})),
    # Segment 20D — a system admin set or cleared an operator's Unit.
    "workspace.user_unit_set": EventSchema(frozenset({"changes", "refs"})),
    # Segment 16B PR 2 — per-session owner management.
    # Session-scoped; carries ``refs.target_user_id`` for the
    # added / removed owner.
    "session.owner_added": EventSchema(_IDENTITY | {"snapshot", "refs"}),
    "session.owner_removed": EventSchema(_IDENTITY | {"snapshot", "refs"}),
}


def validate_detail(event_type: str, detail: dict[str, Any] | None) -> None:
    """Raise ``AuditDetailValidationError`` if ``detail`` doesn't
    conform to the canonical schema for ``event_type``.

    ``detail = None`` (legitimately empty events) always passes.
    """
    if detail is None:
        return
    try:
        _CanonicalDetail.model_validate(detail)
    except ValidationError as exc:
        # The production log gets the top-level slot and the error type
        # only: a deeper ``loc`` can be a dict key, and a validator's
        # ``msg`` can quote the payload, either of which may be a
        # participant's email (findings F2's cold read; Codex on #3239).
        problems = [
            (".".join(str(part) for part in error["loc"]), error["msg"])
            for error in exc.errors(include_input=False)
        ]
        loggable = sorted(
            {
                (str(error["loc"][0]) if error["loc"] else "", error["type"])
                for error in exc.errors()
            }
        )
        raise AuditDetailValidationError(
            event_type, detail, f"shape: {problems!r}", loggable=f"shape: {loggable!r}"
        ) from exc

    schema = EVENT_SCHEMAS.get(event_type)
    if schema is None:
        raise AuditDetailValidationError(
            event_type,
            detail,
            f"event_type {event_type!r} is not registered in "
            f"EVENT_SCHEMAS in app/services/audit.py",
        )

    extra = set(detail.keys()) - schema.allows
    if extra:
        raise AuditDetailValidationError(
            event_type,
            detail,
            f"keys {sorted(extra)!r} are not allowed for event_type "
            f"{event_type!r}; allowed keys are {sorted(schema.allows)!r}",
        )


def _audit_strict_mode() -> bool:
    """True when shape violations should fail-loud.

    Tests flip the settings flag via ``tests/conftest.py`` so CI
    catches drift before deploy. Production stays lenient.
    """
    return bool(settings.audit_strict_mode)


# --------------------------------------------------------------------------- #
# Reader — Segment 16C PR 1 (per-session in-app audit log viewer)
#          + PR 2 (filter strip + filtered CSV download)
# --------------------------------------------------------------------------- #


@dataclass(frozen=True)
class AuditLogRow:
    """One row of the in-app audit log table.

    Mirrors the CSV exporter's 8-column projection
    (``app/services/extracts/audit_events_extract.py``) plus the
    primary key so the viewer can cursor on ``id DESC`` (newer
    first).
    """

    id: int
    event_type: str
    severity: str
    summary: str
    actor_email: str | None
    correlation_id: str | None
    created_at: datetime
    detail: dict[str, Any] | None


@dataclass(frozen=True)
class AuditFilters:
    """Filter set for the per-session audit log viewer (16C PR 2).

    Each slot is independent; empty / unset slots are no-ops.
    Multiple slots compose with AND. Empty-list semantics:
    ``event_types=[]`` and ``severities=[]`` both mean "no filter on
    this dimension" (matches the URL-param contract where an absent
    param leaves the dimension wide open). To match nothing, drop
    the dimension from the URL entirely — the viewer doesn't model
    "select zero options" because that's never useful.
    """

    event_types: tuple[str, ...] = ()
    severities: tuple[str, ...] = ()
    actor_email: str | None = None
    created_from: date | None = None
    created_to: date | None = None
    date_zone: str = "UTC"
    """The IANA zone whose midnights bound ``created_from`` /
    ``created_to``: the zone the viewer shows times in. Not a filter of
    its own, so it does not make ``is_active``."""

    @property
    def is_active(self) -> bool:
        return bool(
            self.event_types
            or self.severities
            or self.actor_email
            or self.created_from
            or self.created_to
        )

    def as_audit_context(self) -> dict[str, str | int | bool]:
        """Serialise the active filter for the
        ``session.audit_log_extracted`` audit event's ``context``
        slot.

        Canonical ``context`` values are scalars only
        (``dict[str, str | int | bool]``) per the Segment 11K
        envelope spec. Multi-value slots (event_types,
        severities) flatten to comma-joined strings so they fit
        the scalar contract; round-trip back to lists at read
        time via ``.split(",")``. Inactive slots collapse out so
        the audit row stays compact.
        """
        out: dict[str, str | int | bool] = {}
        if self.event_types:
            out["event_types"] = ",".join(self.event_types)
        if self.severities:
            out["severities"] = ",".join(self.severities)
        if self.actor_email:
            out["actor_email"] = self.actor_email
        if self.created_from:
            out["created_from"] = self.created_from.isoformat()
        if self.created_to:
            out["created_to"] = self.created_to.isoformat()
        if (self.created_from or self.created_to) and self.date_zone != "UTC":
            out["date_zone"] = self.date_zone
        return out


def _apply_filters[S: Select[*tuple[Any, ...]]](
    stmt: S, filters: AuditFilters | None, user_table: Any
) -> S:
    """Compose ``filters`` into ``stmt`` (a SELECT against
    ``AuditEvent`` + ``users.email`` via LEFT JOIN). Returns the
    augmented statement."""
    if filters is None or not filters.is_active:
        return stmt
    if filters.event_types:
        stmt = stmt.where(AuditEvent.event_type.in_(filters.event_types))
    if filters.severities:
        stmt = stmt.where(AuditEvent.severity.in_(filters.severities))
    if filters.actor_email:
        # Case-insensitive exact match — operators pick from a
        # typeahead populated with this session's distinct actor
        # emails, so substring search isn't useful here.
        # not-identity: narrowing an audit log the caller is already
        # authorized to read. Unlike the identity fold this one does not
        # strip, because the value comes from the typeahead verbatim.
        from sqlalchemy import func as _func

        stmt = stmt.where(_func.lower(user_table.email) == filters.actor_email.lower())
    if filters.created_from or filters.created_to:
        from datetime import datetime as _dt
        from datetime import time as _time
        from datetime import timedelta as _td

        from app.services.date_formatting import resolve_zone

        zone = resolve_zone(filters.date_zone)

        def _midnight(day: date) -> _dt | None:
            # The day's midnight in the viewer's zone, as a UTC instant;
            # ``None`` when that falls outside ``datetime``'s range, which
            # only a day at the calendar's edge does, and then the bound
            # excludes nothing (findings O3).
            try:
                return _dt.combine(day, _time.min, tzinfo=zone).astimezone(UTC)
            except OverflowError:
                return None

        if filters.created_from:
            start = _midnight(filters.created_from)
            if start is not None:
                stmt = stmt.where(AuditEvent.created_at >= start)
        if filters.created_to and filters.created_to < date.max:
            # Inclusive upper bound: include the whole "to" day. The
            # calendar's last day has no day after it, and bounds nothing.
            end = _midnight(filters.created_to + _td(days=1))
            if end is not None:
                stmt = stmt.where(AuditEvent.created_at < end)
    return stmt


def count_events_for_session(
    db: Session,
    review_session: ReviewSession,
    *,
    filters: AuditFilters | None = None,
) -> int:
    """How many ``audit_events`` rows this session has under
    ``filters`` — the same set :func:`list_events_for_session`
    would page through, and the same set the CSV exporter writes.

    Lives here because :func:`_apply_filters` is private to this
    module and composing a statement against it is this module's
    business. The audit-log CSV route built this count inline and
    reached across for the private helper until `NF-25`.

    The LEFT JOIN on ``users`` exists only so an actor-email
    filter has a column to match; it is skipped when no actor
    filter is active, because a count does not otherwise need it.
    """
    from sqlalchemy import func as _func

    from app.db.models import User as _User

    stmt = (
        select(_func.count())
        .select_from(AuditEvent)
        .where(AuditEvent.session_id == review_session.id)
    )
    if filters is not None and filters.actor_email:
        stmt = stmt.outerjoin(_User, _User.id == AuditEvent.actor_user_id)
    stmt = _apply_filters(stmt, filters, _User)
    return db.execute(stmt).scalar_one()


def record_audit_log_extract(
    db: Session,
    review_session: ReviewSession,
    *,
    actor_user_id: int,
    filters: AuditFilters,
) -> int:
    """Write the ``session.audit_log_extracted`` event for an audit-log
    CSV download and return the row count it records (findings O5).

    The file is read after the caller commits, so it holds this event
    whenever the filter keeps it. The event is written first and the
    count taken with it in place, so the recorded count is the file's;
    the patched detail is validated again, as ``write_event`` validated
    the first one.
    """

    def _summary(rows: int) -> str:
        return (
            f"Extracted Audit log CSV for session {review_session.code} "
            f"({rows} rows{', filtered' if filters.is_active else ''})"
        )

    prior = count_events_for_session(db, review_session, filters=filters)
    event = write_event(
        db,
        event_type="session.audit_log_extracted",
        summary=_summary(prior),
        actor_user_id=actor_user_id,
        session=review_session,
        payload=counts(rows=prior),
        context=filters.as_audit_context() or None,
    )
    rows = count_events_for_session(db, review_session, filters=filters)
    if rows != prior:
        # The filter keeps this event: count it in its own row. The
        # detail is reassigned whole so the JSON column sees the change.
        detail = {**(event.detail or {}), **counts(rows=rows).to_dict()}
        try:
            validate_detail(event.event_type, detail)
        except AuditDetailValidationError as exc:
            if _audit_strict_mode():
                raise
            _log.warning(
                "audit.record_audit_log_extract %s; writing the row "
                "anyway because settings.audit_strict_mode is False",
                exc.loggable,
                extra={
                    "event": "audit.detail_schema_violation",
                    "event_type": event.event_type,
                },
            )
        event.summary = _summary(rows)
        event.detail = detail
    return rows


def list_events_for_session(
    db: Session,
    review_session: ReviewSession,
    *,
    cursor: int | None = None,
    limit: int = 50,
    filters: AuditFilters | None = None,
) -> list[AuditLogRow]:
    """Read up to ``limit`` ``audit_events`` rows for this session,
    newest first, with keyset pagination on ``id DESC``.

    The CSV exporter (``serialize_audit_events``) walks the table
    chronologically (``created_at ASC, id ASC``) because spreadsheet
    readers want oldest-first. The in-app viewer flips the order —
    the operator's first question is usually "what changed last?"
    Pagination cursors are the last visible row's ``id``; the next
    page asks for ``id < cursor``.

    The reader reuses the CSV exporter's LEFT-JOIN-``users``
    plumbing to surface the actor's email alongside each row.
    """
    from app.db.models import User as _User

    stmt = (
        select(AuditEvent, _User.email)
        .outerjoin(_User, _User.id == AuditEvent.actor_user_id)
        .where(AuditEvent.session_id == review_session.id)
    )
    stmt = _apply_filters(stmt, filters, _User)
    if cursor is not None:
        stmt = stmt.where(AuditEvent.id < cursor)
    stmt = stmt.order_by(AuditEvent.id.desc()).limit(limit)
    return [
        AuditLogRow(
            id=event.id,
            event_type=event.event_type,
            severity=event.severity,
            summary=event.summary or "",
            actor_email=actor_email,
            correlation_id=event.correlation_id,
            created_at=event.created_at,
            detail=event.detail,
        )
        for event, actor_email in db.execute(stmt).all()
    ]


def list_distinct_actor_emails(db: Session, review_session: ReviewSession) -> list[str]:
    """Distinct actor emails on this session's audit events, sorted.

    Drives the actor-email typeahead `<datalist>` on the filter
    strip. System-emitted events (no actor) collapse out of the
    result; the operator can't usefully filter on "no actor"
    anyway."""
    from app.db.models import User as _User

    stmt = (
        select(_User.email)
        .join(AuditEvent, AuditEvent.actor_user_id == _User.id)
        .where(AuditEvent.session_id == review_session.id)
        .where(_User.email.is_not(None))
        .distinct()
        .order_by(_User.email)
    )
    return [row[0] for row in db.execute(stmt).all()]
