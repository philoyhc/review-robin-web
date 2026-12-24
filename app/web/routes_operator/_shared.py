"""Cross-slice plumbing for the operator route package.

Owns the single ``Jinja2Templates`` instance used by every operator
sub-module (so custom Jinja globals / filters register exactly once),
the lifecycle / edit-lock guards called from multiple slices, and the
Quick Setup cookie naming primitive.

Per ``guide/archive/major_refactor.md`` §3.0, slice modules import from this
file but ``_shared`` itself imports nothing from the package — that
invariant rules out import cycles regardless of how the slice graph
evolves.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Protocol
from urllib.parse import urlencode

from fastapi import Depends, HTTPException, Request, status
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Mapped, Session

from app.config import settings
from app.db.models import (
    Instrument,
    Reviewer,
    ReviewSession,
    User,
)
from app.db.session import get_db
from app.json_shapes import json_object
from app.schemas.imports import (
    ObserverImportRow,
    RevieweeImportRow,
    ReviewerImportRow,
)
from app.services import (
    csv_imports,
    date_formatting,
    directory_accounts,
    lifecycle_display,
    linked_apps,
    operator_settings,
    roster_bulk,
    scheduled_events,
    session_owners,
    session_tags,
)
from app.services import field_labels as field_labels_service
from app.services import instruments as instruments_service
from app.services import session_lifecycle as lifecycle
from app.services import sessions as sessions_service
from app.services.users import is_verified as users_service_is_verified
from app.web import breadcrumbs, urls, views
from app.web.date_filters import (
    display_timezone_context_processor,
    format_date_filter,
    format_datetime_filter,
)
from app.web.deps import request_correlation_id, require_session_operator
from cordware.graph import Directory, GraphError, directory_for

# The package-private helpers the slices import (the private-name
# ruling, segment 22E); listing them here is what marks them used.
__all__ = [
    "_instruments_redirect",
    "_lifecycle_error_response",
    "_redirect_keeping_selection",
    "_redirect_url",
    "_require_delete_confirm",
    "_require_editable",
    "_require_instrument_editable",
    "_require_instrument_in_session",
    "_require_not_archived",
    "_require_not_ready",
    "_require_response_loss_ack",
    "_require_reviewer_in_session",
    "_require_selected_response_loss_ack",
    "_row_action_anchor",
    "_setup_row_window",
]

# ------------------------------------------------------------------ #
# Template factory + Jinja globals — single source of truth.
#
# ``__file__`` here is ``app/web/routes_operator/_shared.py``; the
# templates live one level up at ``app/web/templates``, hence
# ``.parent.parent``. The pre-package file resolved with a single
# ``.parent``; the extra hop is the most likely regression point in
# the package conversion, so the PR 0 smoke test pins it down by
# rendering ``GET /operator/sessions``.
# ------------------------------------------------------------------ #
_templates = Jinja2Templates(
    directory=str(Path(__file__).parent.parent / "templates"),
    context_processors=[display_timezone_context_processor],
)
urls.install(_templates)


urls.add_globals(
    _templates,
    app_version=settings.app_version,
    # 19Z, accounts item: a ``users`` row bound to its person in the
    # directory.
    account_verified=users_service_is_verified,
    display_field_label=instruments_service.display_field_label,
    is_locked_display_source=instruments_service.is_locked_display_source,
    # Segment 13C — the set of (source_type, source_field) tag pairs a
    # group-scoped instrument groups by; drives the group Display
    # Fields table's Group-by / Include columns.
    group_boundary_pairs=instruments_service.group_boundary_pairs,
    # Friendly-label resolver globals — Segment 15A Slice 2.
    # ``field_label`` returns just the resolved string (friendly →
    # canonical default → fallback). ``field_label_pair`` returns the
    # ``LabelPair(friendly, canonical, has_override)`` used by the
    # two-line operator-surface header render.
    field_label=field_labels_service.resolve,
    field_label_pair=field_labels_service.resolve_pair,
    # Mirrors the date_formatting.SHOW_ZONE_TOKEN switch into templates
    # so the two timezone-card live previews match the server render.
    show_zone_token=date_formatting.SHOW_ZONE_TOKEN,
    # Resolves a session's effective display zone (the raw IANA id) —
    # used by the sessions-lobby Timezone column, where the table lists
    # many sessions and so can't pick one zone for its timestamp cells.
    session_timezone=sessions_service.resolve_session_timezone,
    # Compact GMT-offset label for the sessions-lobby Timezone column —
    # narrower than the raw IANA id (e.g. ``GMT+8`` for ``Asia/Singapore``).
    gmt_offset_label=date_formatting.gmt_offset_label,
    # Combined form for the timezone picker datalist + initial value:
    # ``"GMT+8 Asia/Singapore"`` (or ``"UTC"`` for the zero-offset case).
    gmt_offset_zone_label=date_formatting.gmt_offset_zone_label,
    # ``YYYY-MM-DDTHH:MM`` wall-clock in a session's zone — Session Home's
    # ``data-tz-utc`` seeds, which the zone-conversion script reads.
    format_datetime_local=date_formatting.format_datetime_local,
    # A date-time field's 24-hour text (19X Item 6) — the sessions-lobby
    # inline expander's Deadline box seeds from it.
    format_datetime_box=date_formatting.format_datetime_box,
    # Per-numeric-column ``ch`` width for the fixed-layout group-scoped
    # instrument table (Segment 13C). Registered on the reviewer
    # ``_templates`` as well; the operator preview route
    # (``_preview_surface.py``) renders ``reviewer/review_surface.html``
    # through this operator instance, and the template references this
    # helper inside the group-scoped branch — so without this global,
    # previewing a session whose page-2+ holds a group-scoped instrument
    # 500s on render.
    numeric_column_ch_width=views.numeric_column_ch_width,
    profile_column_ch_width=views.profile_column_ch_width,
    is_web_link=views.is_web_link,
    # Reviewer-progress pill: one state → (css, label) mapping (audit V2).
    progress_pill=views.progress_pill,
    # Operator-facing instrument label resolver
    # (``short_label > Instrument_{session_seq}`` per the 2026-05-28
    # operator-identifier policy in ``spec/instruments.md``). Registered
    # as a Jinja global so operator templates can call
    # ``instrument_label(...)`` inline without the view shape having to
    # pre-compute every cell.
    instrument_label=instruments_service._instrument_label,
)
urls.add_filters(
    _templates,
    lifecycle_label=lifecycle_display.lifecycle_display_label,
    # Segment 23E: a session's linked application, by name ("" if none).
    linked_name=linked_apps.linked_name,
    # Segment 23F: whether a session's linked application takes a lock,
    # by its name (``session | linked_locks("email")``).
    linked_locks=linked_apps.locks_named,
    # Segment 20U: reviewers closed with *Close now*, for the revert
    # confirmation's reopen checkbox (``session | closed_early_count``).
    closed_early_count=views.closed_early_count,
    # And reviewers with an End of their own, which a roster replace
    # removes (``session | own_end_count``; findings L3, 2026-12-23).
    own_end_count=views.own_end_count,
    # Canonical date / time display formatting — Segment 18B PR 1 / PR 2.
    # Context-aware: the filters resolve their display zone from the
    # ``display_timezone`` context key the processor above injects.
    format_datetime=format_datetime_filter,
    format_date=format_date_filter,
    # A stored instant as the session tables' client sort key, so a
    # header click orders Deadline / Created / Archived as a reload does.
    sort_instant=views.instant_sort_value,
    # A status's lifecycle position, the session tables' Status sort key.
    sort_status=views.status_sort_cell,
)


# ------------------------------------------------------------------ #
# Lifecycle / edit-lock guards (cross-slice).
# ------------------------------------------------------------------ #

# Operations-row pages whose forms can override the default
# "redirect back to Session Home" behaviour after a workflow-card
# action (Activate / Revert / Send invites / Send reminders; Create
# invites retired at 19Q Item 2 rung 3). Form posts include a hidden
# ``return_to`` field carrying
# one of these slugs; the route honours the override only when it
# matches.
#
# Segment 19H Item 6 rung 1 — ``relationships`` and ``observers``
# were missing while both templates posted them, so reverting from
# either lock card fell through to Session Home: the operator asked
# to revert *so they could edit relationships* and landed somewhere
# else. Silent, because a 303 to a real page looks like success.
# Measured before the fix:
#     revert-to reviewers      -> /operator/sessions/1/reviewers
#     revert-to relationships  -> /operator/sessions/1
_REVERT_RETURN_TO = {
    "reviewers",
    "reviewees",
    "relationships",
    "observers",
    "assignments",
    "instruments",
    "validate",
    "invitations",
    "responses",
    "extract-data",
}


#: The most digits a ``Yes, clear them`` count is read with: more than
#: any count of saved answers runs to.
_MAX_COUNT_DIGITS = 18


def acknowledged_loss(raw: object) -> int:
    """The count a ``Yes, clear them`` tick was shown on a Save refused
    for clearing group answers (``acknowledge_response_loss``), or 0
    with no tick. The tick carries the count rather than ``true`` so a
    tick left on after further edits cannot approve a different clear
    (``responses.clear_changed_groups``)."""
    text = str(raw or "").strip()
    # ``isdecimal``, not ``isdigit``: ``"²"`` is a digit ``int`` refuses.
    # Length first: ``int`` refuses a string past Python's 4,300-digit
    # limit with a ``ValueError``, which answered 500 (findings register
    # L1). No count of saved answers runs to 19 digits, so a longer one
    # matches none and reads as no tick, as ``oversized_ids`` reasons.
    # The zeros are stripped before ``int`` too: its limit counts them.
    digits = text.lstrip("0")
    if not text.isdecimal() or len(digits) > _MAX_COUNT_DIGITS:
        return 0
    return int(digits or "0")


def observe_scheduled_events_on_load(
    request: Request,
    db: Session,
    review_sessions: Iterable[ReviewSession],
) -> None:
    """Run the lazy scheduled-event pass (``spec/lifecycle.md`` §8.3)
    for each session an operator GET shows, before the page reads it.

    The callers are Session Home, the four Operations pages (Validate,
    Assignments, Invitations, Responses) and the Sessions lobby, which
    passes every session it lists. The pass is
    ``scheduled_events.observe_scheduled_events``; a session with
    nothing due returns before any query. Each session runs at most
    once per request, tracked on ``request.state``. ``build_invite_url``
    closes over the request so the invite and reminder sends can build
    absolute URLs.
    """
    done: set[int] = getattr(request.state, "scheduled_events_observed", set())
    request.state.scheduled_events_observed = done
    correlation_id = request_correlation_id()

    def build_invite_url(token: str) -> str:
        return str(request.url_for("reviewer_invite", token=token))

    for review_session in review_sessions:
        if review_session.id in done:
            continue
        done.add(review_session.id)
        scheduled_events.observe_scheduled_events(
            db,
            review_session,
            correlation_id=correlation_id,
            build_invite_url=build_invite_url,
        )


def _require_editable(review_session: ReviewSession) -> None:
    """Reject mutating operator actions while session is not draft/validated."""
    if not lifecycle.is_editable(review_session):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(f"Session is {review_session.status}; revert to draft to edit"),
        )


def _require_not_archived(review_session: ReviewSession) -> None:
    """Reject mutating operator actions only when archived.

    Used by every Observers route — the roster's upload, add, edit,
    status, delete and cohort-rule writes. Observers govern which parts
    of response data become visible rather than the response data or
    the review's roster shape, so editing them mid-session (ready /
    expired) is the legitimate flow; only the archived hard-stop is
    enforced.
    """
    if lifecycle.is_archived(review_session):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Session is archived; observer edits are not allowed.",
        )


def _require_not_ready(review_session: ReviewSession) -> None:
    """Reject Session Home's Delete Data and Delete session while ``ready``.

    The author's ruling of 2026-10-02 (C7 = G7): both are allowed in
    ``draft``, ``validated``, ``expired`` and ``archived`` — a finished
    session is the natural time to clean up — and refused only while
    the session is Activated, where Session Home also greys them out.
    """
    if lifecycle.is_ready(review_session):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Session is ready; revert to draft first to delete.",
        )


def require_relationships_enabled_session(
    review_session: ReviewSession = Depends(require_session_operator),
) -> ReviewSession:
    """Route gate for the per-session ``relationships_enabled``
    toggle (``guide/archive/participant_model_upgrade.md`` §3.8).

    Returns 404 when the feature is off so deep links to a tab
    the operator hasn't enabled cleanly miss rather than render
    an orphan page. Wraps ``require_session_operator`` so the
    permission check still runs first.
    """
    if not review_session.relationships_enabled:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND)
    return review_session


def require_reviewees_editable_session(
    review_session: ReviewSession = Depends(require_session_operator),
) -> ReviewSession:
    """Route gate for every Reviewees write (segment 20B): under symmetric
    review the reviewees mirror the Reviewers roster, which is the only
    one edited, so a reviewee write answers 409."""
    if review_session.symmetric_review:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Symmetric review: the reviewees are the reviewers. "
                "Edit the Reviewers roster; the reviewees follow."
            ),
        )
    return review_session


def _refuse_locked_rosters(review_session: ReviewSession) -> None:
    """409 when the session's linked application takes the rosters (segment
    23F): they come from its re-send, and the pages show them read-only."""
    if linked_apps.locks(review_session, linked_apps.Lock.ROSTERS):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=linked_apps.off_message(review_session, "Editing the rosters"),
        )


def require_rosters_open_session(
    review_session: ReviewSession = Depends(require_session_operator),
) -> ReviewSession:
    """A roster write's gate: the operator gate, and the rosters not a
    linked application's (segment 23F)."""
    _refuse_locked_rosters(review_session)
    return review_session


