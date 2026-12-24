"""Operations row — Validate / Manage Invitations /
Outbox / Responses, plus the reminder dispatch endpoints.
Slice 9 of the major refactor.

Source ranges in pre-refactor ``routes_operator.py``:
460-525 (Validate), 2727-2868 (Previews + preview redirect),
3963-4423 (Manage Invitations + Outbox + Responses + reminders +
monitoring redirect).
"""

from __future__ import annotations

from datetime import UTC
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, Form, HTTPException, Query, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import (
    EmailOutbox,
    Invitation,
    Reviewee,
    Reviewer,
    ReviewSession,
    User,
)
from app.db.session import get_db
from app.services import (
    assignments,
    date_formatting,
    email_dispatch,
    invitations,
    linked_apps,
    monitoring,
    reviewer_end,
    reviewer_end_bulk,
    sessions,
    validation,
)
from app.services import session_lifecycle as lifecycle
from app.services._queries import tag_slot_presence
from app.services.email_identity import normalize_email
from app.services.email_send import GraphEmailTransport
from app.web import breadcrumbs, urls, views
from app.web.deps import (
    get_or_create_user,
    request_correlation_id,
    require_session_operator,
)
from app.web.routes_operator._shared import (
    _REVERT_RETURN_TO,
    _require_reviewer_in_session,
    _templates,
    observe_scheduled_events_on_load,
    refuse_locked,
    require_email_open_session,
    require_invitation_send_open_session,
)
from cordware import graph

# --------------------------------------------------------------------------- #
# Column sort — Segment 19I Item 11 rung 2.
#
# Both tables opt into the shared ``data-rrw-sortable`` primitive, so the
# cookie carries the operator's cascade and the route re-applies it here:
# the first paint lands in the chosen order rather than being re-shuffled
# by JS after load.
#
# These rows are **wrappers**, not ORM objects, so the roster pages'
# one-line ``getattr(row, key)`` resolver does not reach
# ``row.reviewer.name``. Hence the explicit maps below.
# --------------------------------------------------------------------------- #

_INVITATIONS_SORT_KEYS = {
    "name",
    "tag_1",
    "tag_2",
    "tag_3",
    "email_status",
    "email_sent_at",
    "review_progress",
    "required_fields",
    "last_reminder_at",
}

_RESPONSES_SORT_KEYS = {
    "name",
    "tag_1",
    "tag_2",
    "tag_3",
    "coverage_state",
    "reviewers_done",
    "last_response_at",
}


def _completion_pct(done: int, total: int) -> int | None:
    """Percentage complete, or ``None`` when there is nothing to do.

    The progress columns show ``done/total`` and the totals differ per
    row, so ordering by the raw done count orders nothing an operator
    would recognise. ``None`` sorts last on both sides — the template
    renders an empty ``data-sort-value`` for the same state, and
    ``apply_cookie_sort`` and the client comparator both treat
    empty/None as "no data, sorts last regardless of direction".
    """
    return (done * 100) // total if total else None


def _invitations_sort_value(row: views.InvitationsRow, key: str) -> object:
    if key == "name":
        return row.reviewer.name
    if key in ("tag_1", "tag_2", "tag_3"):
        return getattr(row.reviewer, key)
    if key == "email_status":
        return row.email_status
    if key == "email_sent_at":
        return row.email_sent_at
    if key == "review_progress":
        return _completion_pct(row.review_progress_done, row.review_progress_total)
    if key == "required_fields":
        return _completion_pct(row.required_fields_done, row.required_fields_total)
    if key == "last_reminder_at":
        return row.last_reminder_at
    return None


def _responses_sort_value(row: views.ResponsesRow, key: str) -> object:
    if key == "name":
        return row.reviewee.name
    if key in ("tag_1", "tag_2", "tag_3"):
        return getattr(row.reviewee, key)
    if key == "coverage_state":
        return row.coverage_state
    if key == "reviewers_done":
        return _completion_pct(row.reviewers_done, row.reviewers_total)
    if key == "last_response_at":
        return row.last_response_at
    return None


def _page_operations_rows[RowT](
    matching: list[RowT], *, is_filtered: bool, offset: int
) -> tuple[list[RowT], int, views.Pager | None]:
    """Cut the page the operator asked for out of the Invitations /
    Responses row list — Segment 19J.5 rung 3.

    Both pages rendered **every** matching row until now, whatever the
    number, which is why they are the two that hurt most on a large
    roster. They page at 200 unfiltered, on the same terms as the
    rosters.

    **A filtered view stays uncapped here**, unlike the four Setup
    pages, which cap theirs at 500. Those two carry the 500 from
    Segment 15F; these two never had a cap, and inventing one would
    take rows away from a filtered view that shows them today — a loss
    no part of 19J.5 asks for. The pager is still suppressed while a
    filter is active, so the two pages behave identically where it is
    visible; they differ only in what a filter that matches more than
    500 rows renders.
    """
    if is_filtered:
        return matching, 0, None
    offset = views.clamp_offset(offset, total=len(matching))
    return (
        matching[offset : offset + views.PAGE_SIZE],
        offset,
        views.build_pager(total=len(matching), offset=offset),
    )


def _invitation_redirect_url(session_id: str, return_to: str | None) -> str:
    """Resolve the redirect target for an invitation action. ``return_to``
    overrides only when it matches the operations-row allowlist; otherwise
    fall back to the consolidated Invitations page."""
    if return_to in _REVERT_RETURN_TO:
        return f"/operator/sessions/{session_id}/{return_to}"
    if return_to == "home":
        return f"/operator/sessions/{session_id}"
    return f"/operator/sessions/{session_id}/invitations"


router = APIRouter()

_ONE_YEAR = 365 * 24 * 60 * 60


