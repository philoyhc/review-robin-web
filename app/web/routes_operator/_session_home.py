"""Session Home — the per-session detail page + lifecycle / edit /
delete / data-deletion routes that hang off it. Slice 5 of the
major refactor.

Note on ``POST /sessions`` (``create_session``): the create route
is heavily coupled to ``_run_quick_setup_import`` and
``_run_quick_setup_assignments`` (both currently in ``_legacy.py``,
moving to ``_quick_setup.py`` in PR 7). Per the §3.0 "no slice-to-
slice imports" invariant, ``create_session`` stays in ``_legacy.py``
for now and lands in ``_quick_setup.py`` in PR 7 alongside its
helpers. The matching ``GET /sessions/new`` form is a thin
template render with no Quick Setup coupling, so it moves here.

Source ranges in pre-refactor ``routes_operator.py``:
241-525 (excluding 460-525 Validate, which goes to Operations
per §4.1), 2182-2294, 2447-2510.
"""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Form, HTTPException, Query, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import ReviewSession, User
from app.db.session import get_db
from app.logging_config import get_logger
from app.schemas.sessions import SessionCreate
from app.services import (
    date_formatting,
    linked_apps,
    operator_settings,
    permissions,
    responses,
    scheduled_events,
    session_owners,
    session_tags,
    sessions,
    unit_of_work,
    validation,
)
from app.services import session_lifecycle as lifecycle
from app.services.email_identity import normalize_email
from app.web import breadcrumbs, urls, views
from app.web.deps import (
    get_or_create_user,
    request_correlation_id,
    require_session_operator,
    require_sys_admin_or_session_operator,
)
from app.web.routes_operator._shared import (
    _REVERT_RETURN_TO,
    _lifecycle_error_response,
    _redirect_url,
    _require_not_ready,
    _templates,
    observe_scheduled_events_on_load,
    parse_session_deadline,
    render_session_home,
    session_payload_error,
)

log = get_logger(__name__)

router = APIRouter()


@router.get("/sessions/new", response_class=HTMLResponse)
def new_session_form(
    request: Request,
    user: User = Depends(get_or_create_user),
    db: Session = Depends(get_db),
) -> HTMLResponse:
    current_timezone = operator_settings.get_display_timezone(user)
    return _templates.TemplateResponse(
        request,
        "operator/session_new.html",
        {
            "user": user,
            "quick_setup": views.build_new_session_quick_setup_context(db, user),
            "breadcrumbs": breadcrumbs.operator_new_session(),
            "current_timezone": current_timezone,
            "timezone_options": operator_settings.timezone_options(),
            "timezone_sample": date_formatting.format_datetime(datetime.now(UTC), current_timezone),
            # 18G PR 2B: the Create form has no existing session, so the
            # timeline starts empty. The template renders the block
            # only when at least one row is present.
            "schedule_timeline_rows": [],
            # 14E rung 0: the auto-send offset fields, on or off.
            "scheduled_send": scheduled_events.scheduled_send_enabled(),
            # 19S Item 9 Part A — the Owners card's Add-owner picker. The
            # creator is the first owner, so the list is everyone else.
            "new_session_owner_candidates": (session_owners.new_session_owner_candidates(db, user)),
            # 19S Item 7 — the Tags box's typeahead.
            "tag_vocabulary": session_tags.vocabulary_for_user(db, user),
        },
    )


@router.get("/sessions/by-code/{code}", response_model=None)
def session_by_code(
    code: str,
    request: Request,
    user: User = Depends(get_or_create_user),
    db: Session = Depends(get_db),
) -> RedirectResponse:
    """A session's home named by its code, for a linked application that
    knows the code it sent (segment 23J): a redirect for an operator of
    that session, the uniform 404 for anyone else or an unknown code. A
    sys-admin is sent on for a session that exists, where Session Home's
    gate gives them its legible refusal and the adopt door
    (`require_session_operator`); a refusal is logged as that gate logs
    one. A code holding a ``/`` is not reached: the path is one segment."""
    found = sessions.public_id_for_code(db, code)
    if found is not None and permissions.user_can_view_session(db, user, found[0]):
        return urls.redirect(request, f"/operator/sessions/{found[1]}")
    log.warning(
        "permission denied",
        extra={
            "gate": "session_by_code",
            "user_id": user.id,
            "session_id": found[0] if found else None,
            "code": code,
        },
    )
    if found is not None and user.is_sys_admin:
        return urls.redirect(request, f"/operator/sessions/{found[1]}")
    raise HTTPException(status_code=404)