def require_reviewees_open_session(
    review_session: ReviewSession = Depends(require_reviewees_editable_session),
) -> ReviewSession:
    """``require_reviewees_editable_session``, and the rosters not a linked
    application's (segment 23F)."""
    _refuse_locked_rosters(review_session)
    return review_session


def require_relationships_open_session(
    review_session: ReviewSession = Depends(require_relationships_enabled_session),
) -> ReviewSession:
    """``require_relationships_enabled_session``, and the rosters not a
    linked application's (segment 23F)."""
    _refuse_locked_rosters(review_session)
    return review_session


def refuse_locked(review_session: ReviewSession, lock: linked_apps.Lock, what: str) -> None:
    """409 when the session's linked application takes ``lock`` (segment
    23F), for a route whose gate yields more than the session."""
    if linked_apps.locks(review_session, lock):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=linked_apps.off_message(review_session, what),
        )


def refuse_linked_structure(review_session: ReviewSession) -> None:
    """409 for a change to a linked instrument's structure (segment 23F
    rung 7c): its application sends the fields, and Review Robin fixes
    the rule and holds one instrument."""
    refuse_locked(
        review_session, linked_apps.Lock.INSTRUMENT_STRUCTURE, "Changing the instrument's structure"
    )


def _refusing(lock: linked_apps.Lock, what: str) -> Callable[..., ReviewSession]:
    """A dependency: the operator gate, and 409 when the session's linked
    application takes ``lock`` (segment 23F)."""

    def gate(
        review_session: ReviewSession = Depends(require_session_operator),
    ) -> ReviewSession:
        if linked_apps.locks(review_session, lock):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=linked_apps.off_message(review_session, what),
            )
        return review_session

    return gate


