"""Operator workflow routes — Prepare + Activate (Segment 18F Part 1).

Splits the previous super-button (Generate + Validate + Activate as
one click) into two deliberate steps:

- ``POST /workflow/prepare`` — runs Generate + Validate + Invite
  (the third step added at 19Q Item 2 rung 2). Lands the
  session in ``validated`` on a clean report, stays in ``draft`` on
  validation errors (the assignment pairs survive — the reconcile
  has run). Owns the saved-response confirmation detour that fires
  when Generate's reconcile would delete responses.
- ``POST /workflow/activate`` — runs Activate only. The Validate-page
  warnings-acknowledgement detour
  (``/validate?activate=1&return_to=...``) is preserved here: when
  the readiness report (recomputed on activation) has non-blocking
  findings, the route 303s to that URL before calling
  ``activate_session``. A failed Activate leaves the session
  ``validated`` (findings B8): every refusal comes before anything is
  written.

Per ``guide/segment_18F_workflow_optimization.md`` and the revised
``spec/workflow_card.md``.

Sequential best-effort runs with structured per-step error capture
in both routes. An expected failure (``_StepFailed``,
``LifecycleError``, ``ValueError``) is caught, audited via
``session.workflow_run_failed`` (with ``context.button`` carrying
``"prepare_session"`` or ``"activate_session"``), and surfaced as a
``super_status=failed`` 303 redirect. Any other exception from
Prepare's steps is rolled back and audited the same way, then
re-raised as a 500 (findings Bc7).
"""

from __future__ import annotations

import contextlib
import logging

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session
from starlette import status

from app.db.models import ReviewSession, User
from app.db.session import get_db
from app.services import (
    assignments,
    audit,
    close_again,
    due_actions,
    invitations,
    linked_apps,
    validation,
)
from app.services import session_lifecycle as lifecycle
from app.web import urls
from app.web.deps import (
    get_or_create_user,
    request_correlation_id,
    require_session_operator,
)
from app.web.routes_operator._shared import _REVERT_RETURN_TO, _redirect_url

router = APIRouter()
_log = logging.getLogger(__name__)


# Slugs the workflow routes accept as ``return_to``. Mirrors the
# operator revert allowlist plus ``home`` for the Session Home /
# no-card-present case so the warnings-detour URL builder can reuse
# the same plumbing.
_WORKFLOW_RETURN_TO = _REVERT_RETURN_TO | {"home"}


class _StepFailed(Exception):
    """Internal sentinel for a pre-condition failure inside a workflow
    chain (e.g. session not editable). Carries the audited message in
    ``args[0]`` and, like ``LifecycleError``, the ``code`` the redirect
    carries to the failure banner."""

    def __init__(self, message: str, *, code: str) -> None:
        super().__init__(message)
        self.code = code


def _failure_code(exc: Exception) -> str | None:
    """The ``super_error`` code for a caught failure: the
    ``LifecycleError`` / ``_StepFailed`` code, or none for a bare
    ``ValueError``. Never the message: the URL carries a code the
    card maps to fixed copy (``SUPER_ERROR_MESSAGES`` in
    ``app/web/views/_workflow_card.py``, findings O7), and the
    message stays in the audit event."""
    return getattr(exc, "code", None)


def _warnings_detour_url(session_id: str, return_to: str | None) -> str:
    """The Validate-page warnings-acknowledgement detour. Carries
    ``return_to`` through so the eventual ``/activate`` POST from
    that page lands the operator back on the workflow-card page."""
    base = f"/operator/sessions/{session_id}/validate?activate=1"
    if return_to in _WORKFLOW_RETURN_TO:
        return f"{base}&return_to={return_to}"
    return base