@router.get("/sessions/{session_id}", response_class=HTMLResponse)
def session_detail(
    request: Request,
    quick_setup_error: str | None = Query(default=None),
    quick_setup_reason: str | None = Query(default=None),
    quick_setup_notice: str | None = Query(default=None),
    super_status: str | None = Query(default=None),
    super_button: str | None = Query(default=None),
    super_step: str | None = Query(default=None),
    super_error: str | None = Query(default=None),
    prepare_confirm: str | None = Query(default=None),
    editing: bool = Query(default=False),
    owners_error: str | None = Query(default=None),
    review_session: ReviewSession = Depends(require_session_operator),
    user: User = Depends(get_or_create_user),
    db: Session = Depends(get_db),
) -> HTMLResponse:
    # Lazy observer for scheduled lifecycle events (Segment 18G):
    # fires past-due triggers before rendering.
    observe_scheduled_events_on_load(request, db, [review_session])
    # ``quick_setup_error`` / ``quick_setup_reason`` are codes, not text:
    # only the Create page's refusal redirects here with them, and an
    # unlisted pair shows nothing (findings O7). A refusal on an existing
    # session re-renders this page itself, with the file's lines.
    return render_session_home(
        request,
        db,
        user=user,
        review_session=review_session,
        quick_setup=views.build_quick_setup_context(
            db,
            review_session,
            user=user,
            **views.quick_setup_url_failure(quick_setup_error, quick_setup_reason),
            kept_reviewees=quick_setup_notice == "kept_reviewees",
        ),
        super_failure=views.parse_super_failure(
            super_status, super_step, super_error, super_button
        ),
        prepare_confirm=prepare_confirm,
        editing=editing,
        owners_error=owners_error,
    )


# --- Retired Edit page → Session Home redirect (18R Item 4 Slice 5b) --------
#
# The standalone Edit page and its GET/POST routes were deleted once every
# caller (UI links + tests) moved to Session Home's in-place config card
# (#session-config, edited via ?editing=1) and the shared /config POST route.
# This thin GET redirect preserves any stale ``/edit`` bookmarks; it keeps the
# ``require_session_operator`` gate so a non-owner is refused rather than
# bounced. Since 19F PR 1 that refusal is a **404** for an ordinary non-owner —
# the uniform answer that stops session ids being enumerable — and a 403 only
# for a sys-admin, who is exempt because the Sessions Diagnostics page already
# lists every session by name. (This comment said "still gets 403" until
# 2026-09-08.)
@router.get("/sessions/{session_id}/edit")
def session_edit_redirect(
    request: Request,
    review_session: ReviewSession = Depends(require_session_operator),
) -> RedirectResponse:
    return urls.redirect(
        request,
        url=f"/operator/sessions/{review_session.public_id}?editing=1",
        # 308 (not 301) preserves the GET method and matches the other
        # legacy-URL shim (``/preview`` → operations); audit R11.
        status_code=status.HTTP_308_PERMANENT_REDIRECT,
    )