#: Review Robin's email on a session, refused where its linked application
#: sends its own (segment 23F): templates, bulk sends and reminders.
require_email_open_session = _refusing(linked_apps.Lock.EMAIL, "Review Robin's email")
#: The Invitations page's Send and Regenerate, refused where the linked
#: application shares the session link itself (segment 23F).
require_invitation_send_open_session = _refusing(
    linked_apps.Lock.INVITATION_SEND, "Sending invitations"
)


def require_observers_enabled_session(
    review_session: ReviewSession = Depends(require_session_operator),
) -> ReviewSession:
    """Route gate for the per-session ``observers_enabled``
    toggle — symmetric to ``require_relationships_enabled_session``.
    """
    if not review_session.observers_enabled:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND)
    return review_session


def _require_response_loss_ack(db: Session, review_session: ReviewSession, ack: str | None) -> None:
    """When responses exist, require explicit acknowledge_response_loss=true."""
    if not lifecycle.session_has_responses(db, review_session):
        return
    if ack != "true":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "Existing reviewer responses will be discarded; tick "
                "'acknowledge response loss' to proceed"
            ),
        )


def _require_delete_confirm(confirm: str | None) -> None:
    """The server half of the strip's confirmation checkbox.

    The client gate (a selection enables the box, the box enables the
    button) is a convenience; this is the check that counts, and it is
    the same ``confirm != "true"`` refusal the Danger Zone's
    ``delete-all`` uses (Segment 19I Item 2).
    """
    if confirm != "true":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="confirm checkbox required",
        )


