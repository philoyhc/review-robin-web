"""Per-instrument visibility policy upserts.

Owns the persistence layer for the Band 3 visibility editor on
the Instruments page (W15). One row per ``(instrument, audience)``
on ``instrument_view_policies``; up to three audiences per
instrument (``peer_reviewer`` / ``reviewee`` / ``observer``).
Operator-facing modes (Raw / Anonymized / Summarized) encode to
``(granularity, identification)`` pairs stored per-window
(``while_ongoing_*`` / ``after_release_*``) via the helpers
below.

See ``spec/visibility_policy.md`` for the full functional
contract and ``guide/archive/participant_model_upgrade.md`` §3.3 for
the design rationale + audience-scope semantics.

Audit emission: every write emits one
``instrument.view_policy_set`` event per ``(instrument,
audience)`` row touched, via the canonical ``audit.changes``
envelope. No-op writes (no change) emit nothing.
"""

from __future__ import annotations

import enum
from collections.abc import Iterable
from datetime import datetime
from typing import Final

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import (
    Instrument,
    InstrumentViewPolicy,
    Reviewer,
    ReviewSession,
    User,
)
from app.services import audit, unit_of_work
from app.services import session_lifecycle as lifecycle
from app.services.instruments import _instrument_label


class _Keep(enum.Enum):
    """The type of :data:`KEEP`: a one-member enum, so a parameter
    typed ``str | None | _Keep`` narrows to ``str | None`` once
    ``is not KEEP`` has been checked."""

    KEEP = enum.auto()


#: ``upsert_policy``'s default for a column the caller doesn't set.
KEEP: Final = _Keep.KEEP


# Three audiences are operator-configurable; the operator audience
# is implicit (always sees everything) and never stored.
AUDIENCES: tuple[str, ...] = ("peer_reviewer", "reviewee", "observer")


# Operator-facing modes ↔ stored axes.
#
# Aggregated + identified is incoherent ("averaging Alice" isn't a
# thing) so only three of the four combinations are accepted.
MODE_LABELS: dict[str, tuple[str, str]] = {
    "raw": ("row", "identified"),
    "anonymized": ("row", "deidentified"),
    "summarized": ("aggregated", "deidentified"),
}


# Per-audience-per-window valid modes for the redesigned Band 3
# editor (W15 follow-on). Each entry's value set is the modes the
# operator may pick for that (audience, window) cell; ``None``
# means "off in this window" and is always allowed except where
# noted.
#
# - peer_reviewer Session-ongoing: **always Raw** — the operator
#   cannot turn the reviewer's own-work-during-session view off
#   (it's the baseline; mirrors how Operator always sees
#   everything). Editor renders this cell as a static "Raw
#   responses" pill.
# - peer_reviewer Responses-released: ``None`` / ``raw``. After
#   release the reviewer either sees nothing or sees their own raw
#   submitted responses (read-only — no recall / resubmit).
#   ``anonymized`` was never offered — anonymising one's own work
#   against oneself is incoherent — and ``summarized`` was retired
#   on 2026-10-02 (findings A18): no reviewer-facing summary view
#   was ever built, so the cell promised what nothing delivered.
# - reviewee Session-ongoing: **always off** — the strict
#   per-pair flow says reviewees don't see responses while the
#   review is in flight. Editor renders this cell as a static
#   "Not shown" pill.
# - reviewee Responses-released: any of the three modes or off.
# - observer Session-ongoing: ``None`` (off) or ``summarized``
#   only. Per-row downloads during an active session — Raw or
#   Anonymized — were dropped 2026-06-02 once the collation
#   surface body shipped: pre-release the operator is still
#   collecting responses, downloads risk pulling unfinished
#   data, and the summary view is enough for the "early sense
#   check" use case. Once the response-release window opens the
#   ``after_release`` row takes over with the full mode set.
# - observer Responses-released: any of the three modes or off.