def _apply_session_config_form(
    *,
    db: Session,
    review_session: ReviewSession,
    user: User,
    name: str,
    code: str,
    description: str | None,
    deadline: str | None,
    scheduled_activate_at: str | None,
    invite_offsets: str | None,
    reminder_offsets: str | None,
    display_timezone: str,
    help_contact: str | None,
    relationships_enabled: bool,
    observers_enabled: bool,
    symmetric_review: bool,
    responses_release_at: str | None,
    responses_release_until: str | None,
    correlation_id: str,
    tz_converted: str = "",
) -> None:
    """Parse + validate + persist the session-config form fields.

    Shared by the (legacy) Edit page POST and the Session Home config-card
    POST (18R Item 4 Slice 3) — both surfaces edit the same scalar
    ``sessions`` columns via ``update_session`` (which never touches
    assignments or responses, so no response-loss ack gate). Raises
    ``HTTPException(422)`` on any field / ordering validation error.
    """
    # The whole save runs under the session lock the scheduled-event
    # observers take: the editability gate is decided on the row re-read
    # under it (findings Bc3, Bc4), so the stored schedule and the
    # sent-entry record are read as they stand and nothing changes them
    # before the schedule is written. Editing session metadata touches
    # only scalar ``sessions`` columns.
    lifecycle.require_editable(db, review_session)
    # A linked application's session details are its own (segment 23F):
    # the card never unlocks, so a post here was not made on this page.
    if linked_apps.locks(review_session, linked_apps.Lock.SESSION_DETAILS):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=linked_apps.off_message(review_session, "Editing the session details"),
        )

    # A code another session holds is refused before anything is
    # written, rather than reaching the unique constraint as a 500.
    try:
        sessions.ensure_code_available(db, code, exclude_session_id=review_session.id)
    except sessions.SessionCodeTakenError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc

    # 18B PR 5: the display timezone is a field of this form. Blank ⇒
    # leave the session's current zone unchanged. An edited datetime box
    # is wall-clock in this zone.
    timezone_name = operator_settings.parse_display_timezone_input(
        display_timezone
    ) or sessions.resolve_session_timezone(review_session)
    if not operator_settings.is_valid_timezone(timezone_name):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"unknown timezone {timezone_name!r}",
        )

    # Each datetime box was seeded with its stored value rendered in the
    # session's current zone. A box still holding that text is read as
    # its stored instant rather than as wall-clock: in the repeated hour
    # after a DST fall-back the text names two instants and the parse
    # picks the first, so every Save would move the value an hour early
    # (findings Cc6). It is re-read from its UTC rendering, so each
    # parser below validates the instant that will be stored, then the
    # stored value itself is kept (seconds included).
    #
    # A zone change keeps the stored instants, and a box the script
    # re-rendered reads its old-zone text as an edit
    # (``sessions.datetime_box_kept``, findings L8).
    seeded_zone = sessions.resolve_session_timezone(review_session)
    converted = sessions.converted_box_names(tz_converted)
    unedited: set[str] = set()

    def _read_as(field: str, raw: str | None, stored: datetime | None) -> tuple[str | None, str]:
        if sessions.datetime_box_kept(
            stored,
            raw,
            seeded_zone=seeded_zone,
            submitted_zone=timezone_name,
            converted=field in converted,
        ):
            unedited.add(field)
            if stored is not None and not date_formatting.in_entry_range(stored):
                # A stored instant nearer the calendar's edge than a box
                # accepts (an older import): kept as it is, not re-read
                # and refused (findings L2, the read of #3109).
                return None, "UTC"
            return date_formatting.format_datetime_local(stored, "UTC"), "UTC"
        return raw, timezone_name

    def _kept(field: str, parsed: datetime | None) -> datetime | None:
        return getattr(review_session, field) if field in unedited else parsed

    deadline_raw, deadline_zone = _read_as("deadline", deadline, review_session.deadline)
    start_raw, start_zone = _read_as(
        "scheduled_activate_at",
        scheduled_activate_at,
        review_session.scheduled_activate_at,
    )
    release_at_raw, release_at_zone = _read_as(
        "responses_release_at",
        responses_release_at,
        review_session.responses_release_at,
    )
    release_until_raw, release_until_zone = _read_as(
        "responses_release_until",
        responses_release_until,
        review_session.responses_release_until,
    )

    parsed_deadline = _kept("deadline", parse_session_deadline(deadline_raw, deadline_zone))

    # A value that aged past its save-time floor after saving "stays
    # put" (``spec/lifecycle.md`` §8.3): an unedited Start, and the
    # stored offsets on an unedited anchor, skip only the lead-time
    # floor, so a rename is never refused over them (findings B4).
    start_unedited = "scheduled_activate_at" in unedited

    # 18G Part 1: optional Start anchor for scheduled activation.
    try:
        parsed_scheduled_activate_at = _kept(
            "scheduled_activate_at",
            scheduled_events.parse_and_validate_scheduled_activate_at(
                start_raw,
                timezone_name=start_zone,
                aged_exempt=start_unedited,
            ),
        )
    except scheduled_events.ScheduledActivateError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc

    # An entry already sent on the anchor the save keeps stays at its
    # position (findings Bc1). Checked before the per-entry rules, so a
    # moved sent entry is named as such rather than as one short of
    # lead time; and a sent entry kept in place, like an aged stored
    # one, skips the lead-time floor.
    # The offsets are validated whether or not scheduled email is on:
    # off, they time the Workflow card's due prompts (14F rung 5a,
    # author 2026-11-06), so an entry is held to the same rules.
    fired_errors = scheduled_events.fired_offset_errors(
        db,
        review_session,
        scheduled_activate_at=parsed_scheduled_activate_at,
        invite_offsets=scheduled_events.split_offsets(invite_offsets),
        deadline=parsed_deadline,
        reminder_offsets=scheduled_events.split_offsets(reminder_offsets),
    )
    if fired_errors:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=fired_errors[0][1],
        )

    # 18G Part 2: optional auto-send invite offsets, validated against
    # the (possibly freshly-edited) Start.
    try:
        parsed_invite_offsets = scheduled_events.parse_and_validate_invite_offsets(
            invite_offsets,
            scheduled_activate_at=parsed_scheduled_activate_at,
            aged_exempt=scheduled_events.offsets_lead_exempt(
                db,
                review_session,
                "invite",
                parsed_scheduled_activate_at,
                anchor_unedited=start_unedited,
            ),
        )
    except scheduled_events.ScheduledActivateError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc

    # 18G Part 3: optional auto-send reminder offsets, validated
    # against the (possibly freshly-edited) deadline.
    try:
        parsed_reminder_offsets = scheduled_events.parse_and_validate_reminder_offsets(
            reminder_offsets,
            deadline=parsed_deadline,
            aged_exempt=scheduled_events.offsets_lead_exempt(
                db,
                review_session,
                "reminder",
                parsed_deadline,
                anchor_unedited="deadline" in unedited,
            ),
        )
    except scheduled_events.ScheduledActivateError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc

    # A pair whose two boxes both still hold their stored values is not
    # checked, as the Settings import skips a pair it supplies neither
    # side of: Close early, then Release, stamps Release-from before
    # End, and a Save that leaves both alone must not be refused over
    # them (findings L6). Passing ``None`` for one side skips the pair.
    def _pair_edited(*fields: str) -> bool:
        return not all(field in unedited for field in fields)

    # Participant-model W14 + S12: Release-responses anchor + close
    # datetime. Until is validated against the (possibly freshly-
    # edited) anchor, unless neither box was edited: an import, or a
    # Revert a year after Stop releasing, can store a window past the
    # 365-day cap (findings L1).
    try:
        parsed_responses_release_at = _kept(
            "responses_release_at",
            scheduled_events.parse_and_validate_responses_release_at(
                release_at_raw, timezone_name=release_at_zone
            ),
        )
        parsed_responses_release_until = _kept(
            "responses_release_until",
            scheduled_events.parse_and_validate_responses_release_until(
                release_until_raw,
                timezone_name=release_until_zone,
                responses_release_at=(
                    parsed_responses_release_at
                    if _pair_edited("responses_release_at", "responses_release_until")
                    else None
                ),
            ),
        )
    except scheduled_events.ScheduledActivateError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc

    # Cross-field datetime ordering: Start < End ≤ Release-from, and
    # with no End, Start < Release-from (findings L3). (Release-until >
    # Release-from is checked inside its own parser.) Runs after every
    # individual parse so the operator gets the field-level error before
    # the ordering error. An unedited pair is skipped (``_pair_edited``
    # above); with no End, Start and Release-from are a pair of their own.
    no_end_pair = parsed_deadline is None and _pair_edited(
        "scheduled_activate_at", "responses_release_at"
    )
    try:
        scheduled_events.validate_schedule_ordering(
            scheduled_activate_at=(
                parsed_scheduled_activate_at
                if _pair_edited("scheduled_activate_at", "deadline") or no_end_pair
                else None
            ),
            deadline=parsed_deadline,
            responses_release_at=(
                parsed_responses_release_at
                if _pair_edited("deadline", "responses_release_at") or no_end_pair
                else None
            ),
        )
    except scheduled_events.ScheduledActivateError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc

    # A linked session's profile turns release and observers off (segment
    # 23E): the card renders their controls disabled, so a value here was
    # not typed into this page.
    if linked_apps.locks(review_session, linked_apps.Lock.RELEASE) and (
        parsed_responses_release_at is not None or parsed_responses_release_until is not None
    ):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=linked_apps.off_message(review_session, "Release"),
        )
    if linked_apps.locks(review_session, linked_apps.Lock.OBSERVERS) and observers_enabled:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=linked_apps.off_message(review_session, "Observers"),
        )
    try:
        payload = SessionCreate(
            name=name,
            code=code,
            description=description or None,
            deadline=parsed_deadline,
            help_contact=help_contact or None,
            scheduled_activate_at=parsed_scheduled_activate_at,
            invite_offsets=parsed_invite_offsets,
            reminder_offsets=parsed_reminder_offsets,
            relationships_enabled=relationships_enabled,
            observers_enabled=observers_enabled,
            symmetric_review=symmetric_review,
            responses_release_at=parsed_responses_release_at,
            responses_release_until=parsed_responses_release_until,
        )
    except ValidationError as exc:
        raise session_payload_error(exc) from exc
    # One commit for the schedule, the details and the zone: each write
    # gates, and the session lock the sent-entry check took must hold
    # until the lists it checked are written, so a refusal at the zone's
    # gate cannot follow a committed schedule (findings Bc3, Bc4).
    with unit_of_work.atomic(db):
        sessions.update_session(
            db,
            review_session=review_session,
            user=user,
            payload=payload,
            correlation_id=correlation_id,
        )
        sessions.set_session_display_timezone(
            db,
            review_session=review_session,
            user=user,
            timezone_name=timezone_name,
            correlation_id=correlation_id,
        )