def _require_selected_response_loss_ack(
    db: Session, *, model: type, ids: list[int], ack: str | None
) -> int:
    """``_require_response_loss_ack`` narrowed to the rows going.

    That function asks whether the *session* has responses, which is
    the only question ``delete-all`` can ask. A selected delete knows
    which rows it is taking, so it asks whether **those** rows carry
    responses and can name the number — the same gate with a true
    sentence instead of a categorical one. Returns the count, which is
    zero (and the gate a no-op) for Observers and Relationships, since
    nothing references them.
    """
    _assignments, responses = roster_bulk.cascade_counts(db, model=model, ids=ids)
    if responses and ack != "true":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Deleting the selected rows will discard {responses} saved "
                f"response{'' if responses == 1 else 's'}; tick "
                "'acknowledge response loss' to proceed"
            ),
        )
    return responses


def _lifecycle_error_response(exc: lifecycle.LifecycleError) -> HTTPException:
    if isinstance(exc, lifecycle.SessionStateConflict):
        # A state gate re-read under the lock (findings Bc4) — the 409
        # every route-level gate answers with, whatever its code.
        return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    code_to_status = {
        "not_draft": status.HTTP_409_CONFLICT,
        "not_ready": status.HTTP_409_CONFLICT,
        "session_not_ready": status.HTTP_409_CONFLICT,
        "deadline_passed": status.HTTP_409_CONFLICT,
        "locked": status.HTTP_409_CONFLICT,
        "has_errors": status.HTTP_400_BAD_REQUEST,
        "needs_acknowledge": status.HTTP_400_BAD_REQUEST,
        "needs_confirm": status.HTTP_400_BAD_REQUEST,
    }
    return HTTPException(
        status_code=code_to_status.get(exc.code, status.HTTP_400_BAD_REQUEST),
        detail=str(exc),
    )


def session_payload_error(exc: ValidationError) -> HTTPException:
    """A session payload's field errors (a Name over 255 characters, say)
    as the 422 every session form answers with, rather than a 500
    (findings C4). The lobby expander, Session Home's Details Save and
    Create share it."""
    return HTTPException(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        detail="; ".join(
            f"{'.'.join(map(str, error['loc'])) or 'session'}: {error['msg']}"
            for error in exc.errors()
        ),
    )


def parse_session_deadline(deadline: str | None, timezone_name: str) -> datetime | None:
    """Parse an operator-entered wall-clock deadline in the session's
    display timezone, or ``None`` when blank. Raises
    ``HTTPException(422)`` on a malformed value.

    Shared by the two surfaces that edit a session's deadline — the
    Sessions-lobby expander Save (``_lobby.py``) and the Session Home
    config-card write (``_session_home._apply_session_config_form``) —
    so the parse + error contract lives in one place (audit R8). The
    two routes' *gate* semantics deliberately differ (the lobby
    expander silently ignores name/code/deadline when the session is
    not editable; the config card hard-requires an editable session),
    so only the parse is shared, not the gate.
    """
    if not deadline:
        return None
    try:
        return date_formatting.parse_local_datetime(deadline, timezone_name)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="deadline must be ISO-8601",
        ) from exc


def _redirect_url(
    session_id: str,
    return_to: str | None,
    *,
    super_status: str | None = None,
    super_button: str | None = None,
    super_step: str | None = None,
    super_error: str | None = None,
    prepare_confirm: bool = False,
) -> str:
    """Resolve the post-action redirect target for the workflow +
    lifecycle actions. ``return_to`` honours the revert allowlist;
    anything else falls through to Session Home. Failure diagnostics
    ride along as ``super_*`` query params (rendered as the Session
    Home flash banner), and the reconcile detour bounces with
    ``prepare_confirm=responses``. ``super_button`` names the button
    that failed so the workflow card's failure banner can headline
    it: one of ``"prepare"``, ``"activate"``, ``"close"``,
    ``"release_responses"`` or ``"stop_release"``. The map from
    those to operator-facing labels lives in
    ``partials/next_action_card.html``; an unrecognised value
    headlines the generic "Action failed" rather than a named
    button. ``super_error`` is a code, never a sentence: the card maps
    it to fixed copy and shows nothing for an unlisted one (findings
    O7).

    Lives here (not in ``_workflow.py``) so the Session-Home
    ``/activate`` handler and the Workflow-card ``/workflow/activate``
    handler build the **same** failure flash — audit R2.
    """
    if return_to in _REVERT_RETURN_TO:
        base = f"/operator/sessions/{session_id}/{return_to}"
    else:
        base = f"/operator/sessions/{session_id}"
    if prepare_confirm:
        return f"{base}?{urlencode({'prepare_confirm': 'responses'})}"
    if super_status is None:
        return base
    params = {"super_status": super_status}
    if super_button:
        params["super_button"] = super_button
    if super_step:
        params["super_step"] = super_step
    if super_error:
        params["super_error"] = super_error
    return f"{base}?{urlencode(params)}"


