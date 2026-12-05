"""Workflow card context builder — shared by every Operations-row
page that renders ``operator/partials/next_action_card.html``.

After PR 5 of ``spec/workflow_card.md`` A.8, every Operations-row
page route (Assignments today; Validate / Previews / Invitations /
Responses incoming in PRs 6+) builds its template context by
calling ``build_workflow_card_context(...)`` and merging the
returned dict into its page-specific context. The card partial
expects every key in the returned dict to be present.

The builder owns:

- the lifecycle convenience booleans
  (``is_draft`` / ``is_validated`` / ``is_ready``);
- the workflow-card state predicates
  (``is_setup_empty``);
- the readiness summary + per-issue breakdown
  (``validation_summary`` / ``validation_issues_by_severity``);
- the invitation lifecycle flags
  (``invitations_generated`` / ``invitations_sent``);
- the setup-completion checklist for State 1
  (``setup_checklist``);
- the super-button failure banner state (``super_failure``);
- the ``return_to`` slug each Operations-row page uses to land
  the workflow card's POSTs back on itself
  (``next_action_return_to``).

The builder is read-only. It once flipped ``draft → validated`` on
the Assignments page's ``?validated=1`` entry path; no page linked
there, and the path was retired (2026-10-02, findings B15) — the
Workflow card's Prepare is how a session is validated.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import AuditEvent, ReviewSession
from app.json_shapes import json_list, json_object
from app.schemas.validation import ValidationIssue
from app.services import (
    assignments,
    close_again,
    csv_imports,
    date_formatting,
    due_actions,
    email_dispatch,
    invitations,
    linked_apps,
    scheduled_events,
    validation,
)
from app.services import instruments as instruments_service
from app.services import session_lifecycle as lifecycle
from app.services import (
    sessions as sessions_service,
)


def build_workflow_card_context(
    db: Session,
    review_session: ReviewSession,
    *,
    return_to: str,
    issues: list[ValidationIssue] | None = None,
    super_failure: dict[str, str] | None = None,
    prepare_confirm: str | None = None,
) -> dict[str, Any]:
    """Build the dict of context keys consumed by the Workflow card.

    ``return_to`` is the operations-row slug for the calling page
    (e.g. ``"assignments"`` / ``"validate"`` / ``"invitations"`` /
    ``"responses"``). It flows into the partial
    as ``next_action_return_to`` and drives the hidden ``return_to``
    field on every workflow-card form so the post-action redirect
    lands back on the same page.

    ``issues`` is a readiness issue list the caller has already
    built **in this same request**, passed in so the builder does not
    run ``validate_session_setup`` a second time. Only the Validate
    route passes it, because it is the only page that needs the issue
    list for its own body as well as for the card; every other caller
    leaves it ``None`` and the builder runs the orchestrator itself.
    It is a per-request hand-off, never a cache: a list built by an
    earlier request would let the card report a roster the operator
    has since changed.

    ``prepare_confirm`` (the page's ``?prepare_confirm=responses``
    entry path, 18F) is the Prepare-button's saved-response detour:
    when set to ``"responses"``, the builder dry-runs the reconcile
    via ``assignments.reconcile_impact`` and — if a run would delete
    one or more responses — returns a ``prepare_confirm`` dict
    carrying ``responses_lost`` / ``responses_deleted`` /
    ``group_responses_cleared`` / ``deleted_pairs`` so the card renders
    its confirmation block.
    """
    reviewer_count = csv_imports.existing_reviewer_count(db, review_session.id)
    reviewee_count = csv_imports.existing_reviewee_count(db, review_session.id)
    # Wave 4 PR 2 — switched from a rule-set-centric check to
    # ``has_unconfigured``: a NULL rule_set_id is fine (Generate uses
    # Full Matrix once the Links are set). Since the Wave 5 "Not set" gate, an instrument also
    # needs all three Band 1 links set (``band1_touched_links``) as
    # well as a visible response field. The old helper it replaced kept
    # a docstring claiming this card still drove it, and has since been
    # deleted as dead
    # (``guide/archive/findings_2026-09-13_spec_discrepancies.md`` NF-17).
    has_unconfigured = instruments_service.has_unconfigured(db, review_session.id)
    is_draft = lifecycle.is_draft(review_session)
    is_validated = lifecycle.is_validated(review_session)
    is_ready = lifecycle.is_ready(review_session)
    is_expired = lifecycle.is_expired(review_session)

    validation_summary: dict[str, object] | None = None
    validation_issues_by_severity: dict[str, list[ValidationIssue]] = {
        "errors": [],
        "warnings": [],
        "info": [],
    }
    if is_validated:
        run_issues = (
            validation.validate_session_setup(db, review_session) if issues is None else issues
        )
        report = lifecycle.build_readiness_report(run_issues)
        validation_summary = {
            "error_count": len(report.errors),
            "warning_count": len(report.warnings),
            "info_count": len(report.info),
            "can_activate": report.can_activate and is_validated,
            "needs_acknowledge": report.has_non_blocking_findings,
        }
        validation_issues_by_severity = {
            "errors": report.errors,
            "warnings": report.warnings,
            "info": report.info,
        }

    if super_failure is not None and super_failure.get("button") == "close_again":
        super_failure = _with_first_close_again_error(db, review_session, super_failure)
    elif super_failure is not None and super_failure.get("step") == "validate":
        super_failure = _with_first_validation_error(
            db,
            review_session,
            super_failure,
            errors=validation_issues_by_severity["errors"] if is_validated else None,
        )

    is_setup_empty = is_draft and (reviewer_count == 0 or reviewee_count == 0 or has_unconfigured)

    prepare_confirm_ctx: dict[str, int] | None = None
    if prepare_confirm == "responses" and lifecycle.session_has_responses(db, review_session):
        try:
            impact = assignments.reconcile_impact(db, review_session)
        except ValueError:
            # A rule set the dry-run can't load: no confirmation to show,
            # and the pages name the instrument (findings E4).
            impact = None
        if impact is not None and impact.responses_lost > 0:
            prepare_confirm_ctx = {
                "responses_lost": impact.responses_lost,
                "responses_deleted": impact.responses_deleted,
                "group_responses_cleared": impact.group_responses_cleared,
                "deleted_pairs": impact.deleted,
            }

    is_archived = lifecycle.is_archived(review_session)
    response_release_window_open = lifecycle.is_response_release_window_open(review_session)
    # Single-row Workflow card (2026-06-03 redesign). Every state
    # surfaces ≤ 4 live buttons; inactive buttons are hidden, not
    # rendered as disabled greys. Each visible button fills 25%
    # of the row's width via the grid layout in base.html. Pruning
    # rules:
    # - Send invites hides once invitations are sent;
    # - Release / Stop share a slot, mutually exclusive on
    #   ``is_response_release_window_open``;
    # - Archive surfaces only once the session is ``expired``.
    invitations_generated = invitations.has_invitations(db, review_session.id)
    invitations_sent = invitations.has_sent_invitations(db, review_session.id)
    revert_visible = is_validated or is_ready or is_expired
    prepare_visible = (is_draft and not is_setup_empty) or is_validated
    # `create_invites_visible` retired at 19Q Item 2 rung 3 — Prepare
    # creates the invitations now, so there is no separate button to
    # show or hide. `invitations_generated` stays: it still gates
    # Send invites below, and a clean Prepare can leave it False when
    # no reviewer is eligible.
    send_invites_visible = (
        (is_validated or is_ready) and invitations_generated and not invitations_sent
    )
    activate_visible = is_validated
    send_reminders_visible = is_ready and invitations_sent
    # A linked application that sends its own email (segment 23F): neither
    # bulk send is offered.
    if linked_apps.locks(review_session, linked_apps.Lock.EMAIL):
        send_invites_visible = send_reminders_visible = False
    close_visible = is_ready
    # Segment 20V: a Draft session that has run returns to Closed.
    close_again_visible = close_again.offered(review_session)
    # Release / Stop release stay inert pre-close: the operator
    # only takes the manual release shortcut after a session has
    # closed or hit its deadline (is_expired). Gating on
    # is_expired (rather than the earlier is_ready ∨ is_expired)
    # keeps the ≤4-visible-button budget in ready states (Revert
    # + Send invites / reminders + Close + Release would have
    # been 4 already, leaving no room for Stop on top of a
    # backdated release_at) and matches the spec narrative —
    # responses are released *because the session is over*.
    # A linked session's application shows results in Review Robin's
    # place (segment 23E): neither release action is offered.
    release_off = linked_apps.locks(review_session, linked_apps.Lock.RELEASE)
    release_responses_visible = (
        is_expired and not is_archived and not response_release_window_open and not release_off
    )
    stop_release_visible = (
        response_release_window_open and is_expired and not is_archived and not release_off
    )
    archive_visible = is_expired
    return {
        "is_draft": is_draft,
        "is_validated": is_validated,
        "is_ready": is_ready,
        "is_expired": is_expired,
        "is_archived": is_archived,
        "revert_visible": revert_visible,
        "prepare_visible": prepare_visible,
        "send_invites_visible": send_invites_visible,
        # 14F rung 3a: with bulk email off the two bulk buttons render
        # disabled, and the card says why.
        "bulk_send_enabled": email_dispatch.bulk_send_enabled(),
        "bulk_off_line": email_dispatch.BULK_OFF_LINE,
        "activate_visible": activate_visible,
        "send_reminders_visible": send_reminders_visible,
        "close_visible": close_visible,
        "close_again_visible": close_again_visible,
        "close_again_confirm": (
            close_again.RELEASE_WARNING
            if close_again_visible and close_again.releases_at_once(review_session)
            else ""
        ),
        "release_responses_visible": release_responses_visible,
        "stop_release_visible": stop_release_visible,
        "archive_visible": archive_visible,
        "is_setup_empty": is_setup_empty,
        "invitations_generated": invitations_generated,
        "invitations_sent": invitations_sent,
        "validation_summary": validation_summary,
        "validation_issues_by_severity": validation_issues_by_severity,
        "setup_checklist": {
            "reviewers_ok": reviewer_count > 0,
            "reviewees_ok": reviewee_count > 0,
            "instruments_configured_ok": not has_unconfigured,
        },
        "super_failure": super_failure,
        "prepare_confirm": prepare_confirm_ctx,
        "scheduled_activation_caption": build_scheduled_activation_caption(db, review_session),
        "manual_activate_cancellation": build_manual_activate_cancellation(review_session),
        "auto_send_invites_caption": build_auto_send_invites_caption(db, review_session),
        "auto_send_reminders_caption": build_auto_send_reminders_caption(db, review_session),
        "due_lines": build_due_lines(db, review_session),
        "next_action_return_to": return_to,
    }


def build_due_lines(db: Session, review_session: ReviewSession) -> list[dict[str, Any]]:
    """The Workflow card's due prompts (14F rung 5b): one line per due
    entry, with the count left to act on, while scheduled email is off.
    Each carries what *Mark as done* posts back."""
    session_tz = sessions_service.resolve_session_timezone(review_session)
    lines: list[dict[str, Any]] = []
    # Nothing is due where a linked application sends the email (23F):
    # ``due_actions`` answers that, for the lobby's Due pill as for this.
    for action in due_actions.due_actions(db, review_session):
        when = date_formatting.format_datetime(action.due_at, session_tz)
        n = action.count
        if action.kind == "invite":
            text = f"Invitations due ({action.offset} from Start, {when}): {n} not yet sent."
        else:
            text = (
                f"Reminders due ({action.offset} from End, {when}): "
                f"{n} reviewer{'' if n == 1 else 's'} not finished."
            )
        lines.append(
            {
                "kind": action.kind,
                "offset_index": action.offset_index,
                # What Mark as done posts back, so a stale page cannot
                # mark the entry now at that position (Codex on #3668).
                "offset": action.offset,
                "anchor_at": action.anchor_at.isoformat(),
                "text": text,
            }
        )
    return lines


def build_scheduled_activation_caption(
    db: Session,
    review_session: ReviewSession,
) -> dict[str, str] | None:
    """Return the Workflow card right-column caption for the scheduled
    activation (Segment 18G Part 1), or ``None`` when there's nothing
    to show.

    Per the Part 1 plan section in
    ``guide/segment_18G_scheduled_events.md`` (and the matching table
    in ``spec/workflow_card.md``):

    +-----------+------------------------+-----------------------------+
    | Status    | scheduled_activate_at  | Caption                     |
    +===========+========================+=============================+
    | draft     | unset                  | (none)                      |
    | draft     | future                 | amber-warning               |
    | draft     | past (last audit       | amber-grey skipped notice   |
    |           |   was skip / failed)   |                             |
    | validated | unset                  | (none)                      |
    | validated | future                 | green calm                  |
    | ready     | (any — moot)           | (none — handled by status)  |
    +-----------+------------------------+-----------------------------+

    The "skipped" branch is read from the audit log: when there's a
    recent ``session.scheduled_activation_skipped`` or
    ``session.scheduled_activation_failed_persistent`` event AND no
    operator-initiated audit has occurred since, we surface the
    skip caption (one-shot per the Part 1 contract).
    """
    if lifecycle.is_ready(review_session):
        return None

    session_tz = sessions_service.resolve_session_timezone(review_session)

    if review_session.scheduled_activate_at is not None:
        when_text = date_formatting.format_datetime(
            review_session.scheduled_activate_at, session_tz
        )
        if lifecycle.is_validated(review_session):
            return {
                "tone": "green",
                "text": (
                    f"System will auto-activate at {when_text}. You can also click Activate now."
                ),
            }
        # draft + scheduled in future → amber warning. (A past schedule
        # without a skip audit is unusual — could be just-now-due; the
        # caption still tells the operator to Prepare before the
        # observer fires.)
        return {
            "tone": "amber-warning",
            "text": (
                f"Scheduled activation at {when_text} — currently "
                f"inactive: Prepare session before then or the schedule "
                f"will skip."
            ),
        }

    # No schedule set. Surface a skipped / failed notice if the most
    # recent audit row for this session is a 18G Part 1 skip/fail.
    latest = db.execute(
        select(AuditEvent)
        .where(AuditEvent.session_id == review_session.id)
        .order_by(AuditEvent.id.desc())
        .limit(1)
    ).scalar_one_or_none()
    if latest is None:
        return None
    skip_types = {
        "session.scheduled_activation_skipped",
        "session.scheduled_activation_failed_persistent",
    }
    if latest.event_type not in skip_types:
        return None
    detail = json_object(latest.detail or {})
    context = json_object(detail.get("context", {})) if detail is not None else None
    scheduled_at_iso = context.get("scheduled_at") if context is not None else None
    when_text = "unknown"
    # The emitter writes an ISO string; any other shape reads as unknown,
    # as an unparseable string does (segment 22F, ruling 3).
    if isinstance(scheduled_at_iso, str) and scheduled_at_iso:
        try:
            parsed = datetime.fromisoformat(scheduled_at_iso)
        except ValueError:
            parsed = None
        if parsed is not None:
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=UTC)
            when_text = date_formatting.format_datetime(parsed, session_tz)
    reason = detail.get("reason", "unknown") if detail is not None else "unknown"
    headline = (
        "Scheduled activation"
        if latest.event_type.endswith("skipped")
        else "Scheduled activation gave up"
    )
    return {
        "tone": "amber-grey",
        "text": (f"{headline} at {when_text} — reason: {reason}."),
    }


SUPER_ERROR_MESSAGES: dict[str, str] = {
    "not_editable": "Session can't be edited from its current state.",
    "has_errors": "Validation reported errors. The Validate page lists them.",
    "already_active": "Session is already activated.",
    "not_validated": "Run Prepare session before activating.",
    "needs_acknowledge": "Activation requires acknowledging the warnings.",
    "not_ready": "Session must be activated before it can be closed.",
    "not_draft": "Close again is available only while the session is in Draft.",
    "never_ran": "Close again needs a session that has been activated before.",
    "close_again_blocked": "Close again found something to fix first.",
    "end_ahead": "Close again is for a session whose End has passed: this one's is still ahead.",
    "archived_release": "Archived sessions can't have responses released.",
    "archived_stop_release": "Archived sessions can't have releases stopped.",
    "open_release": "Responses can be released only once the session is closed.",
    "open_stop_release": "A release can be stopped only once the session is closed.",
    "linked_release": "Release is off: the session is linked to another application.",
}
"""The failure banner's second line, by the ``super_error`` code the
workflow routes redirect with. The URL carries the code and never the
sentence, so a link cannot put its own words on the card; an unlisted
code shows no line (findings O7). The lifecycle refusals reuse their
``LifecycleError.code``; a failure with no listed code (an unexpected
``ValueError``) shows the headline alone, and its message stays in the
run's ``session.workflow_run_failed`` event."""