@router.post("/sessions/{session_id}/config")
def session_config_submit(
    request: Request,
    name: str = Form(...),
    code: str = Form(...),
    description: str | None = Form(default=None),
    deadline: str | None = Form(default=None),
    scheduled_activate_at: str | None = Form(default=None),
    invite_offsets: str | None = Form(default=None),
    reminder_offsets: str | None = Form(default=None),
    display_timezone: str = Form(default=""),
    help_contact: str | None = Form(default=None),
    relationships_enabled: bool = Form(default=False),
    observers_enabled: bool = Form(default=False),
    symmetric_review: bool = Form(default=False),
    responses_release_at: str | None = Form(default=None),
    responses_release_until: str | None = Form(default=None),
    tags: str = Form(default=""),
    tags_present: str = Form(default=""),
    tz_converted: str = Form(default=""),
    review_session: ReviewSession = Depends(require_session_operator),
    user: User = Depends(get_or_create_user),
    db: Session = Depends(get_db),
) -> RedirectResponse:
    """18R Item 4 Slice 3 — Save from the Session Home config card.

    Same persistence path as the Edit page POST (shared helper), and
    redirects back to Session Home **still unlocked** (``?editing=1``):
    Save only saves, and the card's Lock is what locks it (19U Item 4,
    author's ruling 2026-10-08). The operator saves in place instead of
    hopping to a child page.
    """
    # One correlation id for the whole save, so the config events and the
    # tag events it produces group as one request (``request_correlation_id``
    # mints a fresh id per call).
    correlation_id = request_correlation_id()
    _apply_session_config_form(
        db=db,
        review_session=review_session,
        user=user,
        name=name,
        code=code,
        description=description,
        deadline=deadline,
        scheduled_activate_at=scheduled_activate_at,
        invite_offsets=invite_offsets,
        reminder_offsets=reminder_offsets,
        display_timezone=display_timezone,
        help_contact=help_contact,
        relationships_enabled=relationships_enabled,
        observers_enabled=observers_enabled,
        symmetric_review=symmetric_review,
        responses_release_at=responses_release_at,
        responses_release_until=responses_release_until,
        correlation_id=correlation_id,
        tz_converted=tz_converted,
    )
    # 19S Item 9 Part B — the card's Tags field, written after the config
    # apply so a rejected save writes no tags either. An emptied box
    # clears the tags, as the lobby's row expander does. FastAPI hands an
    # absent form value and an empty one to ``tags`` identically, so the
    # card also posts a ``tags_present`` marker, and only a request
    # carrying it writes tags: a page rendered before the field existed
    # must not clear every tag on its first Save. ``set_tags`` diffs, so
    # a save that leaves the box untouched emits no tag events.
    if tags_present:
        session_tags.set_tags(
            db,
            review_session=review_session,
            user=user,
            tags=tags.split(","),
            correlation_id=correlation_id,
        )
    return urls.redirect(
        request,
        # No ``#session-config``: the page's own script restores the
        # operator's scroll position, and a fragment would scroll the
        # card's top edge into view first (19U Item 4).
        url=f"/operator/sessions/{review_session.public_id}?editing=1",
        status_code=status.HTTP_303_SEE_OTHER,
    )