@router.post("/sessions/{session_id}/workflow/prepare")
def workflow_prepare(
    request: Request,
    return_to: str | None = Form(default=None),
    acknowledge_response_loss: str | None = Form(default=None),
    review_session: ReviewSession = Depends(require_session_operator),
    user: User = Depends(get_or_create_user),
    db: Session = Depends(get_db),
) -> RedirectResponse:
    """Run Generate + Validate + Invite as one click — the "Prepare"
    button. The Invite step landed at 19Q Item 2 rung 2 and is why
    `Create invites` could retire at rung 3.

    On a clean validation report the session flips ``draft →
    validated``; on validation errors the route stays in ``draft``
    with the per-issue right-column populated on the next render.

    ``acknowledge_response_loss="true"`` confirms the saved-response
    detour: the operator has seen the workflow card's confirmation
    and accepts that the reconcile will delete responses on pairs
    the current setup no longer produces and clear the groups it adds
    members to. Absent it, the route
    dry-runs the reconcile and detours to the confirmation when a
    run would delete responses.
    """
    correlation_id = request_correlation_id()

    # Pre-flight gate — Prepare runs only while the session is editable
    # (draft / validated). Ready sessions need to be reverted first.
    if not lifecycle.is_editable(review_session):
        return urls.redirect(
            request,
            url=_redirect_url(
                review_session.public_id,
                return_to,
                super_status="failed",
                super_button="prepare",
                super_step="precondition",
                super_error="not_editable",
            ),
            status_code=status.HTTP_303_SEE_OTHER,
        )

    # Saved-response confirmation detour. The Generate step reconciles
    # assignments, which deletes responses on pairs the current setup
    # no longer produces and clears the groups it adds members to.
    # Dry-run; if it would lose any response and
    # the operator hasn't acknowledged that, bounce to the workflow
    # card's confirmation banner. ``session_has_responses`` is a
    # cheap pre-check so a first preparation skips the dry-run.
    if acknowledge_response_loss != "true" and lifecycle.session_has_responses(db, review_session):
        try:
            impact = assignments.reconcile_impact(db, review_session)
        except ValueError:
            # A rule set the dry-run cannot load (a pydantic
            # ``ValidationError`` is a ``ValueError``): no detour. The run
            # below meets the same failure at its Generate step, which is
            # one unit that rolls back, and reports it there rather than
            # answering 500 (findings E3).
            impact = None
        if impact is not None and impact.responses_lost > 0:
            return urls.redirect(
                request,
                url=_redirect_url(review_session.public_id, return_to, prepare_confirm=True),
                status_code=status.HTTP_303_SEE_OTHER,
            )

    audit.write_event(
        db,
        event_type="session.workflow_run_started",
        summary=f"Prepare-session run started for {review_session.code}",
        actor_user_id=user.id,
        session=review_session,
        context={"button": "prepare_session"},
        correlation_id=correlation_id,
    )
    # Committed before the steps: Generate is one unit that rolls back
    # on failure (findings Bc4), which would take this row with it and
    # leave the run's failure with no start.
    db.commit()

    # Assigned before every call that can raise, so the handler below
    # always has the real step. There is no "unknown" case: the only
    # returns that carry no step are the precondition ones above, which
    # redirect with ``super_step`` and never reach this event.
    step = "generate"
    try:
        assignments.replace_assignments(
            db,
            review_session=review_session,
            user=user,
            correlation_id=correlation_id,
        )

        step = "validate"
        issues = validation.validate_session_setup(db, review_session)
        report = lifecycle.build_readiness_report(issues)
        if not report.can_activate:
            # Validation errors — session stays in ``draft``; the
            # card's failure signal line names the step and the
            # Validate page carries the diagnostic. The audit event
            # records the failure for observability.
            audit.write_event(
                db,
                event_type="session.workflow_run_failed",
                summary=(f"Prepare-session run failed for {review_session.code} at validate"),
                actor_user_id=user.id,
                session=review_session,
                context={
                    "button": "prepare_session",
                    "step": "validate",
                    "error_message": (
                        f"Validation reported "
                        f"{len(report.errors)} error"
                        f"{'' if len(report.errors) == 1 else 's'}."
                    ),
                },
                correlation_id=correlation_id,
            )
            # `write_event` flushes; nothing downstream commits on a
            # failure return, so without this the row dies with the
            # connection. 19O Item 7 entry 7.
            db.commit()
            return urls.redirect(
                request,
                url=_redirect_url(
                    review_session.public_id,
                    return_to,
                    super_status="failed",
                    super_button="prepare",
                    super_step="validate",
                    super_error="has_errors",
                ),
                status_code=status.HTTP_303_SEE_OTHER,
            )
        if lifecycle.is_draft(review_session):
            lifecycle.mark_validated(
                db,
                review_session=review_session,
                user=user,
                report=report,
                correlation_id=correlation_id,
            )

        # 19Q Item 2 rung 2 — Prepare creates the invitations.
        #
        # **After `mark_validated`, and only on the clean path.** Every
        # early return above leaves this unreached, which is the point:
        # a failed validation must not mint invitation rows for a setup
        # the operator is still fixing — the same reason
        # `_require_validated_or_ready` refuses invitations from
        # `draft`. Creating at the Generate step, before validate,
        # was considered and rejected for exactly that.
        #
        # Additive and idempotent, so a re-Prepare catches up without
        # disturbing anything: `generate_invitations` skips reviewers
        # who already have a row, so every existing token and state
        # survives while anyone newly eligible is picked up.
        #
        # **Outside the `is_draft` guard, though measurably nothing
        # turns on that today.** A mutation run moved this inside the
        # guard and the whole suite still passed, so the placement is
        # recorded rather than claimed: `replace_assignments` above
        # calls `invalidate_if_validated`, which means that by the time
        # control reaches here the session has *always* been through
        # `draft` and the guard is satisfied. Measured — a second
        # Prepare with nothing edited emits `session.invalidated` then
        # a second `session.validated`. The placement is therefore not
        # a reachable catch-up case; it is a refusal to couple
        # invitation creation to a lifecycle transition that happens to
        # occur one step earlier. If `replace_assignments` ever stops
        # invalidating, this still runs.
        #
        # Under Prepare's own `correlation_id`, so the
        # `invitations.generated` event joins the run rather than
        # looking like a separate operator action.
        step = "invite"
        invitations.generate_invitations(
            db,
            review_session=review_session,
            user=user,
            correlation_id=correlation_id,
        )
    except (_StepFailed, lifecycle.LifecycleError, ValueError) as exc:
        message = str(exc)
        audit.write_event(
            db,
            event_type="session.workflow_run_failed",
            summary=(f"Prepare-session run failed for {review_session.code} at {step}"),
            actor_user_id=user.id,
            session=review_session,
            context={
                "button": "prepare_session",
                "step": step,
                "error_message": message,
            },
            correlation_id=correlation_id,
        )
        # `write_event` flushes; nothing downstream commits on a
        # failure return, so without this the row dies with the
        # connection. 19O Item 7 entry 7.
        db.commit()
        return urls.redirect(
            request,
            url=_redirect_url(
                review_session.public_id,
                return_to,
                super_status="failed",
                super_button="prepare",
                super_step=step,
                super_error=_failure_code(exc),
            ),
            status_code=status.HTTP_303_SEE_OTHER,
        )
    except Exception as exc:
        # Anything the branch above does not expect (an `IntegrityError`,
        # an `OperationalError`) still answers 500, but the run's
        # committed `workflow_run_started` gets its failed row first
        # (findings Bc7). Rolled back before the write, so nothing the
        # failed step flushed lands with it; if the rollback or the write
        # fails (the database is gone), that is logged and the original
        # error is the one raised.
        try:
            db.rollback()
            audit.write_event(
                db,
                event_type="session.workflow_run_failed",
                summary=(f"Prepare-session run failed for {review_session.code} at {step}"),
                actor_user_id=user.id,
                session=review_session,
                context={
                    "button": "prepare_session",
                    "step": step,
                    "error_message": f"Unexpected error ({type(exc).__name__}).",
                },
                correlation_id=correlation_id,
            )
            db.commit()
        except Exception:
            _log.exception("could not record the failed Prepare run")
        raise

    return urls.redirect(
        request,
        url=_redirect_url(review_session.public_id, return_to),
        status_code=status.HTTP_303_SEE_OTHER,
    )