@router.get("/sessions/{session_id}/validate", response_class=HTMLResponse)
def validate_session(
    request: Request,
    severity: list[str] | None = Query(default=None),
    activate: int = 0,
    return_to: str | None = None,
    super_status: str | None = None,
    super_button: str | None = None,
    super_step: str | None = None,
    super_error: str | None = None,
    prepare_confirm: str | None = None,
    review_session: ReviewSession = Depends(require_session_operator),
    user: User = Depends(get_or_create_user),
    db: Session = Depends(get_db),
) -> Response:
    observe_scheduled_events_on_load(request, db, [review_session])
    issues = validation.validate_session_setup(db, review_session)
    # A GET writes nothing of its own, so the reconcile verdict the
    # readiness run warmed is committed rather than recomputed on every
    # load (post_assessment_1oct E5). Before the ``?activate=1``
    # redirects, so those keep their warm too.
    assignments.persist_reconcile_warm(db)
    report = lifecycle.build_readiness_report(issues)
    # Activate-warns detour: ?activate=1 requests the inline
    # confirmation banner (Segment 11G PR D). It only renders on
    # ``validated`` sessions that have warnings or new errors. On
    # ineligible states (draft / ready / expired / archived) or
    # when there's
    # nothing to acknowledge, drop the param and 303 to the clean
    # URL (keeping any ``severity``) — operator can activate (or not)
    # from the Workflow card.
    activate_banner: dict[str, object] | None = None
    # A chip change made from the banner keeps its chips through the
    # redirect, so the page it lands on remembers them.
    clean_url = f"/operator/sessions/{review_session.public_id}/validate"
    if severity is not None:
        clean_url += "?" + urlencode([("severity", value) for value in severity])
    if activate:
        if not lifecycle.is_validated(review_session):
            return urls.redirect(request, url=clean_url, status_code=status.HTTP_303_SEE_OTHER)
        if report.errors:
            activate_banner = {
                "kind": "error",
                "errors": report.errors,
            }
        elif report.warnings:
            activate_banner = {
                "kind": "warning",
                "warnings": report.warnings,
            }
        else:
            return urls.redirect(request, url=clean_url, status_code=status.HTTP_303_SEE_OTHER)
    # The severity chips: no ``severity`` in the URL (a nav link, a
    # bookmark, the Workflow card's Activate detour) takes the chips last
    # asked for (author, 2026-10-16); an explicit one, even every chip
    # off, is remembered for next time.
    severities = views.parse_validate_severities(
        severity, request.cookies.get(views.VALIDATE_SEVERITY_COOKIE)
    )
    validate_ctx = views.build_validate_context(db, review_session, issues, severities=severities)
    workflow_ctx = views.build_workflow_card_context(
        db,
        review_session,
        return_to="validate",
        super_failure=views.parse_super_failure(
            super_status, super_step, super_error, super_button
        ),
        prepare_confirm=prepare_confirm,
        # This page is the only one that needs the readiness issues for
        # its own body as well as for the Workflow card, and nothing
        # between the run above and here mutates the session — the
        # branches in between only redirect. Hand the result over rather
        # than paying for an identical second run of all 22 rules
        # (19R Item 5 rung 1; `docs/performance.md` Finding 6).
        issues=issues,
    )
    response = _templates.TemplateResponse(
        request,
        "operator/session_validate.html",
        {
            "user": user,
            "session": review_session,
            "status_pills": views.session_status_pills(db, review_session),
            "issues": issues,
            "validate": validate_ctx,
            "activate_banner": activate_banner,
            "activate_return_to": return_to,
            "breadcrumbs": breadcrumbs.operator_session_child(review_session, "Validate setup"),
            **workflow_ctx,
        },
    )
    # One choice for every session's Validate page, hence the path.
    response.set_cookie(
        views.VALIDATE_SEVERITY_COOKIE,
        views.validate_severity_cookie(severities),
        max_age=_ONE_YEAR,
        path=urls.cookie_path(request, "/operator/sessions"),
        httponly=True,
        samesite="lax",
    )
    return response


@router.get("/sessions/{session_id}/previews", response_class=HTMLResponse)
def previews_index(
    request: Request,
    review_session: ReviewSession = Depends(require_session_operator),
) -> RedirectResponse:
    """Keep old Previews bookmarks useful after the hub's retirement."""
    return urls.redirect(
        request,
        url=f"/operator/sessions/{review_session.public_id}/invitations",
        status_code=status.HTTP_308_PERMANENT_REDIRECT,
    )


@router.get("/sessions/{session_id}/preview")
def session_preview(
    request: Request,
    review_session: ReviewSession = Depends(require_session_operator),
) -> RedirectResponse:
    """Permanent redirect from the standalone reviewer-surface preview
    (Segment 10B-3) to the operator-side full preview surface.
    Through Segment 11F PR C this redirected to the Previews hub's
    iframe surface card; the card was retired by the 2026-05-28
    preview-surface follow-on to Segment 11F, so the redirect now
    targets the standalone preview route directly.

    Status 308 keeps the GET method and preserves the bookmark / link
    semantics for stragglers.
    """
    return urls.redirect(
        request,
        url=f"/operator/sessions/{review_session.public_id}/preview-surface/1",
        status_code=status.HTTP_308_PERMANENT_REDIRECT,
    )


def _require_validated_or_ready(review_session: ReviewSession) -> None:
    """Reject bulk invitation actions while the session is still in draft.

    Segment 18F Part 2 relaxes the gate from "ready only" to
    "validated or ready" — operators can create and send invites
    from the Prepared (`validated`) state so reviewers receive a
    notification *before* the session is activated. Invitations
    still can't fire from `draft` (the assignment pairs aren't
    settled yet) or any post-`ready` state. Only ``send-all`` and
    ``regenerate-all`` use it; the per-row actions and reminders use
    ``_require_ready``.

    An early refusal on the loaded row; the invitation service decides
    under the session lock (``lifecycle.require_validated_or_ready``,
    findings Bc5).
    """
    if not (lifecycle.is_validated(review_session) or lifecycle.is_ready(review_session)):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Invitations can only be issued once the session has been "
                "prepared (validated or ready)."
            ),
        )


def _require_bulk_send() -> None:
    """Refuse a bulk send until 14G wires paced bulk dispatch, whatever
    ``RRW_BULK_SEND`` says (14F rung 3a, findings L2); the buttons render
    disabled, so only a direct POST reaches this."""
    if not email_dispatch.bulk_send_enabled():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=email_dispatch.BULK_OFF_LINE,
        )


def _mailer_or_refusal(request: Request, session_id: str) -> graph.Mailer | RedirectResponse:
    """The signed-in operator's mailer, or a redirect saying to reload when
    there is no Microsoft token, so nothing is queued or rotated."""
    try:
        return graph.mailer_for(request)
    except graph.GraphError as exc:
        return urls.redirect(
            request,
            url=f"/operator/sessions/{session_id}/invitations?email=failed&kind={exc.kind}",
            status_code=status.HTTP_303_SEE_OTHER,
        )


def _send_queued_row(
    request: Request,
    db: Session,
    *,
    mailer: graph.Mailer,
    outbox_id: int,
    stamps: tuple[invitations.InvitationStamps, invitations.InvitationStamps] | None,
    user: User,
    review_session: ReviewSession,
) -> RedirectResponse:
    """Send the row a per-row Send or Remind just queued, as the operator
    (14F rung 3a), and redirect to Invitations saying how it went. A
    refused send puts the invitation's stamps back (findings M1)."""
    row = db.get(EmailOutbox, outbox_id)
    assert row is not None
    result = email_dispatch.dispatch(
        db,
        row,
        GraphEmailTransport(mailer),
        backend="graph",
        actor_user_id=user.id,
        from_address=user.email,
        options=email_dispatch.send_options_for(user, review_session),
    )
    if result.outcome == "sent":
        query = "email=sent"
    elif result.outcome == "not_claimed":
        query = "email=superseded"
    else:
        # Only a definite refusal puts the stamps back. After a 5xx or a
        # network failure the message may have arrived, so the row keeps
        # its stamps, and offers Send reminder, which reuses the link,
        # rather than a Send that would mint a new one and kill it.
        if stamps is not None and result.failure_kind in email_dispatch.REFUSED_KINDS:
            invitations.restore_after_failed_send(
                db,
                review_session=review_session,
                outbox_id=outbox_id,
                before=stamps[0],
                stamped=stamps[1],
                user=user,
                correlation_id=request_correlation_id(),
            )
        query = f"email=failed&kind={result.failure_kind or ''}"
    return urls.redirect(
        request,
        url=f"/operator/sessions/{review_session.public_id}/invitations?{query}",
        status_code=status.HTTP_303_SEE_OTHER,
    )


def _require_ready(review_session: ReviewSession) -> None:
    """Reject reminders outside ``ready``.

    The author's ruling of 2026-10-02 (B17 / F17) made per-row Send,
    Regenerate and Send reminder, and the bulk reminder, ``ready``-only.
    14F follow-up 1 (author, 2026-11-06) moved per-row Send and Regenerate
    to the "validated or ready" gate that ``send-all`` and
    ``regenerate-all`` keep, since an invitation may go out ahead of
    opening; a reminder, about a review that is open, stays here.

    An early refusal on the loaded row; the invitation service decides
    under the session lock (``lifecycle.require_ready``, findings Bc5).
    """
    if not lifecycle.is_ready(review_session):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=("This action is available only once the session is Activated."),
        )