@router.post("/sessions/{session_id}/delete-data")
def session_delete_data(
    request: Request,
    confirm: str | None = Form(default=None),
    review_session: ReviewSession = Depends(require_session_operator),
    user: User = Depends(get_or_create_user),
    db: Session = Depends(get_db),
) -> RedirectResponse:
    _require_not_ready(review_session)
    if confirm != "true":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="confirm checkbox required",
        )
    responses.delete_all_for_session(
        db,
        review_session=review_session,
        user=user,
        correlation_id=request_correlation_id(),
    )
    return urls.redirect(
        request,
        url=f"/operator/sessions/{review_session.public_id}",
        status_code=status.HTTP_303_SEE_OTHER,
    )


@router.post("/sessions/{session_id}/unlink")
def session_unlink(
    request: Request,
    review_session: ReviewSession = Depends(require_session_operator),
    user: User = Depends(get_or_create_user),
    db: Session = Depends(get_db),
) -> RedirectResponse:
    """Segment 23E: make a linked session native, audited."""
    linked_apps.unlink(
        db, review_session=review_session, user=user, correlation_id=request_correlation_id()
    )
    return urls.redirect(
        request,
        url=f"/operator/sessions/{review_session.public_id}",
        status_code=status.HTTP_303_SEE_OTHER,
    )