async def require_json_object(request: Request, *, label: str) -> dict[str, Any]:
    """Parse an AJAX request body as a JSON object, else raise
    ``HTTPException(400)`` with a ``"{label} body must be …"`` message.

    Shared by the instrument-card AJAX endpoints (`_instruments*.py`),
    which each hand-rolled this same parse-and-check (audit R4). It
    deliberately keeps the hand-rolled 400 + tailored-message contract
    the client JS expects, rather than a Pydantic 422 — the
    extract-data sub-API remains the blessed Pydantic pattern for *new*
    endpoints (see ``spec/architecture.md`` § "Route conventions").
    """
    try:
        body = await request.json()
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"{label} body must be JSON",
        ) from exc
    obj = json_object(body)
    if obj is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"{label} body must be a JSON object",
        )
    return obj


def _can_edit_instrument(review_session: ReviewSession) -> bool:
    """Setup-side instrument / RTD mutations follow the same
    lifecycle rule as every other setup surface: ``draft`` or
    ``validated``.

    Segment 19I Item 6. This was ``not is_ready``, which protected
    the instrument surface exactly while the session was *collecting*
    and stopped protecting it the moment collection **ended** — so on
    ``expired`` and ``archived`` a delete succeeded and took the
    instrument's assignments and their submitted responses with it
    (``Instrument`` cascades both, ``delete-orphan``). Those are the
    states where the data has become the record.

    Changing the predicate here rather than at the ~24
    ``_require_instrument_editable`` call sites is deliberate: the
    call sites already ask "is this editable"; the helper answered
    the wrong question.
    """
    return lifecycle.is_editable(review_session)


def _require_instrument_editable(review_session: ReviewSession) -> None:
    """Guard shared by the Instruments and Response-Type slices —
    reject structure mutations on a session that is not editable."""
    if not _can_edit_instrument(review_session):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(f"Instrument structure is locked while the session is {review_session.status}"),
        )


# ------------------------------------------------------------------ #
# Setup-roster plumbing (cross-slice).
#
# Shared by the Reviewers / Reviewees / Relationships Setup-page
# slices (``_setup_reviewers.py`` / ``_setup_reviewees.py`` /
# ``_setup_relationships.py``). ``_redirect_keeping_selection`` backs
# all three; the CSV import (``_handle_import``) and the tag-label save
# (``_save_field_labels``) are ``app/web/roster_import.py`` (20E).
# ------------------------------------------------------------------ #

# Row caps for the Reviewers / Reviewees / Relationships Setup tables:
# 200 unfiltered, 500 when a search / status filter is applied
# (Segment 15F PR 2). Applied after sort so the visible window
# matches the operator's chosen order.
_SETUP_DEFAULT_CAP: int = 200
_SETUP_FILTERED_CAP: int = 500


class _HasId(Protocol):
    """A roster row: an ORM model with an integer primary key."""

    id: Mapped[int]


@dataclass(frozen=True)
class SetupWindow[RowT: _HasId]:
    """The slice of a roster one Setup page renders, plus what the
    page needs to say about it (Segment 19J.5 rung 2).

    ``edit_id`` comes back because resolving it can clear it: an id
    naming a row that no longer exists drops edit mode rather than
    rendering an editor over nothing.
    """

    rows: list[RowT]
    offset: int
    pager: views.Pager | None
    edit_id: int | None