def _require_invitation_in_session(
    invitation_id: int,
    review_session: ReviewSession = Depends(require_session_operator),
    db: Session = Depends(get_db),
) -> tuple[Invitation, ReviewSession]:
    invitation = db.execute(
        select(Invitation).where(
            Invitation.id == invitation_id,
            Invitation.session_id == review_session.id,
        )
    ).scalar_one_or_none()
    if invitation is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND)
    return invitation, review_session


def _unmatched_email(db: Session, review_session: ReviewSession, candidate: str) -> str:
    """The candidate address, but only if no reviewer really has it.

    Folds through `normalize_email` — `str.lower` since 19N Item 2,
    and the authority is that module's own docstring plus
    `tests/unit/test_email_identity_fold.py`, not `spec/architecture.md`,
    which says nothing about folding. Without it `ALICE@example.edu`
    would be reported missing while `alice@example.edu` sits in the
    roster.

    **No status filter, unlike the participant gates.** Those answer
    "may this person act"; this one answers "does the picker's
    population contain this address", and that population is
    `build_preview_picker_context`'s — every `Reviewer` in the session,
    active or not. Filtering here would suppress the card for a
    withdrawn reviewer whose address the picker also failed to resolve,
    landing the operator on Invitations with nothing said, which is the
    regression this whole item exists to undo.
    """
    candidate = candidate.strip()
    if not candidate:
        return ""
    folded = normalize_email(candidate)
    exists = db.execute(
        select(Reviewer.id)
        .where(Reviewer.session_id == review_session.id)
        .where(func.lower(Reviewer.email) == folded)
        .limit(1)
    ).first()
    return "" if exists else candidate


@router.get("/sessions/{session_id}/invitations", response_class=HTMLResponse)
def invitations_index(
    request: Request,
    status: str = "all",
    q: str = "",
    offset: int = 0,
    show: str = "",
    bulk: str | None = None,
    bulk_error: str | None = None,
    bulk_done: str | None = None,
    groups: list[str] = Query(default=[]),
    ticked: str = "",
    sel: int = 0,
    done: int = 0,
    left: int = 0,
    same: int = 0,
    end_value: str | None = None,
    super_status: str | None = None,
    super_button: str | None = None,
    super_step: str | None = None,
    super_error: str | None = None,
    prepare_confirm: str | None = None,
    no_match: str = "",
    email: str | None = None,
    kind: str | None = None,
    review_session: ReviewSession = Depends(require_session_operator),
    user: User = Depends(get_or_create_user),
    db: Session = Depends(get_db),
) -> HTMLResponse:
    observe_scheduled_events_on_load(request, db, [review_session])
    all_rows = views.build_invitations_rows(db, review_session)
    all_rows = views.apply_cookie_sort(
        all_rows,
        views.decode_cookie_sort_spec(
            cookies=dict(request.cookies),
            cookie_name=f"rrw-sort-invitations-{review_session.public_id}",
            valid_keys=_INVITATIONS_SORT_KEYS,
        ),
        value_resolver=_invitations_sort_value,
    )
    matching = views.filter_invitations_rows(all_rows, status=status, search=q)
    # Segment 19J.5 rung 3 — this page rendered every matching row until
    # now, whatever the number. It pages at 200 unfiltered; a filtered
    # view stays uncapped and carries no pager (see the route's
    # ``pager`` entry below).
    is_filtered = bool(status != "all" or q.strip())
    # Segment 20T — *Show all*: every row of an unfiltered view, no pager.
    # In the URL, not a cookie, so a large page is opted into each time.
    # A filtered view is uncapped already and ignores it.
    show_all = show == "all" and not is_filtered and len(matching) > views.PAGE_SIZE
    if show_all:
        rows, offset, pager = matching, 0, None
    else:
        rows, offset, pager = _page_operations_rows(
            matching, is_filtered=is_filtered, offset=offset
        )
    search_options = views.invitations_search_options(all_rows)
    invitation_rows = invitations.list_invitations_for_session(db, review_session.id)
    eligible = invitations.reviewers_eligible_for_invitation(db, review_session.id)
    invited_ids = {r.invitation.reviewer_id for r in invitation_rows}
    # The **sendable** set, not every pending row (19Q Item 2 rung 1).
    # "Pending invitations" is a nonzero-is-attention pill
    # (`spec/operations_pages.md` — the info-card counters), so it has
    # to count something the operator can act on. Counting every
    # pending row once the send paths stopped sending every pending row
    # would leave an ineligible reviewer's invitation showing amber
    # forever, with no control on the page able to clear it — the
    # counter inheriting exactly the disagreement this rung removed
    # from the button. Found by a cold read of the rung that caused it.
    pending_count = len(invitations.list_sendable_invitations(db, review_session.id))
    incomplete_count = sum(1 for r in all_rows if r.is_incomplete)
    # Info-card metric inventory: eight counters across the
    # invitation / reminder / response lifecycle.
    invitations_sent_count = sum(1 for r in all_rows if r.email_sent_at is not None)
    reminders_sent_count = sum(1 for r in all_rows if r.last_reminder_at is not None)
    pending_reminders_count = sum(
        1
        for r in all_rows
        if r.is_incomplete
        and r.last_reminder_at is None
        # Segment 20U: one no reminder can go to is nothing to act on.
        and not lifecycle.reviewer_closed_early(r.reviewer)
    )
    completed_count = sum(1 for r in all_rows if not r.is_incomplete)
    workflow_ctx = views.build_workflow_card_context(
        db,
        review_session,
        return_to="invitations",
        super_failure=views.parse_super_failure(
            super_status, super_step, super_error, super_button
        ),
        prepare_confirm=prepare_confirm,
    )
    # Auto-send invites / reminders captions are part of
    # ``workflow_ctx`` now — the Workflow card renders them in its
    # right-column aside.
    return _templates.TemplateResponse(
        request,
        "operator/session_invitations.html",
        {
            "user": user,
            "session": review_session,
            "status_pills": views.session_status_pills(db, review_session),
            "rows": rows,
            # Segment 20S — reviewers whose own End is running, by id,
            # for the Progress cell's "until" note.
            "own_ends": views.running_own_ends(review_session, [r.reviewer for r in rows]),
            # 19O Item 6 — the address `/preview-surface` could not
            # resolve, echoed back so this page can say so. Empty on
            # every other entry path, which is all of them but one.
            #
            # **Re-checked here rather than trusted.** The value is a
            # query parameter, so anything can put anything in it, and
            # the card states a fact about the roster: "no reviewer in
            # this session has this email". Echoing it unverified let
            # `?no_match=alice@example.edu` assert that about Alice
            # while Alice sat in the table below. A page whose job is
            # to report the roster accurately cannot take a caller's
            # word for what the roster contains.
            "no_match": _unmatched_email(db, review_session, no_match),
            # 14F rung 3c: the stable session link, absolute (the host's
            # public origin, as invitation links are).
            "share_link_url": str(
                request.url_for(
                    "review_surface_default_position", session_id=review_session.public_id
                )
            ),
            "total_row_count": len(all_rows),
            # Segment 19I Item 10 — the shared preview-count
            # sentence, moved out of the filter row to sit with
            # the rows it counts. These two pages are uncapped by
            # decision, so `shown` and `matching` are the same
            # number and only the filter branch ever fires. The
            # noun is the page's subject, not its row type: one
            # row per reviewer here, per reviewee on Responses.
            # Segment 19J.5 rung 1 — the scaffold. The ranges are real,
            # computed from the real count; the links are inert until a
            # later rung supplies ``pager_url_base``. ``None`` while a
            # filter is active is the suppression rule: the operator's
            # own partition of the roster wins, and the count line
            # speaks for that view instead. Both read the same filter
            # flag, so the two affordances can never disagree about
            # which mode the page is in.
            "pager": pager,
            # Only ever rendered on an unfiltered view, so the link
            # carries no filter state — and deliberately not the
            # sort cookie either, which is a cookie and travels on
            # its own.
            "pager_url_base": (f"/operator/sessions/{review_session.public_id}/invitations?"),
            # Segment 20T — *Show all N* beside the pager, or *Show 200
            # per page* while every row shows.
            "show_all": show_all,
            # Segment 20T — the Bulk actions block over every row (all
            # groups, never one page); ``?bulk=extend`` opens its form.
            "bulk": views.build_bulk_actions(
                review_session,
                all_rows,
                # Codex on #4399: after an action or refusal the page
                # carries the operator's ticks back (``ticked=1``), even
                # none; only a plain load takes the default.
                views.bulk_groups(groups) if ticked else None,
            ),
            "bulk_open": bulk is not None,
            "bulk_extend": bulk == "extend",
            "bulk_error": reviewer_end.MESSAGES.get(bulk_error or ""),
            "bulk_notice": views.bulk_result_notice(
                bulk_done or "", selected=sel, done=done, left=left, unchanged=same
            ),
            "bulk_end_value": end_value or "",
            "session_zone": sessions.resolve_session_timezone(review_session),
            "show_all_total": len(matching),
            "page_size": views.PAGE_SIZE,
            # The fragment the range links land on (19J.8): the
            # table's card, so a page turn arrives showing the card's
            # top edge, the column chips, the page links and the new
            # rows — in that order down the screen. Passed rather than
            # derived: a macro guessing the id would land silently at
            # the top of the document the first time someone renamed
            # it, which is a failure with no error.
            "pager_anchor": "invitations-table-card",
            # 19J.5 rung 3 — paged now, so the unfiltered branch says
            # nothing and the ranges speak instead. A filtered view is
            # uncapped here, so its sentence never carries a withheld
            # clause.
            "preview_count_line": views.preview_count_line(
                shown=len(rows),
                pool=len(matching),
                noun="reviewers",
                is_filtered=is_filtered,
            ),
            "filter_status": status,
            "filter_search": q,
            "filter_status_options": views.INVITATIONS_STATUS_OPTIONS,
            # 19I Item 12 rung 2 — chip flags over the session's whole
            # reviewer roster, not over ``rows``, which a filter
            # narrows. A tag populated only on rows the filter excluded
            # used to read as "no data" and strike its chip out.
            "col_data": views.chip_slots(
                tag_slot_presence(db, session_id=review_session.id, model=Reviewer),
                prefix="tag-",
            ),
            "filter_search_options": search_options,
            "eligible_count": len(eligible),
            "uninvited_count": sum(1 for r in eligible if r.id not in invited_ids),
            "pending_count": pending_count,
            "incomplete_count": incomplete_count,
            "total_invitation_count": len(invitation_rows),
            "invitations_sent_count": invitations_sent_count,
            "reminders_sent_count": reminders_sent_count,
            "pending_reminders_count": pending_reminders_count,
            "completed_count": completed_count,
            # 14F follow-up 1: Send and Regenerate once prepared.
            "is_prepared": lifecycle.is_validated(review_session)
            or lifecycle.is_ready(review_session),
            "breadcrumbs": breadcrumbs.operator_session_child(review_session, "Invitations"),
            "email_notice": views.row_send_notice(email, kind),
            **workflow_ctx,
        },
    )