_PER_CELL_VALID_MODES: dict[tuple[str, str], frozenset[str | None]] = {
    ("peer_reviewer", "while_ongoing"): frozenset({"raw"}),
    ("peer_reviewer", "after_release"): frozenset({None, "raw"}),
    ("reviewee", "while_ongoing"): frozenset({None}),
    ("reviewee", "after_release"): frozenset({None, "raw", "anonymized", "summarized"}),
    ("observer", "while_ongoing"): frozenset({None, "summarized"}),
    ("observer", "after_release"): frozenset({None, "raw", "anonymized", "summarized"}),
}


def valid_modes_for_cell(audience: str, window: str) -> frozenset[str | None]:
    """Return the set of allowed modes for the ``(audience,
    window)`` cell in the visibility editor. Includes ``None`` when
    "off in this window" is a permitted state. Used by the
    editor / view-adapter to drive the chip cycle, and by the
    service-layer validator below."""
    return _PER_CELL_VALID_MODES[(audience, window)]


# How much of the reviewer a Raw released view names
# (``guide/profilelink_updates.md`` Item 2), on the reviewee and
# observer rows only: a reviewer reading their own work is identified
# to no one. Stored on ``after_release_reviewer_identity``; ``NULL``
# reads as the default, which is what Raw showed before the level
# existed. Anonymized and Summarized never read it.
REVIEWER_IDENTITY_LEVELS: tuple[str, ...] = (
    "name",
    "name_email",
    "name_email_profile",
)
DEFAULT_REVIEWER_IDENTITY = "name_email"
REVIEWER_IDENTITY_AUDIENCES: frozenset[str] = frozenset({"reviewee", "observer"})


def reviewer_identity(policy: InstrumentViewPolicy | None) -> str:
    """The identity level a Raw view of this row shows: the stored
    value, or :data:`DEFAULT_REVIEWER_IDENTITY` when there is none or
    the stored one is not a level (a corrupt row reads as today's Raw
    rather than 500ing, as :func:`decode_pair_to_mode` does)."""
    stored = policy.after_release_reviewer_identity if policy else None
    if stored in REVIEWER_IDENTITY_LEVELS:
        return stored
    return DEFAULT_REVIEWER_IDENTITY


def validate_reviewer_identity(audience: str, level: str | None) -> None:
    """Refuse a level that isn't one, or any level on an audience that
    doesn't carry it. ``None`` (unset) is always allowed."""
    if level is None:
        return
    if level not in REVIEWER_IDENTITY_LEVELS:
        raise VisibilityPolicyError(
            "invalid_reviewer_identity",
            f"reviewer identity must be one of {list(REVIEWER_IDENTITY_LEVELS)}; got {level!r}.",
        )
    if audience not in REVIEWER_IDENTITY_AUDIENCES:
        raise VisibilityPolicyError(
            "invalid_reviewer_identity",
            f"audience {audience!r} carries no reviewer identity level.",
        )


class VisibilityPolicyError(ValueError):
    """Raised when a visibility-policy upsert violates an invariant.

    Codes:
    - ``invalid_audience`` — ``audience`` not in :data:`AUDIENCES`.
    - ``invalid_mode`` — ``mode`` outside the per-(audience, window)
      set.
    - ``invalid_reviewer_identity`` — not a level, or set on an
      audience that carries none.
    """

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def encode_mode(mode: str) -> tuple[str, str]:
    """Map an operator-facing mode label to the
    ``(granularity, identification)`` pair stored on
    :class:`InstrumentViewPolicy`. Raises
    :class:`VisibilityPolicyError` with code ``invalid_mode`` on
    unknown labels."""
    if mode not in MODE_LABELS:
        raise VisibilityPolicyError(
            "invalid_mode",
            f"mode must be one of {sorted(MODE_LABELS)}; got {mode!r}.",
        )
    return MODE_LABELS[mode]


def decode_mode(granularity: str, identification: str) -> str:
    """Reverse of :func:`encode_mode`. Returns ``"raw"`` /
    ``"anonymized"`` / ``"summarized"``. Raises
    :class:`VisibilityPolicyError` on the reserved-incoherent
    ``aggregated``+``identified`` pair."""
    for mode, pair in MODE_LABELS.items():
        if pair == (granularity, identification):
            return mode
    raise VisibilityPolicyError(
        "invalid_mode",
        f"granularity={granularity!r} + identification="
        f"{identification!r} is not a valid stored mode.",
    )