@router.post("/sessions/{session_id}/delete")
def session_delete(
    request: Request,
    confirm: str | None = Form(default=None),
    review_session: ReviewSession = Depends(require_session_operator),
    user: User = Depends(get_or_create_user),
    db: Session = Depends(get_db),
) -> RedirectResponse:
    _require_not_ready(review_session)
    if confirm != "true":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="confirm checkbox required",
        )
    sessions.delete_session(
        db,
        review_session=review_session,
        user=user,
        correlation_id=request_correlation_id(),
    )
    return urls.redirect(
        request,
        url="/operator/sessions",
        status_code=status.HTTP_303_SEE_OTHER,
    )


@router.post("/sessions/{session_id}/activate")
def session_activate(
    request: Request,
    acknowledge_warnings: str | None = Form(default=None),
    return_to: str | None = Form(default=None),
    review_session: ReviewSession = Depends(require_session_operator),
    user: User = Depends(get_or_create_user),
    db: Session = Depends(get_db),
) -> RedirectResponse:
    issues = validation.validate_session_setup(db, review_session)
    report = lifecycle.build_readiness_report(issues)
    try:
        lifecycle.activate_session(
            db,
            review_session=review_session,
            user=user,
            report=report,
            acknowledge_warnings=acknowledge_warnings == "true",
            correlation_id=request_correlation_id(),
        )
    except lifecycle.LifecycleError as exc:
        # Align with the Workflow-card ``/workflow/activate`` failure
        # UX: bounce to the Session Home flash banner (via the shared
        # ``_redirect_url``) rather than raising an error page, so an
        # activation failure looks the same from either activate button
        # (audit R2).
        return urls.redirect(
            request,
            url=_redirect_url(
                review_session.public_id,
                return_to,
                super_status="failed",
                super_button="activate",
                super_step="activate",
                super_error=exc.code,
            ),
            status_code=status.HTTP_303_SEE_OTHER,
        )
    target = f"/operator/sessions/{review_session.public_id}"
    if return_to in _REVERT_RETURN_TO:
        target = f"{target}/{return_to}"
    return urls.redirect(
        request,
        url=target,
        status_code=status.HTTP_303_SEE_OTHER,
    )


@router.post("/sessions/{session_id}/revert")
def session_revert_to_draft(
    request: Request,
    confirm: str | None = Form(default=None),
    return_to: str | None = Form(default=None),
    reopen_closed_early: str | None = Form(default=None),
    review_session: ReviewSession = Depends(require_session_operator),
    user: User = Depends(get_or_create_user),
    db: Session = Depends(get_db),
) -> RedirectResponse:
    try:
        lifecycle.operator_revert(
            db,
            review_session=review_session,
            user=user,
            confirm=confirm == "true",
            correlation_id=request_correlation_id(),
            reopen_closed_early=reopen_closed_early == "true",
        )
    except lifecycle.LifecycleError as exc:
        raise _lifecycle_error_response(exc) from exc
    target = f"/operator/sessions/{review_session.public_id}"
    if return_to in _REVERT_RETURN_TO:
        target = f"{target}/{return_to}"
    return urls.redirect(
        request,
        url=target,
        status_code=status.HTTP_303_SEE_OTHER,
    )