@router.post("/sessions/{session_id}/workflow/activate")
def workflow_activate(
    request: Request,
    return_to: str | None = Form(default=None),
    review_session: ReviewSession = Depends(require_session_operator),
    user: User = Depends(get_or_create_user),
    db: Session = Depends(get_db),
) -> RedirectResponse:
    """Activate the session — the solo "Activate" button.

    Pre-flight requires ``validated``; Prepare must have run first.
    When the readiness report (recomputed here) has non-blocking
    findings, the route 303s to the Validate-page warnings detour
    instead of activating directly. A failed Activate leaves the
    session ``validated`` (author's ruling, 2026-10-05; findings B8):
    every refusal — errors at re-validation, or a ``LifecycleError``
    from ``activate_session``'s own pre-checks — comes before anything
    is written, so there is nothing to roll back, and the card shows
    the failure banner over the state the session is still in.
    """
    correlation_id = request_correlation_id()

    # Pre-flight gates.
    if lifecycle.is_ready(review_session):
        return urls.redirect(
            request,
            url=_redirect_url(
                review_session.public_id,
                return_to,
                super_status="failed",
                super_button="activate",
                super_step="precondition",
                super_error="already_active",
            ),
            status_code=status.HTTP_303_SEE_OTHER,
        )
    if not lifecycle.is_validated(review_session):
        return urls.redirect(
            request,
            url=_redirect_url(
                review_session.public_id,
                return_to,
                super_status="failed",
                super_button="activate",
                super_step="precondition",
                super_error="not_validated",
            ),
            status_code=status.HTTP_303_SEE_OTHER,
        )

    audit.write_event(
        db,
        event_type="session.workflow_run_started",
        summary=f"Activate-session run started for {review_session.code}",
        actor_user_id=user.id,
        session=review_session,
        context={"button": "activate_session"},
        correlation_id=correlation_id,
    )

    try:
        # Recompute the readiness report so a setup edit that
        # happened between Prepare and Activate (e.g. an instrument
        # going inactive) is caught before the live flip.
        issues = validation.validate_session_setup(db, review_session)
        report = lifecycle.build_readiness_report(issues)
        if not report.can_activate:
            raise _StepFailed(
                f"Validation reported "
                f"{len(report.errors)} error"
                f"{'' if len(report.errors) == 1 else 's'}.",
                code="has_errors",
            )
        if report.has_non_blocking_findings:
            # Warnings detour. Operator acknowledges inline on the
            # Validate page; no failure emission here — the run is
            # paused at the acknowledgement step, not failed. The
            # started row is committed, as on every other return that
            # writes one, or it dies with the connection (findings Bc6).
            db.commit()
            return urls.redirect(
                request,
                url=_warnings_detour_url(review_session.public_id, return_to),
                status_code=status.HTTP_303_SEE_OTHER,
            )
        lifecycle.activate_session(
            db,
            review_session=review_session,
            user=user,
            report=report,
            acknowledge_warnings=False,
            correlation_id=correlation_id,
        )
    except (_StepFailed, lifecycle.LifecycleError, ValueError) as exc:
        # The session stays where it was. This used to call
        # `invalidate_session` here, under a comment about rolling back
        # `validated → ready` — but nothing above flips that before it
        # can raise, so the call only ever demoted a still-`validated`
        # session to `draft` (findings B8).
        message = str(exc)
        audit.write_event(
            db,
            event_type="session.workflow_run_failed",
            summary=(f"Activate-session run failed for {review_session.code} at activate"),
            actor_user_id=user.id,
            session=review_session,
            context={
                "button": "activate_session",
                "step": "activate",
                "error_message": message,
            },
            correlation_id=correlation_id,
        )
        # `write_event` flushes; nothing downstream commits on a
        # failure return, so without this the row dies with the
        # connection. 19O Item 7 entry 7.
        db.commit()
        return urls.redirect(
            request,
            url=_redirect_url(
                review_session.public_id,
                return_to,
                super_status="failed",
                super_button="activate",
                super_step="activate",
                super_error=_failure_code(exc),
            ),
            status_code=status.HTTP_303_SEE_OTHER,
        )

    return urls.redirect(
        request,
        url=_redirect_url(review_session.public_id, return_to),
        status_code=status.HTTP_303_SEE_OTHER,
    )