def list_for_instrument(db: Session, instrument_id: int) -> dict[str, InstrumentViewPolicy]:
    """Read every persisted policy row for the instrument, keyed
    by audience. Audiences with no row simply aren't in the dict —
    the resolver treats a missing row as "this audience cannot
    view this instrument in any form".
    """
    rows = db.execute(
        select(InstrumentViewPolicy).where(InstrumentViewPolicy.instrument_id == instrument_id)
    ).scalars()
    return {row.audience: row for row in rows}


def decode_pair_to_mode(granularity: str | None, identification: str | None) -> str | None:
    """Decode a per-window ``(granularity, identification)`` pair
    into an operator-facing mode (``"raw"`` / ``"anonymized"`` /
    ``"summarized"``). ``None`` on either side means "off in this
    window" → returns ``None``. The reserved-incoherent
    ``aggregated`` + ``identified`` pair also returns ``None`` so
    a corrupt row reads as "off" rather than 500ing.
    """
    if granularity is None or identification is None:
        return None
    try:
        return decode_mode(granularity, identification)
    except VisibilityPolicyError:
        return None


def resolve_mode(
    policy: InstrumentViewPolicy | None,
    *,
    while_ongoing_open: bool,
    after_release_open: bool,
) -> str | None:
    """Pick the operator-facing mode that applies right now for
    one ``(instrument, audience)`` grant.

    Inputs: the persisted policy row (or ``None`` if no row
    exists), plus two booleans describing which session-level
    window is currently open. Returns ``"raw"`` / ``"anonymized"``
    / ``"summarized"`` / ``None`` — ``None`` means "the audience
    cannot view this instrument right now" and the caller renders
    nothing.

    Window precedence: when both windows are open at once (a
    session whose release window happens to start before the
    deadline arrives), ``after_release`` wins. Operator
    semantics align — picking a mode under "Responses released"
    is the operator's explicit "this is what gets shown once the
    release window opens"; picking a session-ongoing mode is the
    pre-release shape. If only one window is open, that
    window's mode applies. If neither is open, the audience
    sees nothing regardless of stored state.

    A missing row, or a row whose relevant window pair is
    ``(NULL, NULL)``, returns ``None``.
    """
    if policy is None:
        return None
    if after_release_open:
        mode = decode_pair_to_mode(
            policy.after_release_granularity,
            policy.after_release_identification,
        )
        if mode is not None:
            return mode
    if while_ongoing_open:
        return decode_pair_to_mode(
            policy.while_ongoing_granularity,
            policy.while_ongoing_identification,
        )
    return None


def reviewee_has_current_grant(db: Session, review_session: ReviewSession) -> bool:
    """Does the ``reviewee`` audience have a grant that resolves
    **right now** on any instrument in this session?

    The predicate behind Segment 19F: a reviewee learns they are being
    reviewed only once something has actually been granted to them. It
    answers the session-level question — *is there anything for a
    reviewee to see here at this moment* — which is what gates their
    ``/me`` row and their ``/results`` surface.

    **Per session, not per instrument.** One open grant across ten
    instruments is one visible row. The caller does not care which
    instrument; the surface itself re-resolves per instrument when it
    renders.

    **"Currently", not "ever configured"** (19F decision 1). A policy
    row whose window has not opened does not count. Otherwise an
    operator's setup-time decision would disclose participation months
    before the reviewee may see anything, which is the disclosure being
    closed.

    Three ways this returns ``False``, and they are deliberately
    indistinguishable to the caller: the session is archived (the
    override in ``spec/visibility_policy.md`` forces every non-operator
    audience off), the response-release window is not open, or no instrument's
    ``reviewee`` row resolves to a mode.

    A reviewee grant is after-release only: their ``while_ongoing``
    cell is off by construction (see ``_PER_CELL_VALID_MODES`` —
    reviewees do not watch responses arrive), so the while-ongoing
    window is passed as closed. ``ck_view_policy_cell`` refuses a
    stored while-ongoing reviewee mode; were one present, it would
    grant nothing here, as it would render nothing in
    ``build_reviewee_results_context`` — the gate and the page read the
    rule the same way. This is ``True`` only inside an open
    response-release window.
    """
    if lifecycle.is_archived(review_session):
        return False
    after_release_open = lifecycle.is_response_release_window_open(review_session)
    if not after_release_open:
        # `resolve_mode` would return None for every row anyway; skip
        # the query rather than ask the database to prove it.
        return False
    rows = db.execute(
        select(InstrumentViewPolicy)
        .join(
            Instrument,
            Instrument.id == InstrumentViewPolicy.instrument_id,
        )
        .where(
            Instrument.session_id == review_session.id,
            InstrumentViewPolicy.audience == "reviewee",
        )
    ).scalars()
    return any(
        resolve_mode(
            row,
            while_ongoing_open=False,
            after_release_open=after_release_open,
        )
        is not None
        for row in rows
    )