def _with_first_validation_error(
    db: Session,
    review_session: ReviewSession,
    super_failure: dict[str, str],
    *,
    errors: list[ValidationIssue] | None = None,
) -> dict[str, str]:
    """Quote the first validation error on a failed Prepare (author,
    2026-12-05), so the card says why without a trip to the Validate
    page. Re-run here, never carried in the URL: the redirect carries a
    code and never a sentence (findings O7), and this reads the setup as
    it is now. With no error left (fixed since), the line is unchanged."""
    if errors is None:
        errors = lifecycle.build_readiness_report(
            validation.validate_session_setup(db, review_session)
        ).errors
    if not errors:
        return super_failure
    more = len(errors) - 1
    return {
        **super_failure,
        "first_error": errors[0].message,
        "more_errors": str(more) if more else "",
    }


def _with_first_close_again_error(
    db: Session, review_session: ReviewSession, super_failure: dict[str, str]
) -> dict[str, str]:
    """*Close again*'s refusal (segment 20V) quotes what stops it now:
    validation without the past-End rule, then stale assignments
    (:func:`close_again.blocking_errors`), never the URL."""
    if super_failure.get("step") != "validate":
        return super_failure
    errors = close_again.blocking_errors(db, review_session)
    if not errors:
        return super_failure
    more = len(errors) - 1
    return {
        **super_failure,
        "first_error": errors[0],
        "more_errors": str(more) if more else "",
        # Not the Validate page: it lists the past End this ignores and
        # shows stale assignments as a warning (cold read, 20V rung 3).
        "more_unlinked": "1",
    }