@router.post("/sessions/{session_id}/workflow/close")
def workflow_close(
    request: Request,
    return_to: str | None = Form(default=None),
    review_session: ReviewSession = Depends(require_session_operator),
    user: User = Depends(get_or_create_user),
    db: Session = Depends(get_db),
) -> RedirectResponse:
    """Close the session — Row 2's "Close session" button.

    Flips ``ready → expired`` and closes every instrument
    (``accepting_responses=False``). Responses (drafts +
    submitted) are preserved; what reviewers can still read is the
    visibility policy's call. The session can be
    reopened by clicking Revert to draft, which goes through the
    shared ``/sessions/{id}/revert`` route — that path accepts
    ``expired`` as a valid starting state alongside ``ready``.
    """
    correlation_id = request_correlation_id()
    if not lifecycle.is_ready(review_session):
        return urls.redirect(
            request,
            url=_redirect_url(
                review_session.public_id,
                return_to,
                super_status="failed",
                super_button="close",
                super_step="precondition",
                super_error="not_ready",
            ),
            status_code=status.HTTP_303_SEE_OTHER,
        )
    try:
        lifecycle.expire_session(
            db,
            review_session=review_session,
            user=user,
            correlation_id=correlation_id,
        )
    except lifecycle.LifecycleError as exc:
        return urls.redirect(
            request,
            url=_redirect_url(
                review_session.public_id,
                return_to,
                super_status="failed",
                super_button="close",
                super_step="close",
                super_error=exc.code,
            ),
            status_code=status.HTTP_303_SEE_OTHER,
        )
    return urls.redirect(
        request,
        url=_redirect_url(review_session.public_id, return_to),
        status_code=status.HTTP_303_SEE_OTHER,
    )