# --- Per-session owner management (Segment 16B PR 2) ----------------------


def _owners_redirect_url(session_id: str, error_code: str | None = None) -> str:
    # Owner add/remove land back on Session Home's Owners card. 19S Item
    # 10 moved it out of the details card, so no ``?editing=1``: the
    # card is editable without unlocking the details.
    if error_code:
        from urllib.parse import quote

        # Anchor stays at the end; the query param sits before the #.
        return (
            f"/operator/sessions/{session_id}?owners_error={quote(error_code, safe='')}#owners-card"
        )
    return f"/operator/sessions/{session_id}#owners-card"


@router.post("/sessions/{session_id}/owners/add")
def session_owners_add(
    request: Request,
    target_email: str = Form(...),
    review_session: ReviewSession = Depends(require_sys_admin_or_session_operator),
    actor: User = Depends(get_or_create_user),
    db: Session = Depends(get_db),
) -> RedirectResponse:
    from sqlalchemy import func as sa_func

    target = db.execute(
        select(User).where(sa_func.lower(User.email) == normalize_email(target_email))
    ).scalar_one_or_none()
    if target is None:
        return urls.redirect(
            request,
            url=_owners_redirect_url(review_session.public_id, "not_in_workspace"),
            status_code=status.HTTP_303_SEE_OTHER,
        )
    # Segment 18S Item 3 — self-only for the relaxed (non-owner sys-admin)
    # path. A sys-admin who isn't a session operator reaches this route via
    # the ``require_sys_admin_or_session_operator`` bypass; they may add
    # **only themselves** (the audited self-add bootstrap). Adding anyone
    # else requires being an owner first. A real session operator (owner)
    # is unaffected and may add anyone.
    if (
        not permissions.user_can_view_session(db, actor, review_session.id)
        and target.id != actor.id
    ):
        return urls.redirect(
            request,
            url=_owners_redirect_url(review_session.public_id, "self_only"),
            status_code=status.HTTP_303_SEE_OTHER,
        )
    try:
        session_owners.add_owner(
            db,
            review_session=review_session,
            actor=actor,
            target=target,
            correlation_id=request_correlation_id(),
        )
    except session_owners.OwnerOperationError as exc:
        return urls.redirect(
            request,
            url=_owners_redirect_url(review_session.public_id, exc.code),
            status_code=status.HTTP_303_SEE_OTHER,
        )
    return urls.redirect(
        request,
        url=_owners_redirect_url(review_session.public_id),
        status_code=status.HTTP_303_SEE_OTHER,
    )


@router.post("/sessions/{session_id}/owners/{user_id}/remove")
def session_owners_remove(
    request: Request,
    user_id: int,
    review_session: ReviewSession = Depends(require_session_operator),
    actor: User = Depends(get_or_create_user),
    db: Session = Depends(get_db),
) -> RedirectResponse:
    target = db.execute(select(User).where(User.id == user_id)).scalar_one_or_none()
    if target is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND)
    try:
        session_owners.remove_owner(
            db,
            review_session=review_session,
            actor=actor,
            target=target,
            correlation_id=request_correlation_id(),
        )
    except session_owners.OwnerOperationError as exc:
        # last_owner / not_owner both fall through here.
        status_code = (
            status.HTTP_409_CONFLICT if exc.code == "last_owner" else status.HTTP_303_SEE_OTHER
        )
        if status_code == status.HTTP_409_CONFLICT:
            raise HTTPException(status_code=status_code, detail=exc.message) from exc
        return urls.redirect(
            request,
            url=_owners_redirect_url(review_session.public_id, exc.code),
            status_code=status.HTTP_303_SEE_OTHER,
        )
    # Removing yourself leaves Session Home a 404 for you, so land on the
    # sessions lobby instead (19S Item 10, author's ruling).
    if target.id == actor.id:
        return urls.redirect(
            request, url="/operator/sessions", status_code=status.HTTP_303_SEE_OTHER
        )
    return urls.redirect(
        request,
        url=_owners_redirect_url(review_session.public_id),
        status_code=status.HTTP_303_SEE_OTHER,
    )