def parse_super_failure(
    super_status: str | None,
    super_step: str | None,
    super_error: str | None,
    super_button: str | None = None,
) -> dict[str, str] | None:
    """Convert a workflow button's redirect failure params into the
    ``super_failure`` dict the partial expects (or ``None`` when
    the URL doesn't carry a failure signal). ``super_button`` is one
    of ``"prepare"``, ``"activate"``, ``"close"``,
    ``"release_responses"``, ``"stop_release"`` or ``"close_again"``
    (segment 20V) — the six the workflow routes pass. When absent (a legacy URL from before 18F
    Part 1 carried the slot), it falls back to ``"prepare"`` for
    ``generate`` / ``validate`` steps and ``"activate"`` for
    ``activate``; that inference covers only the two buttons that
    existed then, which is why the slot is passed explicitly now."""
    if super_status != "failed":
        return None
    step = super_step or "unknown"
    button = super_button
    if not button:
        if step in {"generate", "validate"}:
            button = "prepare"
        elif step == "activate":
            button = "activate"
        else:
            button = "prepare"
    return {
        "button": button,
        "step": step,
        "error": SUPER_ERROR_MESSAGES.get(super_error or "", ""),
    }


__all__ = [
    "build_workflow_card_context",
    "parse_super_failure",
]