@router.get(
    "/sessions/{session_id}/invitations/reviewers/{reviewer_id}",
    response_class=HTMLResponse,
)
def invitation_reviewer_detail(
    request: Request,
    reviewer_id: int,
    email: str = "invitation",
    edit: str | None = None,
    end_error: str | None = None,
    end_value: str | None = None,
    review_session: ReviewSession = Depends(require_session_operator),
    user: User = Depends(get_or_create_user),
    db: Session = Depends(get_db),
) -> HTMLResponse:
    """Drill-in from a row on the Manage Invitations table.

    Segment 11C Part 1 scaffolds this as a thin per-reviewer summary —
    the same Email Status / Review Progress / Required Fields fields the
    consolidated table renders, plus the latest invitation outbox row's
    raw token URL when available. Future segments grow this surface
    (per-assignment progress, per-response detail).

    **Keyed on the reviewer since 19P.6 rung 1**, not on the invitation
    it used to take from the path. The invitation supplied one field
    (`invite_url`) while the reviewer looked up from it supplied the
    row match, the heading, the email and the breadcrumb label — so
    keying on the field made the table's link conditional on a row
    that may not exist yet. It is resolved here instead, through the
    row, and is simply absent until Prepare creates one.
    """
    reviewer = _require_reviewer_in_session(db, review_session, reviewer_id)
    rows = views.build_invitations_rows(db, review_session)
    row = next((r for r in rows if r.reviewer.id == reviewer.id), None)
    # `row` is None for a reviewer the table does not list — inactive,
    # or with no included assignment. **Not a new state**, though an
    # earlier version of this comment said so: deactivating a reviewer
    # leaves their invitation alone (`reviewers.bulk_inactivate` flips
    # `status` only), so the old invitation-keyed URL already reached
    # this page from a bookmark. Measured on the pre-re-key commit:
    # 200, no Review Progress card. What changed is WHO can reach it —
    # every reviewer in the session, including one that never had an
    # invitation, where before only an invitation could name one.
    #
    # **The invitation is resolved from the reviewer, not from `row`.**
    # Taking `row.invitation` loses it for exactly the reviewers above:
    # a sent invitation outlives its reviewer's place on the table, and
    # is still the live link in their inbox, so the page that shows it
    # must keep showing it. `generate_invitations` skips reviewers who
    # already have one and `regenerate_token` mutates in place, so
    # there is at most one per (session, reviewer) and this is
    # unambiguous.
    #
    # `session_id` in the filter is redundant by construction — the
    # reviewer above is already session-scoped, so their invitation
    # cannot belong to another session without corrupt data. Kept as
    # defence in depth, and named here because no test can distinguish
    # it: a mutation dropping it survives the suite, and should.
    invitation = db.execute(
        select(Invitation).where(
            Invitation.session_id == review_session.id,
            Invitation.reviewer_id == reviewer.id,
        )
    ).scalar_one_or_none()
    emails = invitations.invitation_emails(db, invitation) if invitation is not None else None
    # The URL comes from the last invitation email that went out, and a
    # regenerate rotates the token without sending one, so that link can
    # be dead. Shown only while it still resolves; otherwise the card says
    # the new link has not gone out (findings Cc4). Shown as a reminder
    # would send it: built again from its token (findings C1).
    invite_url = (
        invitations.current_invite_url(
            emails.issued_url,
            invitation,
            lambda token: str(request.url_for("reviewer_invite", token=token)),
        )
        if invitation is not None and emails is not None
        else None
    )
    invite_url_superseded = emails is not None and emails.link_regenerated and invite_url is None
    # 19P.6 rung 2b — the Invitation card's delivery slot (Item 6 open
    # question 5). `invitation.sent_at` says a send was attempted on the
    # current token; this says what became of it. Different facts from
    # different tables, which is the distinction rung 2a drew — so the
    # card carries both rather than picking one.
    #
    # **Why not `row.email_status`, which is already in hand?** Because
    # `row` is None for a reviewer the table does not list, the same
    # reason the invitation above is re-resolved rather than taken from
    # `row.invitation`. Rung 2b's commit gave a different reason — that
    # one query cannot disagree with itself — and `diff-reviewer` was
    # right that it is only half the story: this keys on
    # `invitation_id` while the view keys on `reviewer_id`, and
    # `detach_outbox` can unlink those independently, so agreeing with
    # the URL beside it does not mean agreeing with the table.
    delivery_status = (
        invitations.most_recent_invitation_status(db, invitation_id=invitation.id)
        if invitation is not None
        else None
    )
    active_email_tab = views.resolve_email_preview_tab(email)
    email_body = views.build_email_preview_body(
        tab=active_email_tab,
        review_session=review_session,
        reviewer=reviewer,
        from_display=views.email_preview_from_display(user),
    )
    return _templates.TemplateResponse(
        request,
        "operator/session_invitations_reviewer_detail.html",
        {
            "user": user,
            "session": review_session,
            "status_pills": views.session_status_pills(db, review_session),
            "reviewer": reviewer,
            # Back in the context at 19P.6 rung 2a. Rung 1's cold read
            # removed it as a slot nothing read — true then, and the
            # reason the card below could not tell "no invitation" from
            # "invitation not sent".
            "invitation": invitation,
            "row": row,
            "invite_url": invite_url,
            "invite_url_superseded": invite_url_superseded,
            "delivery_status": delivery_status,
            "email_failures": emails.failures if emails is not None else {},
            # Segment 20S — the card's four dates, End's edit (rung 3) and
            # Resend (inert until rung 4). `?edit=end` opens End's form;
            # a refused save comes back with its code and the typed text.
            "dates": (dates := views.reviewer_dates(db, review_session, invitation, reviewer)),
            "end_editing": edit == "end" and dates.end_edit_refusal is None,
            "end_error": reviewer_end.MESSAGES.get(end_error or ""),
            "end_value": end_value
            if end_value is not None
            else date_formatting.format_datetime_box(
                reviewer.end_at, sessions.resolve_session_timezone(review_session)
            ),
            "session_zone": sessions.resolve_session_timezone(review_session),
            "email_tabs": views.EMAIL_PREVIEW_TABS,
            "active_email_tab": active_email_tab,
            "email_body": email_body,
            "is_ready": lifecycle.is_ready(review_session),
            "breadcrumbs": breadcrumbs.operator_session_invitations_reviewer(
                review_session, reviewer.name
            ),
        },
    )