def observer_has_current_grant(db: Session, review_session: ReviewSession) -> bool:
    """Does the ``observer`` audience have a grant that resolves **right
    now** on any instrument in this session — the observer's collation
    has something to show? Per session, like
    :func:`reviewee_has_current_grant`, and cohort-blind: it answers
    the ``/me`` status ("Available", participant audit M6), not what a
    given observer's cohort holds. False once archived."""
    if lifecycle.is_archived(review_session):
        return False
    while_ongoing_open = lifecycle.is_ongoing(review_session)
    after_release_open = lifecycle.is_response_release_window_open(review_session)
    if not (while_ongoing_open or after_release_open):
        return False
    rows = db.execute(
        select(InstrumentViewPolicy)
        .join(
            Instrument,
            Instrument.id == InstrumentViewPolicy.instrument_id,
        )
        .where(
            Instrument.session_id == review_session.id,
            InstrumentViewPolicy.audience == "observer",
        )
    ).scalars()
    return any(
        resolve_mode(
            row,
            while_ongoing_open=while_ongoing_open,
            after_release_open=after_release_open,
        )
        is not None
        for row in rows
    )


def peer_reviewer_policies(
    db: Session, instrument_ids: Iterable[int]
) -> dict[int, InstrumentViewPolicy]:
    """The ``peer_reviewer`` policy row per instrument, keyed by
    instrument id. An instrument with no row is absent from the dict."""
    ids = set(instrument_ids)
    if not ids:
        return {}
    rows = db.execute(
        select(InstrumentViewPolicy).where(
            InstrumentViewPolicy.instrument_id.in_(ids),
            InstrumentViewPolicy.audience == "peer_reviewer",
        )
    ).scalars()
    return {row.instrument_id: row for row in rows}


def reviewer_sees_own_responses(
    review_session: ReviewSession,
    policy: InstrumentViewPolicy | None,
    *,
    now: datetime | None = None,
    reviewer: Reviewer | None = None,
) -> bool:
    """Whether a reviewer may read back their **own** saved answers on
    one instrument once it no longer accepts responses (author's ruling,
    2026-10-01, on ``guide/archive/findings_2026-10-01_corpus.md`` G10).

    The instrument's ``peer_reviewer`` policy decides
    (``spec/visibility_policy.md`` §2.2):

    - **Archived** — never; archiving ends all visibility.
    - **The ``while_ongoing`` window** (``ready`` and before End,
      ``lifecycle.is_ongoing``) — always. That cell is ``raw`` by rule,
      the baseline self-view, so a missing row reads the same. Past End
      the window is shut: visibility exists only while ongoing and in
      the release window (author, 2026-11-04, segment 14E; before, a
      ``ready`` session showed it past End too).
    - **``expired`` inside the release window** — when the
      ``after_release`` mode is ``raw`` (the cell is ``raw`` or ``None``
      since ``summarized`` was retired, findings A18).
    - **Anything else** (``expired`` outside the window, ``draft``,
      ``validated``) — never.
    """
    if lifecycle.is_archived(review_session):
        return False
    # Segment 20U — closed early, the reviewer reads back only as after
    # the close: the session's ongoing window is not theirs.
    if lifecycle.is_ongoing(review_session, now=now) and not lifecycle.reviewer_closed_early(
        reviewer
    ):
        return True
    # Segment 20S — while a reviewer's own End runs, the session is
    # ongoing for them: they read back what they can still edit.
    if lifecycle.reviewer_end_open(review_session, reviewer, now=now):
        return True
    if not (
        lifecycle.is_expired(review_session)
        and lifecycle.is_response_release_window_open(review_session, now=now)
    ):
        return False
    return resolve_mode(policy, while_ongoing_open=False, after_release_open=True) == "raw"