@router.post("/sessions/{session_id}/workflow/close-again")
def workflow_close_again(
    request: Request,
    return_to: str | None = Form(default=None),
    review_session: ReviewSession = Depends(require_session_operator),
    user: User = Depends(get_or_create_user),
    db: Session = Depends(get_db),
) -> RedirectResponse:
    """*Close again* (segment 20V): a Draft session that has run returns
    to Closed, keeping its responses (``close_again.close_from_draft``).
    A refusal redirects with its code; on ``has_errors`` the card quotes
    what blocks it, re-read when the page renders."""
    try:
        close_again.close_from_draft(
            db,
            review_session=review_session,
            user=user,
            correlation_id=request_correlation_id(),
        )
    except lifecycle.LifecycleError as exc:
        code = _failure_code(exc)
        return urls.redirect(
            request,
            url=_redirect_url(
                review_session.public_id,
                return_to,
                super_status="failed",
                super_button="close_again",
                super_step="validate" if code == close_again.BLOCKED else "precondition",
                super_error=code,
            ),
            status_code=status.HTTP_303_SEE_OTHER,
        )
    return urls.redirect(
        request,
        url=_redirect_url(review_session.public_id, return_to),
        status_code=status.HTTP_303_SEE_OTHER,
    )


@router.post("/sessions/{session_id}/workflow/release-responses")
def workflow_release_responses(
    request: Request,
    return_to: str | None = Form(default=None),
    review_session: ReviewSession = Depends(require_session_operator),
    user: User = Depends(get_or_create_user),
    db: Session = Depends(get_db),
) -> RedirectResponse:
    """Force-release the session's response window — Row 3's
    "Release responses" button. Stamps ``responses_release_at
    = now()`` and clears any prior ``responses_release_until``,
    overriding the schedule the operator set during edit.
    """
    correlation_id = request_correlation_id()
    if lifecycle.is_archived(review_session):
        return urls.redirect(
            request,
            url=_redirect_url(
                review_session.public_id,
                return_to,
                super_status="failed",
                super_button="release_responses",
                super_step="precondition",
                super_error="archived_release",
            ),
            status_code=status.HTTP_303_SEE_OTHER,
        )
    if linked_apps.locks(review_session, linked_apps.Lock.RELEASE):
        # The linked application shows results in Review Robin's place
        # (segment 23E); the card does not offer the button.
        return urls.redirect(
            request,
            url=_redirect_url(
                review_session.public_id,
                return_to,
                super_status="failed",
                super_button="release_responses",
                super_step="precondition",
                super_error="linked_release",
            ),
            status_code=status.HTTP_303_SEE_OTHER,
        )
    if not lifecycle.is_expired(review_session):
        # Only a closed session's window opens (findings 2026-11-20
        # corpus B5); the card offers the button only then.
        return urls.redirect(
            request,
            url=_redirect_url(
                review_session.public_id,
                return_to,
                super_status="failed",
                super_button="release_responses",
                super_step="precondition",
                super_error="open_release",
            ),
            status_code=status.HTTP_303_SEE_OTHER,
        )
    try:
        lifecycle.release_responses_now(
            db,
            review_session=review_session,
            user=user,
            correlation_id=correlation_id,
        )
    except lifecycle.SessionStateConflict as exc:
        # Archived, or reopened, since the check above (findings Bc4):
        # the same answers.
        return urls.redirect(
            request,
            url=_redirect_url(
                review_session.public_id,
                return_to,
                super_status="failed",
                super_button="release_responses",
                super_step="precondition",
                super_error={
                    "archived": "archived_release",
                    "linked": "linked_release",
                }.get(exc.code or "", "open_release"),
            ),
            status_code=status.HTTP_303_SEE_OTHER,
        )
    return urls.redirect(
        request,
        url=_redirect_url(review_session.public_id, return_to),
        status_code=status.HTTP_303_SEE_OTHER,
    )