def _detail_url(review_session: ReviewSession, reviewer: Reviewer, query: str = "") -> str:
    base = f"/operator/sessions/{review_session.public_id}/invitations/reviewers/{reviewer.id}"
    return f"{base}{'?' + query if query else ''}#invitation-dates"


@router.post("/sessions/{session_id}/invitations/reviewers/{reviewer_id}/end")
def invitation_reviewer_end_set(
    request: Request,
    reviewer_id: int,
    end_at: str = Form(default=""),
    review_session: ReviewSession = Depends(require_session_operator),
    user: User = Depends(get_or_create_user),
    db: Session = Depends(get_db),
) -> RedirectResponse:
    """Save one reviewer's own End (segment 20S rung 3). A refusal goes
    back to the open form with its reason and the text as typed."""
    reviewer = _require_reviewer_in_session(db, review_session, reviewer_id)
    typed = date_formatting.box_text(end_at)
    try:
        when = date_formatting.parse_local_datetime(
            typed, sessions.resolve_session_timezone(review_session)
        ).replace(tzinfo=UTC)
        reviewer_end.set_end(
            db, review_session=review_session, reviewer=reviewer, end_at=when, user=user
        )
    except (ValueError, reviewer_end.ReviewerEndRefused) as exc:
        code = (
            exc.code if isinstance(exc, reviewer_end.ReviewerEndRefused) else reviewer_end.INVALID
        )
        query = urlencode({"edit": "end", "end_error": code, "end_value": typed})
        return urls.redirect(
            request,
            url=_detail_url(review_session, reviewer, query),
            status_code=status.HTTP_303_SEE_OTHER,
        )
    return urls.redirect(
        request, url=_detail_url(review_session, reviewer), status_code=status.HTTP_303_SEE_OTHER
    )


@router.post("/sessions/{session_id}/invitations/reviewers/{reviewer_id}/end/remove")
def invitation_reviewer_end_remove(
    request: Request,
    reviewer_id: int,
    review_session: ReviewSession = Depends(require_session_operator),
    user: User = Depends(get_or_create_user),
    db: Session = Depends(get_db),
) -> RedirectResponse:
    """Remove one reviewer's own End (segment 20S rung 3)."""
    reviewer = _require_reviewer_in_session(db, review_session, reviewer_id)
    try:
        reviewer_end.clear_end(db, review_session=review_session, reviewer=reviewer, user=user)
    except reviewer_end.ReviewerEndRefused as exc:
        query = urlencode({"end_error": exc.code})
        return urls.redirect(
            request,
            url=_detail_url(review_session, reviewer, query),
            status_code=status.HTTP_303_SEE_OTHER,
        )
    return urls.redirect(
        request, url=_detail_url(review_session, reviewer), status_code=status.HTTP_303_SEE_OTHER
    )


def _close_or_open(
    request: Request,
    db: Session,
    review_session: ReviewSession,
    reviewer_id: int,
    user: User,
    *,
    close: bool,
) -> RedirectResponse:
    reviewer = _require_reviewer_in_session(db, review_session, reviewer_id)
    action = reviewer_end.close_now if close else reviewer_end.open_now
    try:
        action(db, review_session=review_session, reviewer=reviewer, user=user)
    except reviewer_end.ReviewerEndRefused as exc:
        return urls.redirect(
            request,
            url=_detail_url(review_session, reviewer, urlencode({"end_error": exc.code})),
            status_code=status.HTTP_303_SEE_OTHER,
        )
    return urls.redirect(
        request, url=_detail_url(review_session, reviewer), status_code=status.HTTP_303_SEE_OTHER
    )


@router.post("/sessions/{session_id}/invitations/reviewers/{reviewer_id}/close-now")
def invitation_reviewer_close_now(
    request: Request,
    reviewer_id: int,
    review_session: ReviewSession = Depends(require_session_operator),
    user: User = Depends(get_or_create_user),
    db: Session = Depends(get_db),
) -> RedirectResponse:
    """*Close now* (segment 20U): close the session for one reviewer."""
    return _close_or_open(request, db, review_session, reviewer_id, user, close=True)


@router.post("/sessions/{session_id}/invitations/reviewers/{reviewer_id}/open-now")
def invitation_reviewer_open_now(
    request: Request,
    reviewer_id: int,
    review_session: ReviewSession = Depends(require_session_operator),
    user: User = Depends(get_or_create_user),
    db: Session = Depends(get_db),
) -> RedirectResponse:
    """*Open now* (segment 20U): reopen a reviewer closed with *Close now*."""
    return _close_or_open(request, db, review_session, reviewer_id, user, close=False)