def _setup_row_window[RowT: _HasId](
    *,
    filtered: list[RowT],
    all_rows: list[RowT],
    is_filtered: bool,
    offset: int = 0,
    edit_id: int | None = None,
    locate_id: int | None = None,
) -> SetupWindow[RowT]:
    """Cut the page the operator asked for out of a sorted, filtered
    roster — shared by the four Setup roster slices.

    **Unfiltered is paged**: 200 rows a page, ``offset`` clamped onto a
    real boundary so a stale link lands on the last page rather than a
    404, and a pager describing the whole roster.

    **Filtered is not.** The operator's own partition of the roster
    wins and a second one stacked on it is two mental models for one
    table, so a filtered view keeps the 500 cap it has always had and
    gets no pager — the count line speaks for it instead.

    **The edit target is always on screen.** Before 19J.5 a row being
    edited from outside the cap was prepended to the table, because
    there was nowhere else to put it. On a paged view there now is:
    the operator lands on the page that actually holds the row, which
    also leaves the pager honest about where they are. The prepend
    survives for the two cases that still need it — a filtered view,
    and a row the filter itself excludes.
    """
    if is_filtered:
        rows = filtered[:_SETUP_FILTERED_CAP]
        offset = 0
        pager = None
    else:
        offset = views.clamp_offset(offset, total=len(filtered), page_size=_SETUP_DEFAULT_CAP)
        rows = filtered[offset : offset + _SETUP_DEFAULT_CAP]
        pager = views.build_pager(total=len(filtered), offset=offset, page_size=_SETUP_DEFAULT_CAP)

    # A row to land on that is not being edited: a create appends past
    # the end of an unfiltered roster, so on anything over one page the
    # new row is not in this window and the redirect's `#<noun>-row-<id>`
    # would name a row the response does not render (19P.1). Same page
    # arithmetic as the edit relocation below, deliberately narrower: it
    # only moves the unfiltered window, and never prepends a row a
    # filter excludes.
    if (
        edit_id is None
        and locate_id is not None
        and not is_filtered
        and locate_id not in {r.id for r in rows}
    ):
        index = next((i for i, r in enumerate(filtered) if r.id == locate_id), None)
        if index is not None:
            offset = (index // _SETUP_DEFAULT_CAP) * _SETUP_DEFAULT_CAP
            rows = filtered[offset : offset + _SETUP_DEFAULT_CAP]
            pager = views.build_pager(
                total=len(filtered),
                offset=offset,
                page_size=_SETUP_DEFAULT_CAP,
            )

    if edit_id is None or edit_id in {r.id for r in rows}:
        return SetupWindow(rows=rows, offset=offset, pager=pager, edit_id=edit_id)

    # The edited row is off the current window. Resolve it against the
    # *unfiltered* roster: an operator editing a row the filter hides
    # is still editing a real row.
    edited = next((r for r in all_rows if r.id == edit_id), None)
    if edited is None:
        return SetupWindow(rows=rows, offset=offset, pager=pager, edit_id=None)

    if not is_filtered:
        index = next((i for i, r in enumerate(filtered) if r.id == edit_id), None)
        if index is not None:
            offset = (index // _SETUP_DEFAULT_CAP) * _SETUP_DEFAULT_CAP
            rows = filtered[offset : offset + _SETUP_DEFAULT_CAP]
            pager = views.build_pager(
                total=len(filtered),
                offset=offset,
                page_size=_SETUP_DEFAULT_CAP,
            )
            return SetupWindow(rows=rows, offset=offset, pager=pager, edit_id=edit_id)

    return SetupWindow(rows=[edited, *rows], offset=offset, pager=pager, edit_id=edit_id)


def _redirect_keeping_selection(
    request: Request,
    base_url: str,
    selected_ids: list[int],
    *,
    filter_params: list[tuple[str, str]] | None = None,
    offset: int = 0,
    anchor: str | None = None,
    extra_params: list[tuple[str, object]] | None = None,
) -> RedirectResponse:
    """303 back to a Setup page, carrying the acted-on row ids as
    ``?selected=`` params. The page re-checks those checkboxes so
    the operator clears the selection themselves rather than the
    action silently clearing it (Segment 15F).

    ``filter_params`` carries the active search / status filter
    (empty values dropped) through the action so the operator
    lands back on the same filtered view.

    ``offset`` carries the pager position. Without it a row action on
    page 2 answered with page 1 — the acted-on row was not even in the
    response, so the operator lost their place entirely and no anchor
    could have found the row (19P.1).

    ``extra_params`` carries anything that is not a filter — today only
    ``focus``, which tells the next render to page to a row the caller
    just created rather than answering with page 1 and an anchor naming
    a row that is not there.

    ``anchor`` is the fragment to land on, normally the first acted-on
    row. A bare 303 lands at the top of the document: measured at 821px
    of jump from a mid-table action. Callers that have no row to land on
    (a delete removes them) pass the table card instead. A fragment that
    does not resolve is silently ignored by the browser and lands at the
    top again, so a caller passing ``anchor`` must also ship the
    fallback script that catches a missing target. **All four roster
    pages** do since 19P.3 rung 1 — Reviewers at 19P.1, Observers at
    19P.2, Reviewees and Relationships together at 19P.3. Two of the
    four ship a two-case fallback rather than one: Reviewees,
    Relationships and Reviewers are sortable, so a row can move off the
    restored page under a cookie-held sort as well as drop out of a
    filtered view; Observers is not."""
    params: list[tuple[str, object]] = []
    if filter_params:
        params.extend((key, value) for key, value in filter_params if value)
    if extra_params:
        params.extend(extra_params)
    if offset:
        params.append(("offset", offset))
    params.extend(("selected", i) for i in selected_ids)
    url = base_url if not params else base_url + "?" + urlencode(params)
    if anchor:
        url += "#" + anchor
    return urls.redirect(request, url=url, status_code=status.HTTP_303_SEE_OTHER)


def _row_action_anchor(row_ids: list[int], *, noun: str) -> str:
    """Where a row action lands: the first row it acted on.

    ``noun`` is the singular entity name — ``"reviewer"`` yields
    ``reviewer-row-<id>``, falling back to ``reviewers-table-card``. The
    bare ``+ "s"`` plural holds for all four rosters (reviewer, reviewee,
    observer, relationship) and the table-card ids they already ship.

    A bare 303 lands at the top of the document — measured at 821px of
    jump from a mid-table action (19P.1). Anchoring the table card
    instead only helps when the row is near its top, which is the Add
    case and not the common one.

    With no row to land on, the table card. ``bulk-delete`` passes ``[]``
    by design, since the rows it acted on no longer exist.

    **Two** cases leave the fragment unresolvable, and neither is decided
    here: a row that survives but drops out of a filtered view
    (``Inactivate`` under ``status=active``), and a row that moves to
    another page under the operator's cookie sort — the bulk status
    routes write ``updated_at`` as well as ``status``, so a sort on
    either reorders the row out from under a held ``offset``. Both would
    need the filter and the sort re-run to predict, which is a multi-row
    computation and belongs outside a route handler; the page's fallback
    script catches them instead.

    The delete case is **not** one of them, though this docstring said
    "all three" until 19P.2 rung 1. The fallback script opens with
    ``hash.indexOf("#<noun>-row-") !== 0 -> return``, and a delete
    redirects to the table card, so the script returns on its first line
    and never sees it. The route handles that case; the script handles
    the other two.

    **Two is the generic count, not every page's.** A page whose table
    is not sortable has one — Observers, whose ``<table>`` carries no
    ``data-rrw-sortable``. Each page's own script comment states its
    own; this states the ceiling.

    The same miscount reached `spec/setup_pages.md` and was corrected
    there by 19P.1 rung 4a's cold read. **Two copies survive**, both
    outside this rung's reach: `spec/ui_elements.md` § *Landing
    targets* still reads "three cases", and is on Item 2's `Doc impact`
    for rung 7; `session_reviewers.html`'s own script comment is
    corrected alongside this one.
    """
    if row_ids:
        return f"{noun}-row-{row_ids[0]}"
    return f"{noun}s-table-card"


def _require_reviewer_in_session(
    db: Session, review_session: ReviewSession, reviewer_id: int
) -> Reviewer:
    """Resolve a reviewer by id scoped to the operator's session, or
    404. **Lifted here from ``_setup_reviewers.py`` at 19P.6 rung 1**,
    when the Invitations drill-in was re-keyed from the invitation to
    the reviewer and needed the same lookup: a slice may import from
    ``_shared.py`` and from outside the package, never from a sibling
    slice (``CLAUDE.md``; ``docs/unenforced_conventions.md`` §2.2).

    A plain helper, not a dependency, unlike
    ``_require_instrument_in_session`` below — both call sites already
    hold the session and the id, and converting them would be a change
    to the reviewers slice that this rung has no reason to make."""
    reviewer = db.execute(
        select(Reviewer).where(
            Reviewer.id == reviewer_id,
            Reviewer.session_id == review_session.id,
        )
    ).scalar_one_or_none()
    if reviewer is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND)
    return reviewer


def _require_instrument_in_session(
    instrument_id: int,
    review_session: ReviewSession = Depends(require_session_operator),
    db: Session = Depends(get_db),
) -> tuple[Instrument, ReviewSession]:
    """Resolve an instrument by id scoped to the operator's session,
    or 404. Lifted to ``_shared.py`` in Segment 18N PR 3 so the
    Instruments-page slices (``_instruments.py``,
    ``_instruments_band2.py``, ``_instruments_pagination.py``) can
    all share the same dependency; ``_assignments.py``'s self-review
    toggle uses it too."""
    instrument = db.execute(
        select(Instrument).where(
            Instrument.id == instrument_id,
            Instrument.session_id == review_session.id,
        )
    ).scalar_one_or_none()
    if instrument is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND)
    return instrument, review_session