@router.post("/sessions/{session_id}/workflow/stop-release")
def workflow_stop_release(
    request: Request,
    return_to: str | None = Form(default=None),
    review_session: ReviewSession = Depends(require_session_operator),
    user: User = Depends(get_or_create_user),
    db: Session = Depends(get_db),
) -> RedirectResponse:
    """Close the response-release window — Row 3's "Stop
    releasing responses" button. Stamps
    ``responses_release_until = now()``, mirror of the release
    flow.
    """
    correlation_id = request_correlation_id()
    if lifecycle.is_archived(review_session):
        return urls.redirect(
            request,
            url=_redirect_url(
                review_session.public_id,
                return_to,
                super_status="failed",
                super_button="stop_release",
                super_step="precondition",
                super_error="archived_stop_release",
            ),
            status_code=status.HTTP_303_SEE_OTHER,
        )
    if linked_apps.locks(review_session, linked_apps.Lock.RELEASE):
        # No window to stop on a linked session (segment 23E); the card
        # does not offer the button, and a stamp would outlive Unlink.
        return urls.redirect(
            request,
            url=_redirect_url(
                review_session.public_id,
                return_to,
                super_status="failed",
                super_button="stop_release",
                super_step="precondition",
                super_error="linked_release",
            ),
            status_code=status.HTTP_303_SEE_OTHER,
        )
    if not lifecycle.is_expired(review_session):
        # Only a closed session's window opens (findings 2026-11-20
        # corpus B5); the card offers the button only then.
        return urls.redirect(
            request,
            url=_redirect_url(
                review_session.public_id,
                return_to,
                super_status="failed",
                super_button="stop_release",
                super_step="precondition",
                super_error="open_stop_release",
            ),
            status_code=status.HTTP_303_SEE_OTHER,
        )
    try:
        lifecycle.stop_responses_release(
            db,
            review_session=review_session,
            user=user,
            correlation_id=correlation_id,
        )
    except lifecycle.SessionStateConflict as exc:
        # Archived, or reopened, since the check above (findings Bc4):
        # the same answers.
        return urls.redirect(
            request,
            url=_redirect_url(
                review_session.public_id,
                return_to,
                super_status="failed",
                super_button="stop_release",
                super_step="precondition",
                super_error={
                    "archived": "archived_stop_release",
                    "linked": "linked_release",
                }.get(exc.code or "", "open_stop_release"),
            ),
            status_code=status.HTTP_303_SEE_OTHER,
        )
    return urls.redirect(
        request,
        url=_redirect_url(review_session.public_id, return_to),
        status_code=status.HTTP_303_SEE_OTHER,
    )


@router.post("/sessions/{session_id}/workflow/archive")
def workflow_archive(
    request: Request,
    review_session: ReviewSession = Depends(require_session_operator),
    user: User = Depends(get_or_create_user),
    db: Session = Depends(get_db),
) -> RedirectResponse:
    """Archive the session — Row 3's "Archive session" button.

    Accepts any non-archived state; the underlying service
    records the from-state in the audit event. Redirects to
    the archived-sessions index so the operator sees their
    just-archived row in context.
    """
    correlation_id = request_correlation_id()
    # ``already_archived`` is the only path that raises now. Drop the
    # user back to the lobby's archived index either way — they'll see
    # the row there.
    with contextlib.suppress(lifecycle.LifecycleError):
        lifecycle.archive_session(
            db,
            review_session=review_session,
            user=user,
            correlation_id=correlation_id,
        )
    return urls.redirect(
        request,
        url="/operator/sessions/archived",
        status_code=status.HTTP_303_SEE_OTHER,
    )


@router.post("/sessions/{session_id}/workflow/due-done")
def workflow_due_done(
    request: Request,
    kind: str = Form(...),
    offset_index: int = Form(...),
    offset: str = Form(...),
    anchor_at: str = Form(...),
    return_to: str | None = Form(default=None),
    review_session: ReviewSession = Depends(require_session_operator),
    user: User = Depends(get_or_create_user),
    db: Session = Depends(get_db),
) -> RedirectResponse:
    """Mark a due send prompt as done — the Workflow card's *Mark as
    done* (14F rung 5b), while scheduled email is off. An entry no longer
    due (handled in another tab, its offset changed) just redirects: the
    page drawn next shows what is due now."""
    with contextlib.suppress(due_actions.NotDue):
        due_actions.mark_done(
            db,
            review_session,
            kind=kind,
            offset_index=offset_index,
            offset=offset,
            anchor_at=anchor_at,
            user=user,
            correlation_id=request_correlation_id(),
        )
    return urls.redirect(
        request,
        url=_redirect_url(review_session.public_id, return_to),
        status_code=status.HTTP_303_SEE_OTHER,
    )