@router.post("/sessions/{session_id}/invitations/reviewers/{reviewer_id}/resend")
def invitation_reviewer_resend(
    request: Request,
    reviewer_id: int,
    review_session: ReviewSession = Depends(require_session_operator),
    user: User = Depends(get_or_create_user),
    db: Session = Depends(get_db),
) -> RedirectResponse:
    """Resend one reviewer's invitation from the drill-in (segment 20S
    rung 4), as the signed-in operator; the per-row Send's checks, and
    the Invitations table's notice for how it went."""
    refuse_locked(review_session, linked_apps.Lock.INVITATION_SEND, "Sending invitations")
    refuse_locked(review_session, linked_apps.Lock.EMAIL, "Review Robin's email")
    reviewer = _require_reviewer_in_session(db, review_session, reviewer_id)
    invitation = db.execute(
        select(Invitation).where(
            Invitation.session_id == review_session.id,
            Invitation.reviewer_id == reviewer.id,
        )
    ).scalar_one_or_none()
    if invitation is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No invitation")
    if not invitations.is_reviewer_eligible_for_invitation(
        db, session_id=review_session.id, reviewer_id=reviewer.id
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Reviewer is not eligible for an invitation; they must be "
                "active with at least one included assignment."
            ),
        )
    if lifecycle.reviewer_closed_early(reviewer):
        raise HTTPException(  # segment 20U
            status_code=status.HTTP_409_CONFLICT,
            detail="This reviewer is closed; open them again before resending.",
        )
    mailer = _mailer_or_refusal(request, review_session.public_id)
    if isinstance(mailer, RedirectResponse):
        return mailer
    try:
        sent = invitations.resend_invitation(
            db,
            invitation=invitation,
            review_session=review_session,
            reviewer=reviewer,
            user=user,
            build_invite_url=lambda token: str(request.url_for("reviewer_invite", token=token)),
            correlation_id=request_correlation_id(),
        )
    except invitations.ResendRefused as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=invitations.RESEND_MESSAGES[exc.code]
        ) from exc
    return _send_queued_row(
        request,
        db,
        mailer=mailer,
        outbox_id=sent.outbox_id,
        stamps=(sent.before, sent.stamped) if sent.before and sent.stamped else None,
        user=user,
        review_session=review_session,
    )


@router.get("/sessions/{session_id}/invitations/{invitation_id}/detail")
def invitation_reviewer_detail_legacy(
    request: Request,
    bundle: tuple[Invitation, ReviewSession] = Depends(_require_invitation_in_session),
) -> RedirectResponse:
    """The pre-19P.6 invitation-keyed URL, kept for bookmarks.

    **308, not 303**: the move is permanent and the method is
    preserved, which is what `/preview` → `/preview-surface/1` already
    does (`spec/operations_pages.md` "Page identity"). The two paths cannot collide — one
    ends in the literal `detail`, the other has the literal `reviewers`
    one segment earlier — so declaration order does not matter here.
    """
    invitation, review_session = bundle
    return urls.redirect(
        request,
        url=(
            f"/operator/sessions/{review_session.public_id}"
            f"/invitations/reviewers/{invitation.reviewer_id}"
        ),
        status_code=status.HTTP_308_PERMANENT_REDIRECT,
    )


@router.post("/sessions/{session_id}/invitations/bulk/{action}")
def invitations_bulk_action(
    request: Request,
    action: str,
    groups: list[str] = Form(default=[]),
    end_at: str = Form(default=""),
    seen: int = Form(default=0),
    review_session: ReviewSession = Depends(require_session_operator),
    user: User = Depends(get_or_create_user),
    db: Session = Depends(get_db),
) -> RedirectResponse:
    """A Bulk actions block action (segment 20T): ``extend``, ``remove``,
    ``close`` or ``open``, over every reviewer in the ticked status
    groups, read from every row of the table (never one page's)."""
    if action not in reviewer_end_bulk.ACTIONS:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND)
    base = f"/operator/sessions/{review_session.public_id}/invitations"
    groups = views.bulk_groups(groups)
    rows = views.build_invitations_rows(db, review_session)
    members = views.bulk_group_members(rows, groups)
    typed = date_formatting.box_text(end_at)
    try:
        when = None
        if action == reviewer_end_bulk.EXTEND:
            when = date_formatting.parse_local_datetime(
                typed, sessions.resolve_session_timezone(review_session)
            ).replace(tzinfo=UTC)
        result = reviewer_end_bulk.apply(
            db,
            action=action,
            review_session=review_session,
            members=members,
            groups=groups,
            seen=seen,
            user=user,
            end_at=when,
            correlation_id=request_correlation_id(),
        )
    except (ValueError, reviewer_end.ReviewerEndRefused) as exc:
        code = (
            exc.code if isinstance(exc, reviewer_end.ReviewerEndRefused) else reviewer_end.INVALID
        )
        pairs: list[tuple[str, str]] = [
            ("bulk", "extend" if action == reviewer_end_bulk.EXTEND else "open"),
            ("bulk_error", code),
        ]
        if action == reviewer_end_bulk.EXTEND:
            pairs.append(("end_value", typed))
        pairs += [("ticked", "1"), *[("groups", g) for g in groups]]
        return urls.redirect(
            request,
            url=f"{base}?{urlencode(pairs)}#invitations-table-card",
            status_code=status.HTTP_303_SEE_OTHER,
        )
    query = urlencode(
        [
            ("bulk", "open"),
            ("bulk_done", action),
            ("sel", result.selected),
            ("done", result.done),
            ("left", result.left_groups),
            ("same", result.unchanged),
            ("ticked", "1"),
            *[("groups", g) for g in groups],
        ]
    )
    return urls.redirect(
        request, url=f"{base}?{query}#invitations-table-card", status_code=status.HTTP_303_SEE_OTHER
    )


@router.post("/sessions/{session_id}/invitations/send-all")
def invitations_send_all(
    request: Request,
    return_to: str | None = Form(default=None),
    review_session: ReviewSession = Depends(require_email_open_session),
    user: User = Depends(get_or_create_user),
    db: Session = Depends(get_db),
) -> RedirectResponse:
    _require_bulk_send()
    _require_validated_or_ready(review_session)
    # `list_sendable_invitations`, not `list_invitations_for_session`
    # (19Q Item 2 rung 1). The listing is every row, which is what the
    # page wants; the send set is pending **and** still eligible. Before
    # this the button emailed reviewers the page above it does not list
    # — `build_invitations_rows` goes through
    # `monitoring.per_reviewer_progress`, which is assigned-and-active —
    # so an operator saw one row and sent two mails.
    invitations.send_all_invitations(
        db,
        review_session=review_session,
        user=user,
        build_invite_url=lambda token: str(request.url_for("reviewer_invite", token=token)),
        correlation_id=request_correlation_id(),
    )
    return urls.redirect(
        request,
        url=_invitation_redirect_url(review_session.public_id, return_to),
        status_code=status.HTTP_303_SEE_OTHER,
    )


@router.post("/sessions/{session_id}/invitations/regenerate-all")
def invitations_regenerate_all(
    request: Request,
    review_session: ReviewSession = Depends(require_invitation_send_open_session),
    user: User = Depends(get_or_create_user),
    db: Session = Depends(get_db),
) -> RedirectResponse:
    """Bulk-rotate every invitation token in the session. Each
    invitation flips to ``pending`` and ``sent_at`` / ``opened_at``
    clear; previously-issued URLs go stale uniformly. One batch
    ``invitations.regenerated`` audit event when at least one
    invitation was rotated."""
    _require_validated_or_ready(review_session)
    invitations.regenerate_all_tokens(
        db,
        review_session=review_session,
        user=user,
        correlation_id=request_correlation_id(),
    )
    return urls.redirect(
        request,
        url=f"/operator/sessions/{review_session.public_id}/invitations",
        status_code=status.HTTP_303_SEE_OTHER,
    )