def build_schedule_timeline(
    review_session: ReviewSession,
    session_timezone: str,
) -> list[dict[str, str]]:
    """Resolve every set anchor + offset on the session into a
    chronologically-sorted list of timeline rows for the Create /
    Edit Schedule timeline preview block (Segment 18G PR 2B).

    Each row is ``{"at": "<localized date/time>", "label": "<event>"}``.
    Returns ``[]`` when neither ``scheduled_activate_at`` nor any
    ``invite_offsets`` entry resolves.

    Rows so far:

    - Auto-send invites (one row per resolved ``invite_offsets`` entry)
    - Session activates (``scheduled_activate_at``)
    - Auto-send reminders (one row per resolved ``reminder_offsets`` entry)
    - Session ends (``deadline``)

    Parts 4 / 5 will extend this list with their own entries
    (auto-archive, retention purge) so the timeline gradually becomes
    the full session-lifecycle visualisation.
    """
    rows: list[tuple[datetime, str]] = []
    send = scheduled_events.scheduled_send_enabled()
    anchor = review_session.scheduled_activate_at
    if anchor is not None:
        anchor_aware = anchor if anchor.tzinfo else anchor.replace(tzinfo=UTC)
        rows.append((anchor_aware, "Session activates (Start)"))
        # Auto-send off (14E rung 0): no auto-send row is shown.
        offsets = json_list((review_session.invite_offsets or []) if send else [])
        if offsets is not None:
            for entry in offsets:
                if not isinstance(entry, str):
                    continue
                try:
                    delta = scheduled_events.parse_iso_duration(entry)
                except (ValueError, AttributeError):
                    continue
                rows.append(
                    (
                        anchor_aware + delta,
                        f"Auto-send invites ({entry})",
                    )
                )
    deadline = review_session.deadline
    if deadline is not None:
        deadline_aware = deadline if deadline.tzinfo else deadline.replace(tzinfo=UTC)
        rows.append((deadline_aware, "Session ends (End)"))
        reminder_offsets = json_list((review_session.reminder_offsets or []) if send else [])
        if reminder_offsets is not None:
            for entry in reminder_offsets:
                if not isinstance(entry, str):
                    continue
                try:
                    delta = scheduled_events.parse_iso_duration(entry)
                except (ValueError, AttributeError):
                    continue
                rows.append(
                    (
                        deadline_aware + delta,
                        f"Auto-send reminders ({entry})",
                    )
                )
    rows.sort(key=lambda row: row[0])
    return [
        {
            "at": date_formatting.format_datetime(at, session_timezone),
            "label": label,
        }
        for at, label in rows
    ]