def _instruments_redirect(
    request: Request, session_id: str, fragment: str | None = None
) -> RedirectResponse:
    """Redirect to the Instruments index, optionally landing on an
    in-page anchor.

    Per-instrument actions (visibility / save / page break) should
    pass ``fragment="instrument-{id}"`` so the
    operator lands on the instrument they were just acting on
    instead of being yanked to the top of the page. Bulk actions
    (accepting / visibility all-on/off) pass no fragment — they
    affect the whole list, so landing at the top is appropriate.

    Lifted to ``_shared.py`` in Segment 18N PR 3 alongside
    ``_require_instrument_in_session``."""
    url = f"/operator/sessions/{session_id}/instruments"
    if fragment:
        url = f"{url}#{fragment}"
    return urls.redirect(request, url=url, status_code=status.HTTP_303_SEE_OTHER)


def directory_or_none(request: Request) -> Directory | None:
    """The directory as the signed-in operator sees it (segment 21F), or
    ``None`` without a delegated token, which checks nothing."""
    try:
        return directory_for(request)
    except GraphError:
        return None


def directory_search_response(directory: Directory | None, q: str) -> JSONResponse:
    """A directory picker's answer (19Z, invite from the directory): up
    to ten people whose name, surname, mail or sign-in name starts with
    ``q``, each with the address a pick fills (the mail, else the UPN).
    ``available`` is false when the directory cannot be asked, and
    ``reason`` then says why. Never cached; not audited (author,
    2026-11-01)."""
    found = directory_accounts.search(directory, q)
    answer: dict[str, object] = {
        "available": found.people is not None,
        "people": [
            {"name": p.name, "mail": p.mail, "upn": p.upn, "address": p.address}
            for p in (found.people or [])
        ],
    }
    if found.reason:
        answer["reason"] = found.reason
    return JSONResponse(answer, headers={"Cache-Control": "no-store"})


def account_resolver(
    request: Request,
) -> Callable[[str], directory_accounts.Account | None]:
    """The single-row add and edit's lookup (segment 21F): one address
    resolved on demand, through the operator's directory if there is one."""
    return directory_accounts.resolver(directory_or_none(request))


#: The roster upload parsers by slot: Quick Setup dispatches through it,
#: and the upload countdown's keys (20H Item 6) parse with the same one.
RosterParser = (
    Callable[[bytes], csv_imports.ParseResult[ReviewerImportRow]]
    | Callable[[bytes], csv_imports.ParseResult[RevieweeImportRow]]
    | Callable[[bytes], csv_imports.ParseResult[ObserverImportRow]]
)

ROSTER_PARSERS: dict[str, RosterParser] = {
    "reviewers": csv_imports.parse_reviewer_csv,
    "reviewees": csv_imports.parse_reviewee_csv,
    "observers": csv_imports.parse_observer_csv,
}


def roster_address(row: object) -> str | None:
    """A parsed roster row's address: a reviewer's or observer's email,
    a reviewee's email or identifier."""
    return getattr(row, "email", None) or getattr(row, "email_or_identifier", None)


# ------------------------------------------------------------------ #
# Session Home render — shared by its GET and the Quick Setup routes'
# refusals (findings O7).
# ------------------------------------------------------------------ #