@router.post("/sessions/{session_id}/invitations/{invitation_id}/regenerate")
def invitations_regenerate(
    request: Request,
    bundle: tuple[Invitation, ReviewSession] = Depends(_require_invitation_in_session),
    user: User = Depends(get_or_create_user),
    db: Session = Depends(get_db),
) -> RedirectResponse:
    invitation, review_session = bundle
    refuse_locked(review_session, linked_apps.Lock.INVITATION_SEND, "Sending invitations")
    # 14F follow-up 1 (author, 2026-11-06): a prepared session may email
    # and re-issue invitations ahead of opening, as Send all could.
    _require_validated_or_ready(review_session)
    invitations.regenerate_token(
        db,
        invitation=invitation,
        user=user,
        correlation_id=request_correlation_id(),
    )
    return urls.redirect(
        request,
        url=f"/operator/sessions/{review_session.public_id}/invitations",
        status_code=status.HTTP_303_SEE_OTHER,
    )


@router.post("/sessions/{session_id}/invitations/{invitation_id}/send")
def invitations_send_one(
    request: Request,
    bundle: tuple[Invitation, ReviewSession] = Depends(_require_invitation_in_session),
    user: User = Depends(get_or_create_user),
    db: Session = Depends(get_db),
) -> RedirectResponse:
    invitation, review_session = bundle
    refuse_locked(review_session, linked_apps.Lock.INVITATION_SEND, "Sending invitations")
    _require_validated_or_ready(review_session)  # 14F follow-up 1
    reviewer = db.execute(
        select(Reviewer).where(Reviewer.id == invitation.reviewer_id)
    ).scalar_one()
    # Segment 15F — defensive re-check. The Invitations table filters
    # ineligible reviewers out so the per-row Send button never renders
    # for them, but a direct POST / stale tab could still reach this
    # route.
    #
    # **Eligibility, not just active status, since 19Q Item 2 rung 1.**
    # The comment here used to say "match the bulk send-path's
    # active-only gate", which was true when the bulk path had no gate
    # at all. Once the bulk paths filtered on assigned-**and**-active,
    # this one was the looser of the three: it would still mail an
    # active reviewer with no included assignment that the other two
    # refuse. Same helper, so all three send paths agree by
    # construction.
    # Eligibility here; `pending` is the service's, under the session
    # lock (findings L1, 2026-11-06): a second click once used to mail
    # again with a new token, killing the first link.
    if not invitations.is_reviewer_eligible_for_invitation(
        db, session_id=review_session.id, reviewer_id=reviewer.id
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Reviewer is not eligible for an invitation; they must be "
                "active with at least one included assignment."
            ),
        )
    if lifecycle.reviewer_closed_early(reviewer):
        raise HTTPException(  # segment 20U (Codex on #4394)
            status_code=status.HTTP_409_CONFLICT,
            detail="This reviewer is closed; open them again before inviting them.",
        )
    mailer = _mailer_or_refusal(request, review_session.public_id)
    if isinstance(mailer, RedirectResponse):
        return mailer
    try:
        sent = invitations.send_one_invitation(
            db,
            invitation=invitation,
            review_session=review_session,
            reviewer=reviewer,
            user=user,
            build_invite_url=lambda token: str(request.url_for("reviewer_invite", token=token)),
            correlation_id=request_correlation_id(),
        )
    except invitations.InvitationAlreadySent:
        return urls.redirect(
            request,
            url=f"/operator/sessions/{review_session.public_id}/invitations?email=already_sent",
            status_code=status.HTTP_303_SEE_OTHER,
        )
    return _send_queued_row(
        request,
        db,
        mailer=mailer,
        outbox_id=sent.outbox_id,
        stamps=(sent.before, sent.stamped) if sent.before and sent.stamped else None,
        user=user,
        review_session=review_session,
    )


# Per-session ``GET /sessions/{id}/outbox`` route retired 2026-05-11
# in favour of the inline outbox section on
# ``/operator/sys-admin/sessions`` (Sessions Diagnostics tab).
# Bookmarked URLs lose the route; users land on a 404. The Admin
# chrome is now the only canonical entry point.


# --------------------------------------------------------------------------- #
# Monitoring + reminders (Segment 9.3)
# --------------------------------------------------------------------------- #


@router.get("/sessions/{session_id}/monitoring")
def session_monitoring_redirect(
    request: Request,
    review_session: ReviewSession = Depends(require_session_operator),
) -> RedirectResponse:
    """Segment 11C Part 1 PR 3 retired the Monitoring template; the
    consolidated Manage Invitations page (PR 2) absorbed its
    reviewer-centric surface. Existing bookmarks land here and 308
    forward to ``/invitations``, the house rule for a moved GET
    (``spec/architecture.md``; findings F4, 2026-10-03)."""
    return urls.redirect(
        request,
        url=f"/operator/sessions/{review_session.public_id}/invitations",
        status_code=status.HTTP_308_PERMANENT_REDIRECT,
    )


@router.get("/sessions/{session_id}/responses", response_class=HTMLResponse)
def session_responses(
    request: Request,
    status: str = "all",
    q: str = "",
    offset: int = 0,
    super_status: str | None = None,
    super_button: str | None = None,
    super_step: str | None = None,
    super_error: str | None = None,
    prepare_confirm: str | None = None,
    review_session: ReviewSession = Depends(require_session_operator),
    user: User = Depends(get_or_create_user),
    db: Session = Depends(get_db),
) -> HTMLResponse:
    """Reviewee-centric coverage view (Segment 11C Part 1 PR 3).

    Each row classifies a reviewee per ``monitoring.AT_RISK_THRESHOLDS``
    (Complete / Adequate / At risk / No responses) based on the fraction
    of their assigned reviewers who have submitted. Bulk reminder funnels
    through the same ``invitations.send_reminders_to_incomplete`` helper
    the Manage Invitations page calls.

    ``status`` and ``q`` query params drive the per-page filter strip
    (Segment 11C Part 1 follow-up). Filter state is page-local; not
    persisted across navigations.
    """
    observe_scheduled_events_on_load(request, db, [review_session])
    all_rows = views.build_responses_rows(db, review_session)
    all_rows = views.apply_cookie_sort(
        all_rows,
        views.decode_cookie_sort_spec(
            cookies=dict(request.cookies),
            cookie_name=f"rrw-sort-responses-{review_session.public_id}",
            valid_keys=_RESPONSES_SORT_KEYS,
        ),
        value_resolver=_responses_sort_value,
    )
    matching = views.filter_responses_rows(all_rows, status=status, search=q)
    # Segment 19J.5 rung 3 — see the Invitations route above; the two
    # pages page on identical terms.
    is_filtered = bool(status != "all" or q.strip())
    rows, offset, pager = _page_operations_rows(matching, is_filtered=is_filtered, offset=offset)
    search_options = views.responses_search_options(all_rows)
    summary = monitoring.summary_counts(db, review_session)
    incomplete_count = summary.incomplete
    # Info-card metrics: total reviewees + the with-response /
    # without-response split. ``no responses`` is the only
    # coverage_state value that means "this reviewee has had
    # nothing submitted about them".
    reviewees_with_responses_count = sum(1 for r in all_rows if r.coverage_state != "no responses")
    reviewees_without_responses_count = sum(
        1 for r in all_rows if r.coverage_state == "no responses"
    )
    workflow_ctx = views.build_workflow_card_context(
        db,
        review_session,
        return_to="responses",
        super_failure=views.parse_super_failure(
            super_status, super_step, super_error, super_button
        ),
        prepare_confirm=prepare_confirm,
    )
    return _templates.TemplateResponse(
        request,
        "operator/session_responses.html",
        {
            "user": user,
            "session": review_session,
            "status_pills": views.session_status_pills(db, review_session),
            "rows": rows,
            "total_row_count": len(all_rows),
            # Segment 19I Item 10 — the shared preview-count
            # sentence, moved out of the filter row to sit with
            # the rows it counts. These two pages are uncapped by
            # decision, so `shown` and `matching` are the same
            # number and only the filter branch ever fires. The
            # noun is the page's subject, not its row type: one
            # row per reviewer here, per reviewee on Responses.
            # Segment 19J.5 rung 1 — the scaffold. The ranges are real,
            # computed from the real count; the links are inert until a
            # later rung supplies ``pager_url_base``. ``None`` while a
            # filter is active is the suppression rule: the operator's
            # own partition of the roster wins, and the count line
            # speaks for that view instead. Both read the same filter
            # flag, so the two affordances can never disagree about
            # which mode the page is in.
            "pager": pager,
            # Only ever rendered on an unfiltered view, so the link
            # carries no filter state — and deliberately not the
            # sort cookie either, which is a cookie and travels on
            # its own.
            "pager_url_base": (f"/operator/sessions/{review_session.public_id}/responses?"),
            # The fragment the range links land on (19J.8): the
            # table's card, so a page turn arrives showing the card's
            # top edge, the column chips, the page links and the new
            # rows — in that order down the screen. Passed rather than
            # derived: a macro guessing the id would land silently at
            # the top of the document the first time someone renamed
            # it, which is a failure with no error.
            "pager_anchor": "responses-table-card",
            # 19J.5 rung 3 — paged now, so the unfiltered branch says
            # nothing and the ranges speak instead. A filtered view is
            # uncapped here, so its sentence never carries a withheld
            # clause.
            "preview_count_line": views.preview_count_line(
                shown=len(rows),
                pool=len(matching),
                noun="reviewees",
                is_filtered=is_filtered,
            ),
            "filter_status": status,
            "filter_search": q,
            "filter_status_options": views.RESPONSES_STATUS_OPTIONS,
            # 19I Item 12 rung 2 — chip flags over the session's whole
            # reviewee roster, not over ``rows``, which a filter
            # narrows. A tag populated only on rows the filter excluded
            # used to read as "no data" and strike its chip out.
            "col_data": views.chip_slots(
                tag_slot_presence(db, session_id=review_session.id, model=Reviewee),
                prefix="tag-",
            ),
            "filter_search_options": search_options,
            "incomplete_count": incomplete_count,
            "reviewees_with_responses_count": reviewees_with_responses_count,
            "reviewees_without_responses_count": (reviewees_without_responses_count),
            "breadcrumbs": breadcrumbs.operator_session_child(review_session, "Responses"),
            **workflow_ctx,
        },
    )