def build_offset_display_rows(
    anchor: datetime | None,
    offsets: object,
    session_timezone: str,
) -> list[dict[str, str]]:
    """Resolve each ISO-8601 offset string in ``offsets`` against
    ``anchor`` into a localized send datetime, for the Session config
    card's display mode (invite offsets vs Start; reminder offsets vs
    End). Returns ``[{"offset": "<str>", "at": "<localized or ''>"}]`` —
    ``at`` is empty when the anchor is unset or the offset can't be
    parsed (the offset still shows). Mirrors the resolution
    ``build_schedule_timeline`` does for the same list columns.
    """
    rows: list[dict[str, str]] = []
    entries = json_list(offsets)
    if entries is None:
        return rows
    anchor_aware = None
    if anchor is not None:
        anchor_aware = anchor if anchor.tzinfo else anchor.replace(tzinfo=UTC)
    for entry in entries:
        if not isinstance(entry, str) or not entry:
            continue
        at = ""
        if anchor_aware is not None:
            try:
                delta = scheduled_events.parse_iso_duration(entry)
                at = date_formatting.format_datetime(anchor_aware + delta, session_timezone)
            except (ValueError, AttributeError):
                at = ""
        rows.append({"offset": entry, "at": at})
    return rows


def build_auto_send_invites_caption(
    db: Session,
    review_session: ReviewSession,
) -> dict[str, str] | None:
    """Return the Workflow-card right-column caption for auto-send
    invites, or ``None`` when nothing to show.

    Tones:

    - ``invite_offsets`` unset → ``None`` (nothing configured).
    - ``invite_offsets`` set + ``scheduled_activate_at`` unset →
      amber-grey "inactive: no Start to anchor against" (the
      §8.2.2 anchor-null state).
    - ``invite_offsets`` set + Start set + session not yet
      Prepared (``draft``) → amber warning ("Prepare session
      before then or these will skip"). The trigger
      ``_observe_scheduled_invites`` skips with
      ``reason="not_prepared"`` in this case to match the
      operator-route gate ``_require_validated_or_ready``.
    - ``invite_offsets`` set + Start set + Prepared (``validated``
      or ``ready``) + invitations not yet created → amber
      warning naming the roster fix. The trigger skips with
      ``reason="invitations_not_created"`` in this case.
      **Still reachable after 19Q Item 2 rung 3**, which is why the
      branch survives the button's retirement: Prepare creates one
      invitation per *eligible* reviewer, so a session that validates
      with none eligible is Prepared with no invitations. The copy
      names the roster fix rather than a Create invites button,
      because there is no longer a button that would help.
    - ``invite_offsets`` set + Start set + Prepared + invitations
      created → green calm caption ("System will dispatch
      automatically; you can also Send all now").
    """
    # Auto-send off (14E rung 0): no caption promises a send.
    if not scheduled_events.scheduled_send_enabled():
        return None
    # A linked application that takes the email lock sends its own mail,
    # and the trigger skips every entry (``linked_app_email_off``).
    if linked_apps.locks(review_session, linked_apps.Lock.EMAIL):
        return None
    offsets = json_list(review_session.invite_offsets or [])
    if not offsets:
        return None

    if review_session.scheduled_activate_at is None:
        # PR 2C: offsets set + Start unset → inactive via anchor-null.
        entry_word = "entry" if len(offsets) == 1 else "entries"
        return {
            "tone": "amber-grey",
            "text": (
                f"Auto-send invites are configured ({len(offsets)} "
                f"{entry_word}) but currently inactive — no Start to "
                f"anchor against. They reactivate when Start is re-set."
            ),
        }

    # Resolve the earliest fire moment for display
    anchor = review_session.scheduled_activate_at
    anchor_aware = anchor if anchor.tzinfo else anchor.replace(tzinfo=UTC)
    fire_moments: list[datetime] = []
    for entry in offsets:
        if not isinstance(entry, str):
            continue
        try:
            delta = scheduled_events.parse_iso_duration(entry)
        except ValueError:
            continue
        fire_moments.append(anchor_aware + delta)
    if not fire_moments:
        return None

    session_tz = sessions_service.resolve_session_timezone(review_session)
    earliest = min(fire_moments)
    earliest_text = date_formatting.format_datetime(earliest, session_tz)

    if lifecycle.is_draft(review_session):
        return {
            "tone": "amber-warning",
            "text": (
                f"Auto-send scheduled at {earliest_text} — currently "
                f"inactive: Prepare session before then or these "
                f"will skip."
            ),
        }
    if not invitations.has_invitations(db, review_session.id):
        # **The remedy differs by state, and naming the wrong one is
        # worse than naming none.** Prepare is the only creator since
        # 19Q Item 2 rung 2, and `prepare_visible` is
        # `(is_draft and not is_setup_empty) or is_validated` — so in
        # `ready` the button is not rendered, `POST /workflow/prepare`
        # fails its `is_editable` precondition, and every roster
        # mutator 409s. A cold read of the item caught rung 3's first
        # copy telling a `ready` operator to do two things that both
        # fail. From `ready` the only route back is Revert, which
        # closes every accepting instrument — a real cost, so the copy
        # says so rather than making it a surprise.
        if lifecycle.is_ready(review_session):
            return {
                "tone": "amber-warning",
                "text": (
                    f"Auto-send scheduled at {earliest_text} — "
                    f"currently inactive: there are no invitations to "
                    f"send. Creating them needs Prepare, which an open "
                    f"session cannot run — revert to draft (this stops "
                    f"responses), fix the roster, then Prepare and "
                    f"activate again before then, or these will skip."
                ),
            }
        return {
            "tone": "amber-warning",
            "text": (
                f"Auto-send scheduled at {earliest_text} — currently "
                f"inactive: there are no invitations to send. Prepare "
                f"creates one per eligible reviewer — run Prepare "
                f"session before then, or these will skip."
            ),
        }
    return {
        "tone": "green",
        "text": (
            f"Auto-send scheduled at {earliest_text}. System will "
            f"dispatch automatically; you can also Send all now."
        ),
    }