def _validate_per_window(
    *,
    audience: str,
    while_ongoing_mode: str | None,
    after_release_mode: str | None,
) -> None:
    """Per-(audience, window) cell validation for the redesigned
    visibility editor. Same error codes as :func:`_validate` so the
    route translates uniformly to 422."""
    if audience not in AUDIENCES:
        raise VisibilityPolicyError(
            "invalid_audience",
            f"audience must be one of {sorted(AUDIENCES)}; got {audience!r}.",
        )
    for window_name, mode in (
        ("while_ongoing", while_ongoing_mode),
        ("after_release", after_release_mode),
    ):
        allowed = _PER_CELL_VALID_MODES[(audience, window_name)]
        if mode not in allowed:
            raise VisibilityPolicyError(
                "invalid_mode",
                f"audience {audience!r} {window_name} cell only "
                f"accepts modes in "
                f"{sorted(repr(v) for v in allowed)}; got {mode!r}.",
            )


def upsert_policy(
    db: Session,
    *,
    review_session: ReviewSession,
    instrument: Instrument,
    audience: str,
    while_ongoing_mode: str | None,
    after_release_mode: str | None,
    user: User,
    correlation_id: str | None = None,
    after_release_reviewer_identity: str | None | _Keep = KEEP,
) -> tuple[InstrumentViewPolicy, dict[str, list[object]]]:
    """Insert or update the ``(instrument, audience)`` row.

    Per-window mode semantics:

    - ``while_ongoing_mode`` — the audience's mode while the session
      is ongoing. The window is resolved by a **status check**, not by
      comparing now against ``activated_at`` / ``deadline``. ``None``
      means "off in this window".
    - ``after_release_mode`` — the audience's mode during
      ``[sessions.responses_release_at,
      sessions.responses_release_until)``. ``None`` means "off
      in this window".
    - Both ``None`` ⇒ this audience cannot view this instrument
      in any form. Both same value ⇒ the legacy
      ``visible_when = "throughout"`` shape.

    Returns the persisted row plus a ``changes`` dict (empty when
    no field changed). Only emits ``instrument.view_policy_set``
    when ``changes`` is non-empty.

    Validates per-(audience, window) against
    ``_PER_CELL_VALID_MODES``: Reviewer Session-ongoing must be
    ``"raw"`` (baseline self-view always on), Reviewer
    Responses-released ``"raw"`` or ``None``, Reviewee
    Session-ongoing ``None``, Observer Session-ongoing
    ``"summarized"`` or ``None``; the other two cells accept the
    three coherent modes plus ``None``.

    ``after_release_reviewer_identity`` is left as stored unless a
    value is passed (:data:`KEEP`, the default), so a caller that
    doesn't carry the identity chip never clears what it set.
    """
    lifecycle.require_editable(db, review_session)
    _validate_per_window(
        audience=audience,
        while_ongoing_mode=while_ongoing_mode,
        after_release_mode=after_release_mode,
    )
    if after_release_reviewer_identity is not KEEP:
        validate_reviewer_identity(audience, after_release_reviewer_identity)

    while_ongoing_pair: tuple[str | None, str | None] = (None, None)
    after_release_pair: tuple[str | None, str | None] = (None, None)
    if while_ongoing_mode is not None:
        while_ongoing_pair = encode_mode(while_ongoing_mode)
    if after_release_mode is not None:
        after_release_pair = encode_mode(after_release_mode)

    existing = db.execute(
        select(InstrumentViewPolicy).where(
            InstrumentViewPolicy.instrument_id == instrument.id,
            InstrumentViewPolicy.audience == audience,
        )
    ).scalar_one_or_none()

    proposed = {
        "while_ongoing_granularity": while_ongoing_pair[0],
        "while_ongoing_identification": while_ongoing_pair[1],
        "after_release_granularity": after_release_pair[0],
        "after_release_identification": after_release_pair[1],
    }
    if after_release_reviewer_identity is not KEEP:
        proposed["after_release_reviewer_identity"] = after_release_reviewer_identity
    changes: dict[str, list[object]] = {}
    if existing is None:
        # On insert every column is a "change" from default →
        # the chosen value, so the audit envelope records the
        # full snapshot.
        for field, new_value in proposed.items():
            changes[field] = [None, new_value]
        row = InstrumentViewPolicy(
            instrument_id=instrument.id,
            audience=audience,
            **proposed,
        )
        db.add(row)
    else:
        for field, new_value in proposed.items():
            old_value = getattr(existing, field)
            if old_value != new_value:
                changes[field] = [old_value, new_value]
                setattr(existing, field, new_value)
        row = existing

    if not changes:
        return row, {}

    lifecycle.invalidate_if_validated(
        db,
        review_session=review_session,
        user=user,
        reason="instrument_view_policy_set",
        correlation_id=correlation_id,
    )
    db.flush()

    audit.write_event(
        db,
        event_type="instrument.view_policy_set",
        summary=(f"Visibility for instrument {_instrument_label(instrument)} ({audience}) updated"),
        actor_user_id=user.id,
        session=review_session,
        payload=audit.changes(changes),
        refs={"instrument_id": instrument.id, "policy_id": row.id},
        correlation_id=correlation_id,
    )
    return row, changes