def render_session_home(
    request: Request,
    db: Session,
    *,
    user: User,
    review_session: ReviewSession,
    quick_setup: views.QuickSetupContext | None = None,
    super_failure: dict[str, str] | None = None,
    prepare_confirm: str | None = None,
    editing: bool = False,
    owners_error: str | None = None,
    http_status: int = status.HTTP_200_OK,
) -> HTMLResponse:
    """Render Session Home.

    Its GET calls this after the scheduled-event observer; the Quick
    Setup routes call it on an existing session to answer a refused
    upload in place, at 422, with ``quick_setup`` carrying the banner
    and the file's own lines, which therefore never ride a URL
    (findings O7). ``quick_setup`` defaults to the card with no banner."""
    setup_rows = views.build_setup_rows(db, review_session)
    workflow_ctx = views.build_workflow_card_context(
        db,
        review_session,
        return_to="home",
        super_failure=super_failure,
        prepare_confirm=prepare_confirm,
    )
    if quick_setup is None:
        quick_setup = views.build_quick_setup_context(db, review_session, user=user)
    # 18R Item 4 Slice 2 (mock-up) — the same schedule input-value
    # prefills the Edit route builds, so the inert Session config card
    # can render filled edit boxes. Reused verbatim; the edit-mode
    # wiring in a later slice consumes them for real.
    session_tz = sessions_service.resolve_session_timezone(review_session)
    return _templates.TemplateResponse(
        request,
        "operator/session_detail.html",
        {
            "user": user,
            "session": review_session,
            "linked": linked_apps.profile_of(review_session),
            "setup_rows": setup_rows,
            "status_pills": views.session_status_pills(db, review_session),
            "has_responses": lifecycle.session_has_responses(db, review_session),
            "quick_setup": quick_setup,
            "session_timezone_label": date_formatting.gmt_offset_zone_label(session_tz),
            # Schedule input-value prefills for the Session config card
            # mock-up (18R Item 4 Slice 2) — mirror the Edit route.
            "scheduled_activate_at_input_value": (
                date_formatting.format_datetime_box(
                    review_session.scheduled_activate_at, session_tz
                )
            ),
            "deadline_input_value": date_formatting.format_datetime_box(
                review_session.deadline, session_tz
            ),
            "responses_release_at_input_value": (
                date_formatting.format_datetime_box(review_session.responses_release_at, session_tz)
            ),
            "responses_release_until_input_value": (
                date_formatting.format_datetime_box(
                    review_session.responses_release_until, session_tz
                )
            ),
            "invite_offsets_input_value": ", ".join(review_session.invite_offsets or []),
            "reminder_offsets_input_value": ", ".join(review_session.reminder_offsets or []),
            # 18R Item 4 — display mode shows each offset + its resolved
            # datetime (invites off Start, reminders off End): a send, or
            # with scheduled email off a due prompt (14F rung 5a).
            "scheduled_send": scheduled_events.scheduled_send_enabled(),
            "invite_offset_rows": views.build_offset_display_rows(
                review_session.scheduled_activate_at,
                review_session.invite_offsets,
                session_tz,
            ),
            "reminder_offset_rows": views.build_offset_display_rows(
                review_session.deadline,
                review_session.reminder_offsets,
                session_tz,
            ),
            # The Owners card: the current owners, and the Add-owner
            # picker's candidates — operators not already owners.
            "config_owners": session_owners.list_owners(db, review_session),
            "config_owner_candidates": (
                session_owners.session_owner_candidates(db, review_session)
            ),
            # 19S Item 9 Part B — the details card's Tags field, shown as a
            # ``.config-value`` when locked and prefilled when editing.
            "session_tag_list": session_tags.tags_for_sessions(db, [review_session.id])[
                review_session.id
            ],
            # 19S Item 7 — the Tags field's typeahead.
            "tag_vocabulary": session_tags.vocabulary_for_user(db, user),
            # Owner add/remove errors, the Owners card's banner
            # (redirected here from the routes; 19S Item 10).
            "owners_error": owners_error,
            # 18R Item 4 Slice 3 — edit-mode wiring for the Session details
            # card. ``config_editing`` is the canonical server state (from
            # ``?editing=1``), gated on the session actually being editable so a
            # stale link on an activated session degrades to display mode. The
            # timezone options + current zone feed the edit-mode timezone
            # datalist; the has-* signals lock the UI-settings checkboxes when a
            # roster has rows (mirrors the Edit page + service-layer guard).
            "config_editing": (
                editing
                and (lifecycle.is_draft(review_session) or lifecycle.is_validated(review_session))
                and not linked_apps.locks(review_session, linked_apps.Lock.SESSION_DETAILS)
            ),
            # Segment 23F — a linked application's session details are its
            # own: the card never unlocks, and Quick Setup gives way to the
            # Linked application card.
            "details_locked": linked_apps.locks(review_session, linked_apps.Lock.SESSION_DETAILS),
            "quick_setup_locked": linked_apps.locks(review_session, linked_apps.Lock.QUICK_SETUP),
            "timezone_options": operator_settings.timezone_options(),
            "current_session_timezone": session_tz,
            "has_relationships": sessions_service._has_relationships(db, review_session.id),
            "has_observers": sessions_service._has_observers(db, review_session.id),
            # 20B — symmetric review turns on only while both rosters
            # are empty, so the box is disabled once either has a row.
            "has_roster_rows": sessions_service.has_roster_rows(db, review_session.id),
            "breadcrumbs": breadcrumbs.operator_session(review_session),
            **workflow_ctx,
        },
        status_code=http_status,
    )