def build_auto_send_reminders_caption(
    db: Session,
    review_session: ReviewSession,
) -> dict[str, str] | None:
    """Return the Workflow-card right-column caption for auto-send
    reminders, or ``None`` when nothing to show.

    Mirrors :func:`build_auto_send_invites_caption`. Tones:

    - ``reminder_offsets`` unset → ``None`` (nothing configured).
    - ``reminder_offsets`` set + ``deadline`` unset → amber-grey
      "inactive: no End to anchor against" caption (§8.2.2
      anchor-null state).
    - ``reminder_offsets`` set + End set + session not ``ready`` →
      amber warning ("activate the session before then or these
      will skip").
    - ``reminder_offsets`` set + End set + session ``ready`` +
      no invitations created → amber warning ("create
      invitations before then or these will skip"). The trigger
      `_observe_scheduled_reminders` skips with
      ``reason="no_invitations"`` in this case, since reminders
      piggyback on existing ``Invitation`` rows.
    - ``reminder_offsets`` set + End set + session ``ready`` +
      invitations exist → green calm caption ("System will
      dispatch automatically; you can also Send reminders to
      incomplete now").
    """
    # Auto-send off (14E rung 0): no caption promises a send.
    if not scheduled_events.scheduled_send_enabled():
        return None
    # A linked application that takes the email lock sends its own mail,
    # and the trigger skips every entry (``linked_app_email_off``).
    if linked_apps.locks(review_session, linked_apps.Lock.EMAIL):
        return None
    offsets = json_list(review_session.reminder_offsets or [])
    if not offsets:
        return None

    if review_session.deadline is None:
        entry_word = "entry" if len(offsets) == 1 else "entries"
        return {
            "tone": "amber-grey",
            "text": (
                f"Auto-send reminders are configured ({len(offsets)} "
                f"{entry_word}) but currently inactive — no End to "
                f"anchor against. They reactivate when End is re-set."
            ),
        }

    anchor = review_session.deadline
    anchor_aware = anchor if anchor.tzinfo else anchor.replace(tzinfo=UTC)
    fire_moments: list[datetime] = []
    for entry in offsets:
        if not isinstance(entry, str):
            continue
        try:
            delta = scheduled_events.parse_iso_duration(entry)
        except ValueError:
            continue
        fire_moments.append(anchor_aware + delta)
    if not fire_moments:
        return None

    session_tz = sessions_service.resolve_session_timezone(review_session)
    earliest = min(fire_moments)
    earliest_text = date_formatting.format_datetime(earliest, session_tz)

    if review_session.status != lifecycle.SessionStatus.ready.value:
        return {
            "tone": "amber-warning",
            "text": (
                f"Auto-send reminders scheduled at {earliest_text} — "
                f"currently inactive: activate the session before then "
                f"or these will skip."
            ),
        }
    # Reminders piggyback on existing Invitation rows (each reminder
    # reuses the previously-issued invitation URL). With no
    # invitations created, _observe_scheduled_reminders skips with
    # reason="no_invitations" — surface that as amber here so the
    # caption matches the trigger's behaviour.
    if not invitations.has_invitations(db, review_session.id):
        return {
            "tone": "amber-warning",
            "text": (
                f"Auto-send reminders scheduled at {earliest_text} — "
                f"currently inactive: there are no invitations, so "
                f"there is nobody to remind. This caption renders only "
                f"once the session is open, and an open session cannot "
                f"run Prepare — revert to draft (this stops "
                f"responses), fix the roster, then Prepare and "
                f"activate again before then, or these will skip."
            ),
        }
    return {
        "tone": "green",
        "text": (
            f"Auto-send reminders scheduled at {earliest_text}. System "
            f"will dispatch automatically; you can also Send reminders "
            f"to incomplete now."
        ),
    }