def upsert_many(
    db: Session,
    *,
    review_session: ReviewSession,
    instrument: Instrument,
    rows: Iterable[dict[str, object]],
    user: User,
    correlation_id: str | None = None,
) -> list[tuple[str, dict[str, list[object]]]]:
    """Upsert several audience rows in one call. ``rows`` is an
    iterable of dicts with keys ``audience`` /
    ``while_ongoing_mode`` / ``after_release_mode``, and optionally
    ``after_release_reviewer_identity`` (absent keeps the stored level;
    ``None`` or empty clears it). Each mode value is either ``None``
    ("off in this window") or one of the operator-facing labels
    ``"raw"`` / ``"anonymized"`` / ``"summarized"``.

    Validation is per-row — the first violation raises; rows
    already applied stay flushed because the route layer wraps
    the whole save in a transaction. Returns the list of
    ``(audience, changes)`` pairs in input order; ``changes`` is
    empty when the row was a no-op.

    Commits the transaction at the end (matches the rest of the
    services package's commit-at-the-edge convention) — a flush only
    inside ``unit_of_work.single_commit``, so the Instrument card's Save
    can roll the whole save back on a later refusal (findings A16)."""
    lifecycle.require_editable(db, review_session)

    def _mode_or_none(value: object) -> str | None:
        if value is None:
            return None
        text = str(value).strip()
        return text or None

    result: list[tuple[str, dict[str, list[object]]]] = []
    for row in rows:
        _, changes = upsert_policy(
            db,
            review_session=review_session,
            instrument=instrument,
            audience=str(row["audience"]),
            while_ongoing_mode=_mode_or_none(row.get("while_ongoing_mode")),
            after_release_mode=_mode_or_none(row.get("after_release_mode")),
            user=user,
            correlation_id=correlation_id,
            after_release_reviewer_identity=(
                _mode_or_none(row["after_release_reviewer_identity"])
                if "after_release_reviewer_identity" in row
                else KEEP
            ),
        )
        result.append((str(row["audience"]), changes))
    unit_of_work.commit(db)
    return result


__all__ = [
    "AUDIENCES",
    "DEFAULT_REVIEWER_IDENTITY",
    "KEEP",
    "REVIEWER_IDENTITY_AUDIENCES",
    "REVIEWER_IDENTITY_LEVELS",
    "MODE_LABELS",
    "VisibilityPolicyError",
    "decode_mode",
    "decode_pair_to_mode",
    "encode_mode",
    "list_for_instrument",
    "peer_reviewer_policies",
    "resolve_mode",
    "reviewee_has_current_grant",
    "reviewer_identity",
    "reviewer_sees_own_responses",
    "upsert_many",
    "upsert_policy",
    "valid_modes_for_cell",
    "validate_reviewer_identity",
]