@router.get(
    "/sessions/{session_id}/responses/{reviewee_id}/detail",
    response_class=HTMLResponse,
)
def responses_reviewee_detail(
    request: Request,
    reviewee_id: int,
    review_session: ReviewSession = Depends(require_session_operator),
    user: User = Depends(get_or_create_user),
    db: Session = Depends(get_db),
) -> HTMLResponse:
    """Drill-in from a Responses table row (Segment 11C Part 1 PR 3
    scaffold). Per-assignment / per-response detail lands in a future
    segment; this surface mirrors the row-level fields plus a list of
    the reviewers assigned to this reviewee."""
    reviewee = db.execute(
        select(Reviewee).where(
            Reviewee.id == reviewee_id,
            Reviewee.session_id == review_session.id,
        )
    ).scalar_one_or_none()
    if reviewee is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND)
    coverage = monitoring.per_reviewee_coverage(db, review_session)
    row = next((c for c in coverage if c.reviewee.id == reviewee.id), None)
    return _templates.TemplateResponse(
        request,
        "operator/session_responses_reviewee_detail.html",
        {
            "user": user,
            "session": review_session,
            "status_pills": views.session_status_pills(db, review_session),
            "reviewee": reviewee,
            "row": row,
            "is_ready": lifecycle.is_ready(review_session),
            "breadcrumbs": breadcrumbs.operator_session_responses_reviewee(
                review_session, reviewee.name
            ),
        },
    )


@router.post("/sessions/{session_id}/invitations/{invitation_id}/remind")
def invitations_remind_one(
    request: Request,
    bundle: tuple[Invitation, ReviewSession] = Depends(_require_invitation_in_session),
    user: User = Depends(get_or_create_user),
    db: Session = Depends(get_db),
) -> RedirectResponse:
    invitation, review_session = bundle
    refuse_locked(review_session, linked_apps.Lock.EMAIL, "Review Robin's email")
    _require_ready(review_session)
    reviewer = db.execute(
        select(Reviewer).where(Reviewer.id == invitation.reviewer_id)
    ).scalar_one()
    # Same server-side eligibility gate as per-row Send above, and for
    # the same reason: the table never renders the button for an
    # ineligible reviewer, but a direct POST or a stale tab could, and a
    # reminder carries the invite link. An inactive reviewer must not be
    # sent it (author's ruling, 2026-10-02) — the bulk and scheduled
    # reminder paths already exclude them via `per_reviewer_progress`.
    if not invitations.is_reviewer_eligible_for_invitation(
        db, session_id=review_session.id, reviewer_id=reviewer.id
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Reviewer is not eligible for a reminder; they must be "
                "active with at least one included assignment."
            ),
        )
    if lifecycle.reviewer_closed_early(reviewer):
        # Segment 20U: no "please complete" to a reviewer who cannot write.
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This reviewer is closed; open them again before reminding them.",
        )
    mailer = _mailer_or_refusal(request, review_session.public_id)
    if isinstance(mailer, RedirectResponse):
        return mailer
    reminded = invitations.send_one_reminder(
        db,
        invitation=invitation,
        review_session=review_session,
        reviewer=reviewer,
        user=user,
        build_invite_url=lambda token: str(request.url_for("reviewer_invite", token=token)),
        correlation_id=request_correlation_id(),
    )
    return _send_queued_row(
        request,
        db,
        mailer=mailer,
        outbox_id=reminded.outbox_id,
        stamps=(reminded.before, reminded.stamped)
        if reminded.before and reminded.stamped
        else None,
        user=user,
        review_session=review_session,
    )


@router.post("/sessions/{session_id}/invitations/remind-incomplete")
def invitations_remind_incomplete(
    request: Request,
    return_to: str | None = Form(default=None),
    review_session: ReviewSession = Depends(require_email_open_session),
    user: User = Depends(get_or_create_user),
    db: Session = Depends(get_db),
) -> RedirectResponse:
    """Bulk reminder dispatch from the consolidated Manage Invitations
    page (Segment 11C Part 1). Funnels through the same
    ``invitations.send_reminders_to_incomplete`` helper the (still-
    existing) Monitoring page uses; PR 3 retires the Monitoring
    counterpart endpoint."""
    _require_bulk_send()
    _require_ready(review_session)
    invitations.send_reminders_to_incomplete(
        db,
        review_session=review_session,
        user=user,
        build_invite_url=lambda token: str(request.url_for("reviewer_invite", token=token)),
        correlation_id=request_correlation_id(),
    )
    return urls.redirect(
        request,
        url=_invitation_redirect_url(review_session.public_id, return_to),
        status_code=status.HTTP_303_SEE_OTHER,
    )


# The POST /sessions/{id}/monitoring/remind-incomplete endpoint retired
# in Segment 11C Part 1 PR 3. Its only caller was the (now-deleted)
# Monitoring template; bulk reminder dispatch funnels through
# ``POST /sessions/{id}/invitations/remind-incomplete`` (PR 2) instead.