def build_manual_activate_cancellation(
    review_session: ReviewSession,
) -> dict[str, object] | None:
    """Return the manual-activate confirmation message + count for
    the Workflow card's Activate button (Segment 18G PR 2C), or
    ``None`` when no auto-sends would be cancelled.

    Manual Activate (operator clicks Activate before the scheduled
    fire) clears ``scheduled_activate_at`` as a side effect (per
    PR 1B). With Start cleared, ``invite_offsets`` becomes inert
    via the §8.2.2 anchor-null rule — any remaining auto-sends
    that haven't fired yet are effectively cancelled. The Activate
    button surfaces a confirmation modal so the operator can
    acknowledge that trade-off before committing.

    Returns ``None`` when:

    - ``invite_offsets`` is empty / unset, or
    - ``scheduled_activate_at`` is already unset (nothing to
      cancel; no auto-sends would have fired anyway), or
    - the session isn't in a state where Activate would be
      offered (``validated``).

    Note: the count reported is the **total** ``invite_offsets``
    list length, not the future-only subset. The lazy observer has
    already fired any past-due entries by the time the Workflow
    card renders, so a conservative "N entries scheduled" message
    is accurate enough for an operator-facing confirmation. The
    audit log carries the precise per-entry fired/skipped record.
    """
    if not lifecycle.is_validated(review_session):
        return None
    if review_session.scheduled_activate_at is None:
        return None
    # Auto-send off (14E rung 0): there is nothing to cancel.
    if not scheduled_events.scheduled_send_enabled():
        return None
    # Nor where a linked application takes the email lock: the trigger
    # would have skipped every entry, so activating cancels nothing.
    if linked_apps.locks(review_session, linked_apps.Lock.EMAIL):
        return None
    offsets = json_list(review_session.invite_offsets or [])
    if not offsets:
        return None
    count = len(offsets)
    plural = "" if count == 1 else "s"
    return {
        "pending_count": count,
        "message": (
            f"{count} scheduled auto-send invitation{plural} will be "
            f"cancelled by activating now. Continue with manual "
            f"activation?"
        ),
    }
