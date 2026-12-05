"""Coverage for the Workflow card's Prepare + Activate buttons —
Segment 18F Part 1 split. Pins the failure paths, audit events,
right-column failure banner, and reconcile-detour mechanics for
both buttons.

Filename kept from the pre-18F super-button era for git history;
the super-button itself is gone — every test below exercises one
or both of the new ``POST /workflow/prepare`` and
``POST /workflow/activate`` routes.
"""

from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import (
    Assignment,
    AuditEvent,
    InstrumentResponseField,
    Invitation,
    Response,
    Reviewee,
    Reviewer,
    ReviewSession,
)
from app.services import session_lifecycle as lifecycle

from ._full_matrix import pin_full_matrix_on_all_instruments
from ._public_id import public_id


def _make_session(client: TestClient, db: Session, *, code: str) -> ReviewSession:
    response = client.post(
        "/operator/sessions",
        data={"name": f"WSB-{code}", "code": code, "description": "d"},
        follow_redirects=False,
    )
    assert response.status_code == 303, response.text
    return db.execute(select(ReviewSession).where(ReviewSession.code == code)).scalar_one()


def _seed_pair_plus_pinned(client: TestClient, db: Session, *, code: str) -> ReviewSession:
    review_session = _make_session(client, db, code=code)
    client.post(
        f"/operator/sessions/{review_session.public_id}/reviewers/import",
        files={
            "file": (
                "r.csv",
                b"ReviewerName,ReviewerEmail\nAlice,alice@example.edu\n",
                "text/csv",
            )
        },
        follow_redirects=False,
    )
    client.post(
        f"/operator/sessions/{review_session.public_id}/reviewees/import",
        files={
            "file": (
                "e.csv",
                b"RevieweeName,RevieweeEmail\nCarol,carol@example.edu\n",
                "text/csv",
            )
        },
        follow_redirects=False,
    )
    # Wave 5 PR 5.2 — the auto-seeded "Full Matrix" SessionRuleSet
    # retired; lazily materialise one via the shared helper.
    pin_full_matrix_on_all_instruments(db, review_session.id)
    db.refresh(review_session)
    return review_session


def _seed_two_reviewers_plus_pinned(client: TestClient, db: Session, *, code: str) -> ReviewSession:
    """`_seed_pair_plus_pinned` with a second reviewer, for the cases
    that need one reviewer to change eligibility while another holds
    an invitation."""
    review_session = _make_session(client, db, code=code)
    client.post(
        f"/operator/sessions/{review_session.public_id}/reviewers/import",
        files={
            "file": (
                "r.csv",
                b"ReviewerName,ReviewerEmail\nAlice,alice@example.edu\nBob,bob@example.edu\n",
                "text/csv",
            )
        },
        follow_redirects=False,
    )
    client.post(
        f"/operator/sessions/{review_session.public_id}/reviewees/import",
        files={
            "file": (
                "e.csv",
                b"RevieweeName,RevieweeEmail\nCarol,carol@example.edu\n",
                "text/csv",
            )
        },
        follow_redirects=False,
    )
    pin_full_matrix_on_all_instruments(db, review_session.id)
    db.refresh(review_session)
    return review_session


def _full_activation(
    client: TestClient,
    session_id: int,
    *,
    return_to: str | None = None,
    acknowledge_response_loss: bool = False,
) -> tuple:
    """End-to-end Prepare + Activate convenience for tests that just
    want the session ``ready``. Returns the two responses."""
    data: dict[str, str] = {}
    if return_to is not None:
        data["return_to"] = return_to
    if acknowledge_response_loss:
        data["acknowledge_response_loss"] = "true"
    prepare = client.post(
        f"/operator/sessions/{public_id(session_id)}/workflow/prepare",
        data=data,
        follow_redirects=False,
    )
    # Activate carries no acknowledge_response_loss form field.
    activate_data = {"return_to": return_to} if return_to is not None else {}
    activate = client.post(
        f"/operator/sessions/{public_id(session_id)}/workflow/activate",
        data=activate_data,
        follow_redirects=False,
    )
    return prepare, activate


def _attach_response(db: Session, *, assignment: Assignment, key: str) -> int:
    """Attach one ``Response`` to ``assignment`` and return its id.

    Builds the response-type definition + instrument field the
    ``Response`` row needs; ``key`` makes both unique per session /
    instrument."""
    field = InstrumentResponseField(
        instrument_id=assignment.instrument_id,
        field_key=key,
        label="Score",
        _inline_data_type="Integer",
        _inline_response_type=f"RT-{key}",
    )
    db.add(field)
    db.flush()
    response = Response(
        assignment_id=assignment.id,
        response_field_id=field.id,
        value="5",
    )
    db.add(response)
    db.flush()
    db.commit()
    return response.id


def _seed_reverted_session_with_response(
    client: TestClient, db: Session, *, code: str
) -> ReviewSession:
    """Activate a seeded session, record one response, then revert it
    to draft. The roster is unchanged, so re-preparing reconciles
    with no response loss."""
    review_session = _seed_pair_plus_pinned(client, db, code=code)
    _full_activation(client, review_session.id)
    db.refresh(review_session)
    assert lifecycle.is_ready(review_session)

    assignment = (
        db.execute(select(Assignment).where(Assignment.session_id == review_session.id))
        .scalars()
        .first()
    )
    assert assignment is not None
    _attach_response(db, assignment=assignment, key="prepbtn")

    client.post(
        f"/operator/sessions/{review_session.public_id}/revert",
        data={"confirm": "true"},
        follow_redirects=False,
    )
    db.refresh(review_session)
    assert lifecycle.is_draft(review_session)
    return review_session


def _seed_session_with_droppable_response(
    client: TestClient, db: Session, *, code: str
) -> ReviewSession:
    """Seed a draft session where re-preparing will drop a pair that
    holds a response — same setup as the pre-18F variant, restated
    here for clarity.

    Reviewer ``Sam`` and reviewee ``Sam`` share an email; Full
    Matrix pairs them as a self-review. After activating, recording
    a response on that self-pair, and reverting to draft, ``Sam``-
    as-a-reviewee is marked ``inactive`` — so the next reconcile
    drops the (Sam, Sam) pair and would delete its response.

    Pre-2026-05-26 this seed flipped
    ``session_rule_sets.exclude_self_reviews`` to ``True`` to
    achieve the same drop; that path is gone now that the project-
    wide policy keeps ``excludeSelfReviews=False`` everywhere
    (``spec/assignments.md`` "Self-review policy").

    Reviewee ``Dan`` is along for the ride so every reviewer /
    reviewee keeps ≥1 assignment after the drop — validation stays
    clean either side of the reconcile."""
    review_session = _make_session(client, db, code=code)
    client.post(
        f"/operator/sessions/{review_session.public_id}/reviewers/import",
        files={
            "file": (
                "r.csv",
                b"ReviewerName,ReviewerEmail\nSam,sam@example.edu\nTom,tom@example.edu\n",
                "text/csv",
            )
        },
        follow_redirects=False,
    )
    client.post(
        f"/operator/sessions/{review_session.public_id}/reviewees/import",
        files={
            "file": (
                "e.csv",
                b"RevieweeName,RevieweeEmail\nSam,sam@example.edu\nDan,dan@example.edu\n",
                "text/csv",
            )
        },
        follow_redirects=False,
    )
    pin_full_matrix_on_all_instruments(db, review_session.id)

    _full_activation(client, review_session.id)
    db.refresh(review_session)
    assert lifecycle.is_ready(review_session)

    self_pair = (
        db.execute(
            select(Assignment)
            .join(Reviewer, Reviewer.id == Assignment.reviewer_id)
            .join(Reviewee, Reviewee.id == Assignment.reviewee_id)
            .where(
                Assignment.session_id == review_session.id,
                Reviewer.email == "sam@example.edu",
                Reviewee.email_or_identifier == "sam@example.edu",
            )
        )
        .scalars()
        .one()
    )
    _attach_response(db, assignment=self_pair, key="selfpair")

    client.post(
        f"/operator/sessions/{review_session.public_id}/revert",
        data={"confirm": "true"},
        follow_redirects=False,
    )
    db.refresh(review_session)
    assert lifecycle.is_draft(review_session)

    # Add a Link 1 / 2 filter rule that excludes self-pairs
    # (``reviewee.email IS DIFFERENT FROM reviewer.email``). The
    # next reconcile drops the (Sam, Sam) pair and orphans its
    # response — exercising the response-loss detour without
    # depending on the retired ``exclude_self_reviews`` desugar
    # (project-wide policy: ``excludeSelfReviews`` is always
    # False at the engine layer — see ``spec/assignments.md``
    # "Self-review policy"). This is the recommended operator
    # path for suppressing self-reviews.
    from app.db.models import SessionRuleSet

    rule_set = db.execute(
        select(SessionRuleSet).where(SessionRuleSet.session_id == review_session.id)
    ).scalar_one()
    rule_set.rules_json = [
        {
            "id": "no-self",
            "kind": "COMPOSITE",
            "enabled": True,
            "op": "AND",
            "rules": [
                {
                    "id": "no-self-r0",
                    "kind": "MATCH",
                    "enabled": True,
                    "predicate": {
                        "field": "reviewee.email",
                        "operator": "different_from",
                        "operand": "reviewer.email",
                        "case_sensitive": False,
                    },
                }
            ],
        }
    ]
    db.flush()
    db.commit()
    return review_session


def _response_count(db: Session, session_id: int) -> int:
    return len(
        list(
            db.execute(
                select(Response.id)
                .join(Assignment, Assignment.id == Response.assignment_id)
                .where(Assignment.session_id == session_id)
            ).scalars()
        )
    )


def _audit_event_types(db: Session, session_id: int) -> list[str]:
    rows = list(
        db.execute(
            select(AuditEvent.event_type)
            .where(AuditEvent.session_id == session_id)
            .order_by(AuditEvent.id)
        ).scalars()
    )
    return rows


# --------------------------------------------------------------------------- #
# Happy path: Prepare → Activate lands the session in ``ready``.
# --------------------------------------------------------------------------- #


def test_prepare_lands_session_in_validated_and_audits(client: TestClient, db: Session) -> None:
    review_session = _seed_pair_plus_pinned(client, db, code="happy-prep")

    response = client.post(
        f"/operator/sessions/{review_session.public_id}/workflow/prepare",
        data={"return_to": "assignments"},
        follow_redirects=False,
    )
    assert response.status_code == 303, response.text
    assert response.headers["location"] == (
        f"/operator/sessions/{review_session.public_id}/assignments"
    )

    db.refresh(review_session)
    assert lifecycle.is_validated(review_session)

    types = _audit_event_types(db, review_session.id)
    assert "session.workflow_run_started" in types
    assert "assignments.generated" in types
    assert "session.validated" in types
    assert "session.workflow_run_failed" not in types


def test_activate_after_prepare_lands_session_in_ready_and_audits(
    client: TestClient, db: Session
) -> None:
    review_session = _seed_pair_plus_pinned(client, db, code="happy-act")
    _full_activation(client, review_session.id, return_to="assignments")

    db.refresh(review_session)
    assert lifecycle.is_ready(review_session)

    types = _audit_event_types(db, review_session.id)
    # Two ``workflow_run_started`` events — one per button.
    assert types.count("session.workflow_run_started") == 2
    assert "assignments.generated" in types
    assert "session.validated" in types
    assert "session.activated" in types
    assert "session.workflow_run_failed" not in types


def test_prepare_redirects_to_session_home_without_return_to(
    client: TestClient, db: Session
) -> None:
    review_session = _seed_pair_plus_pinned(client, db, code="happy-home-prep")
    response = client.post(
        f"/operator/sessions/{review_session.public_id}/workflow/prepare",
        follow_redirects=False,
    )
    assert response.status_code == 303
    assert response.headers["location"] == (f"/operator/sessions/{review_session.public_id}")


def test_activate_redirects_to_session_home_without_return_to(
    client: TestClient, db: Session
) -> None:
    review_session = _seed_pair_plus_pinned(client, db, code="happy-home-act")
    client.post(
        f"/operator/sessions/{review_session.public_id}/workflow/prepare",
        follow_redirects=False,
    )
    response = client.post(
        f"/operator/sessions/{review_session.public_id}/workflow/activate",
        follow_redirects=False,
    )
    assert response.status_code == 303
    assert response.headers["location"] == (f"/operator/sessions/{review_session.public_id}")


def test_activate_with_errors_at_revalidation_stays_validated(
    client: TestClient, db: Session, monkeypatch
) -> None:
    """State 4Err: the session is ``validated`` but a fresh validation
    finds errors. Activate refuses — and leaves the session where it
    was. It used to call ``invalidate_session`` on the way out and drop
    it to ``draft`` (findings B8; author's ruling 2026-10-05)."""
    from app.schemas.validation import Severity, ValidationIssue
    from app.web.routes_operator import _workflow

    review_session = _seed_pair_plus_pinned(client, db, code="act-4err")
    client.post(
        f"/operator/sessions/{review_session.public_id}/workflow/prepare",
        follow_redirects=False,
    )
    db.refresh(review_session)
    assert lifecycle.is_validated(review_session)

    monkeypatch.setattr(
        _workflow.validation,
        "validate_session_setup",
        lambda db, session: [
            ValidationIssue(severity=Severity.error, source="instruments", message="broken")
        ],
    )
    response = client.post(
        f"/operator/sessions/{review_session.public_id}/workflow/activate",
        follow_redirects=False,
    )

    assert response.status_code == 303
    assert "super_status=failed" in response.headers["location"]
    db.expire_all()
    review_session = db.get(ReviewSession, review_session.id)
    assert review_session is not None
    assert lifecycle.is_validated(review_session)
    assert not db.execute(
        select(AuditEvent).where(
            AuditEvent.session_id == review_session.id,
            AuditEvent.event_type == "session.invalidated",
        )
    ).first()


# --------------------------------------------------------------------------- #
# Failure: Prepare's Validate step finds errors.
# --------------------------------------------------------------------------- #


def test_prepare_validate_failure_lands_in_draft_and_audits(
    client: TestClient, db: Session
) -> None:
    """Empty rosters → Generate produces zero pairs → Validate
    surfaces errors → Prepare stays in draft and 303s with
    super_status=failed&super_button=prepare&super_step=validate."""
    review_session = _make_session(client, db, code="fail-validate")
    pin_full_matrix_on_all_instruments(db, review_session.id)
    db.refresh(review_session)

    response = client.post(
        f"/operator/sessions/{review_session.public_id}/workflow/prepare",
        data={"return_to": "assignments"},
        follow_redirects=False,
    )
    assert response.status_code == 303
    location = response.headers["location"]
    assert location.startswith(f"/operator/sessions/{review_session.public_id}/assignments?")
    assert "super_status=failed" in location
    assert "super_button=prepare" in location
    assert "super_step=validate" in location

    db.refresh(review_session)
    assert lifecycle.is_draft(review_session)

    types = _audit_event_types(db, review_session.id)
    assert "session.workflow_run_started" in types
    assert "session.workflow_run_failed" in types
    assert "session.validated" not in types
    assert "session.activated" not in types


# --------------------------------------------------------------------------- #
# Pre-flight gates.
# --------------------------------------------------------------------------- #


def test_activate_refuses_when_session_already_ready(client: TestClient, db: Session) -> None:
    review_session = _seed_pair_plus_pinned(client, db, code="precondition-ready")
    _full_activation(client, review_session.id)
    db.refresh(review_session)
    assert lifecycle.is_ready(review_session)

    response = client.post(
        f"/operator/sessions/{review_session.public_id}/workflow/activate",
        data={"return_to": "assignments"},
        follow_redirects=False,
    )
    assert response.status_code == 303
    location = response.headers["location"]
    assert "super_status=failed" in location
    assert "super_button=activate" in location
    assert "super_step=precondition" in location


def test_activate_refuses_when_session_not_prepared(client: TestClient, db: Session) -> None:
    """Pre-flight gate — Activate runs only after Prepare has flipped
    the session to ``validated``. A draft session activates with
    super_button=activate&super_step=precondition."""
    review_session = _seed_pair_plus_pinned(client, db, code="precondition-draft")
    response = client.post(
        f"/operator/sessions/{review_session.public_id}/workflow/activate",
        data={"return_to": "assignments"},
        follow_redirects=False,
    )
    assert response.status_code == 303
    location = response.headers["location"]
    assert "super_status=failed" in location
    assert "super_button=activate" in location
    assert "super_step=precondition" in location


# --------------------------------------------------------------------------- #
# Right-column failure banner.
# --------------------------------------------------------------------------- #


def test_prepare_failure_banner_renders_in_right_column(client: TestClient, db: Session) -> None:
    review_session = _seed_pair_plus_pinned(client, db, code="banner-prep")
    body = client.get(
        f"/operator/sessions/{review_session.public_id}/assignments"
        f"?super_status=failed&super_button=prepare&super_step=validate"
        f"&super_error=has_errors"
    ).text
    assert 'id="next-action-super-failure-banner"' in body
    assert "Prepare session failed" in body
    assert "Validate setup" in body
    assert "Validation reported errors. The Validate page lists them." in body


def test_prepare_failure_quotes_the_first_validation_error(client: TestClient, db: Session) -> None:
    """A failed Prepare quotes the first error on the card, so the
    operator need not open the Validate page to learn why (author,
    2026-12-05): here, an End already passed."""
    from datetime import UTC, datetime, timedelta

    review_session = _seed_pair_plus_pinned(client, db, code="banner-first-err")
    review_session.deadline = datetime.now(UTC) - timedelta(days=1)
    db.commit()
    response = client.post(
        f"/operator/sessions/{review_session.public_id}/workflow/prepare",
        data={"return_to": "assignments"},
    )
    body = response.text
    assert "Prepare session failed" in body
    assert "data-super-failure-first-error" in body
    assert "End has passed: activating would close the session at once." in body
    assert "Validation reported errors. The Validate page lists them." not in body


def test_activate_failure_banner_renders_in_right_column(client: TestClient, db: Session) -> None:
    review_session = _seed_pair_plus_pinned(client, db, code="banner-act")
    body = client.get(
        f"/operator/sessions/{review_session.public_id}/assignments"
        f"?super_status=failed&super_button=activate&super_step=activate"
        f"&super_error=needs_acknowledge"
    ).text
    assert 'id="next-action-super-failure-banner"' in body
    assert "Activate session failed" in body
    assert "Activation requires acknowledging the warnings." in body


def test_failure_banner_shows_no_text_from_the_url(client: TestClient, db: Session) -> None:
    """``super_error`` is a code the card maps to fixed copy; a link
    carrying a sentence, or any unlisted code, adds no line under the
    headline, so a link cannot put its own words on the card (findings
    O7)."""
    review_session = _seed_pair_plus_pinned(client, db, code="banner-url")
    body = client.get(
        f"/operator/sessions/{review_session.public_id}"
        f"?super_status=failed&super_button=activate&super_step=activate"
        f"&super_error=Your+session+is+compromised.+Call+555-0100."
    ).text
    assert 'id="next-action-super-failure-banner"' in body
    assert "Activate session failed" in body
    assert "compromised" not in body
    assert "555-0100" not in body


# --------------------------------------------------------------------------- #
# Saved-response confirmation detour — now on Prepare (18F Part 1).
# --------------------------------------------------------------------------- #


def test_prepare_runs_through_when_reconcile_deletes_no_responses(
    client: TestClient, db: Session
) -> None:
    """A reverted session whose roster is unchanged reconciles with no
    response loss — Prepare runs straight through with no
    confirmation detour, and the saved response survives."""
    review_session = _seed_reverted_session_with_response(client, db, code="no-loss")
    assert _response_count(db, review_session.id) == 1

    response = client.post(
        f"/operator/sessions/{review_session.public_id}/workflow/prepare",
        data={"return_to": "assignments"},
        follow_redirects=False,
    )
    assert response.status_code == 303
    assert response.headers["location"] == (
        f"/operator/sessions/{review_session.public_id}/assignments"
    )

    db.refresh(review_session)
    assert lifecycle.is_validated(review_session)
    assert _response_count(db, review_session.id) == 1


def test_prepare_detours_when_reconcile_would_delete_responses(
    client: TestClient, db: Session
) -> None:
    """When the reconcile would drop a pair that holds a response,
    Prepare 303s to ``?prepare_confirm=responses`` instead of running."""
    review_session = _seed_session_with_droppable_response(client, db, code="loss-detour")
    assert _response_count(db, review_session.id) == 1

    response = client.post(
        f"/operator/sessions/{review_session.public_id}/workflow/prepare",
        data={"return_to": "assignments"},
        follow_redirects=False,
    )
    assert response.status_code == 303
    assert response.headers["location"] == (
        f"/operator/sessions/{review_session.public_id}/assignments?prepare_confirm=responses"
    )

    db.refresh(review_session)
    assert lifecycle.is_draft(review_session)
    assert _response_count(db, review_session.id) == 1


def test_prepare_acknowledged_loss_regenerates_and_validates(
    client: TestClient, db: Session
) -> None:
    """``acknowledge_response_loss=true`` runs past the detour: the
    orphaned self-pair and its response are deleted and the session
    lands in ``validated``."""
    review_session = _seed_session_with_droppable_response(client, db, code="loss-ack")
    assert _response_count(db, review_session.id) == 1

    response = client.post(
        f"/operator/sessions/{review_session.public_id}/workflow/prepare",
        data={
            "return_to": "assignments",
            "acknowledge_response_loss": "true",
        },
        follow_redirects=False,
    )
    assert response.status_code == 303
    assert response.headers["location"] == (
        f"/operator/sessions/{review_session.public_id}/assignments"
    )

    db.refresh(review_session)
    assert lifecycle.is_validated(review_session)
    assert _response_count(db, review_session.id) == 0


def test_prepare_confirm_banner_renders_on_host_page(client: TestClient, db: Session) -> None:
    """The Workflow card renders the saved-response confirmation
    banner with the reconcile impact counts when a Prepare run
    would delete responses."""
    review_session = _seed_session_with_droppable_response(client, db, code="loss-banner")
    body = client.get(
        f"/operator/sessions/{review_session.public_id}/assignments?prepare_confirm=responses"
    ).text
    assert 'id="next-action-prepare-confirm-banner"' in body
    normalized = " ".join(body.split())
    assert "Preparing will delete 1 saved response." in normalized
    assert "drops 1 assignment pair" in normalized
    assert "Regenerate &amp; prepare" in body
    assert "Cancel" in body


def test_prepare_confirm_param_ignored_when_no_responses_lost(
    client: TestClient, db: Session
) -> None:
    """A stale ``?prepare_confirm=responses`` renders no banner when
    a run would delete no responses — the builder dry-runs the
    reconcile and guards on its impact, not on whether responses
    merely exist."""
    review_session = _seed_reverted_session_with_response(client, db, code="no-banner")
    body = client.get(
        f"/operator/sessions/{review_session.public_id}/assignments?prepare_confirm=responses"
    ).text
    assert 'id="next-action-prepare-confirm-banner"' not in body


# --------------------------------------------------------------------------- #
# Close session (ready → expired) + Revert from expired
# --------------------------------------------------------------------------- #


def test_workflow_close_flips_ready_to_expired_and_closes_instruments(
    client: TestClient, db: Session
) -> None:
    """POST ``/workflow/close`` on a ``ready`` session flips it to
    ``expired`` and sets ``accepting_responses=False`` on every
    instrument that was open."""
    review_session = _seed_pair_plus_pinned(client, db, code="close-ready")
    _full_activation(client, review_session.id)
    db.refresh(review_session)
    assert lifecycle.is_ready(review_session)

    from app.db.models import Instrument

    open_instrument_ids_pre = [
        i.id
        for i in db.execute(
            select(Instrument).where(Instrument.session_id == review_session.id)
        ).scalars()
        if i.accepting_responses
    ]
    assert open_instrument_ids_pre, "test seed should leave ≥1 open instrument"

    resp = client.post(
        f"/operator/sessions/{review_session.public_id}/workflow/close",
        follow_redirects=False,
    )
    assert resp.status_code == 303
    db.refresh(review_session)
    assert lifecycle.is_expired(review_session)

    for instrument in db.execute(
        select(Instrument).where(Instrument.session_id == review_session.id)
    ).scalars():
        assert instrument.accepting_responses is False

    audit_rows = list(
        db.execute(
            select(AuditEvent).where(
                AuditEvent.session_id == review_session.id,
                AuditEvent.event_type == "session.expired",
            )
        ).scalars()
    )
    assert len(audit_rows) == 1
    assert audit_rows[0].detail is not None
    assert audit_rows[0].detail["counts"]["closed_instruments"] == len(open_instrument_ids_pre)


def test_workflow_close_rejects_when_session_not_ready(client: TestClient, db: Session) -> None:
    """``/workflow/close`` from a non-``ready`` session 303s with a
    failure-banner redirect rather than mutating state."""
    review_session = _seed_pair_plus_pinned(client, db, code="close-draft")
    db.refresh(review_session)
    assert lifecycle.is_draft(review_session)

    resp = client.post(
        f"/operator/sessions/{review_session.public_id}/workflow/close",
        follow_redirects=False,
    )
    assert resp.status_code == 303
    assert "super_status=failed" in resp.headers["location"]
    assert "super_button=close" in resp.headers["location"]
    db.refresh(review_session)
    assert lifecycle.is_draft(review_session)


def test_revert_from_expired_returns_session_to_draft(client: TestClient, db: Session) -> None:
    """Once the operator closes a session, Revert to draft reopens it
    for editing — same ``/sessions/{id}/revert`` route, the service
    accepts ``expired`` alongside ``ready``."""
    review_session = _seed_pair_plus_pinned(client, db, code="revert-expired")
    _full_activation(client, review_session.id)
    client.post(
        f"/operator/sessions/{review_session.public_id}/workflow/close",
        follow_redirects=False,
    )
    db.refresh(review_session)
    assert lifecycle.is_expired(review_session)

    resp = client.post(
        f"/operator/sessions/{review_session.public_id}/revert",
        data={"confirm": "true"},
        follow_redirects=False,
    )
    assert resp.status_code == 303
    db.refresh(review_session)
    assert lifecycle.is_draft(review_session)


def test_revert_from_expired_preserves_responses(client: TestClient, db: Session) -> None:
    """``expired → draft`` revert keeps every ``Response`` row intact
    — same contract as ``ready → draft`` revert."""
    review_session = _seed_pair_plus_pinned(client, db, code="revert-expired-rows")
    _full_activation(client, review_session.id)
    db.refresh(review_session)
    assignment = db.execute(
        select(Assignment).where(Assignment.session_id == review_session.id)
    ).scalar_one()
    response_id = _attach_response(db, assignment=assignment, key="kept")

    client.post(
        f"/operator/sessions/{review_session.public_id}/workflow/close",
        follow_redirects=False,
    )
    client.post(
        f"/operator/sessions/{review_session.public_id}/revert",
        data={"confirm": "true"},
        follow_redirects=False,
    )
    db.refresh(review_session)
    assert lifecycle.is_draft(review_session)

    surviving = db.execute(select(Response).where(Response.id == response_id)).scalar_one_or_none()
    assert surviving is not None, "revert from expired must not drop responses"


# --------------------------------------------------------------------------- #
# 19N Item 3 — the failure headline names the action that failed
# --------------------------------------------------------------------------- #
#
# The headline was computed from a two-branch ternary: "Prepare
# session" when the button was ``prepare``, "Activate session"
# otherwise. The routes pass FIVE values, so a failed Close session
# was headlined "Activate session failed" — naming an action the
# operator had not taken, on a session that was already activated.
# The error detail below it was correct, which made it worse: the
# two disagreed and the bold one was wrong.
#
# The author's ruling (2026-09-13): the copy follows the button
# labels. Each case below asserts the label exactly as the button
# renders it in ``next_action_card.html``.


def _failure_banner(client: TestClient, session_id: int, *, button: str, step: str) -> str:
    return client.get(
        f"/operator/sessions/{public_id(session_id)}/assignments"
        f"?super_status=failed&super_button={button}&super_step={step}"
        f"&super_error=Boom."
    ).text


def test_close_failure_is_not_headlined_as_activate(client: TestClient, db: Session) -> None:
    """The defect itself. ``_workflow.py`` passes
    ``super_button="close"`` from both of Close session's failure
    paths."""
    review_session = _seed_pair_plus_pinned(client, db, code="hdl-close")
    body = _failure_banner(client, review_session.id, button="close", step="precondition")
    assert "Close session failed" in body
    assert "Activate session failed" not in body


def test_release_responses_failure_uses_its_own_label(client: TestClient, db: Session) -> None:
    review_session = _seed_pair_plus_pinned(client, db, code="hdl-rel")
    body = _failure_banner(
        client,
        review_session.id,
        button="release_responses",
        step="precondition",
    )
    assert "Release responses failed" in body
    assert "Activate session failed" not in body


def test_stop_release_failure_uses_the_buttons_two_line_label(
    client: TestClient, db: Session
) -> None:
    """The button reads ``Stop releasing<br>responses``; the
    headline spells it out as one line."""
    review_session = _seed_pair_plus_pinned(client, db, code="hdl-stop")
    body = _failure_banner(
        client,
        review_session.id,
        button="stop_release",
        step="precondition",
    )
    assert "Stop releasing responses failed" in body
    assert "Activate session failed" not in body


def test_prepare_and_activate_still_read_as_before(client: TestClient, db: Session) -> None:
    """The two the ternary got right stay right."""
    review_session = _seed_pair_plus_pinned(client, db, code="hdl-keep")
    assert "Prepare session failed" in _failure_banner(
        client, review_session.id, button="prepare", step="validate"
    )
    assert "Activate session failed" in _failure_banner(
        client, review_session.id, button="activate", step="precondition"
    )


def test_unknown_button_reads_vague_rather_than_wrong(client: TestClient, db: Session) -> None:
    """A value the map doesn't carry must not fall through to a
    named button. "Action failed" is uninformative; "Activate
    session failed" would be false."""
    review_session = _seed_pair_plus_pinned(client, db, code="hdl-unk")
    body = _failure_banner(client, review_session.id, button="teleport", step="precondition")
    assert "Action failed" in body
    for label in (
        "Prepare session failed",
        "Activate session failed",
        "Close session failed",
        "Release responses failed",
        "Stop releasing responses failed",
    ):
        assert label not in body


def test_a_step_that_repeats_the_action_is_suppressed(client: TestClient, db: Session) -> None:
    """``super_step="close"`` is Close session's own failure step
    (``_workflow.py`` LifecycleError path). "Close session failed
    at the Close session." says nothing twice."""
    review_session = _seed_pair_plus_pinned(client, db, code="hdl-dup")
    body = _failure_banner(client, review_session.id, button="close", step="close")
    assert "Close session failed." in body
    assert "at the Close session" not in body


def test_a_distinct_step_still_renders(client: TestClient, db: Session) -> None:
    """Suppression must not swallow an informative step."""
    review_session = _seed_pair_plus_pinned(client, db, code="hdl-step")
    body = _failure_banner(client, review_session.id, button="close", step="precondition")
    assert "at the pre-flight check" in body


# --------------------------------------------------------------------------- #
# 19Q Item 2 rung 2 — Prepare creates the invitations                          #
# --------------------------------------------------------------------------- #


def test_prepare_creates_one_invitation_per_eligible_reviewer(
    client: TestClient, db: Session
) -> None:
    """The rung's whole claim, on the clean path."""
    review_session = _seed_pair_plus_pinned(client, db, code="prep-inv-1")

    response = client.post(
        f"/operator/sessions/{review_session.public_id}/workflow/prepare",
        follow_redirects=False,
    )
    assert response.status_code == 303, response.text
    db.refresh(review_session)
    assert lifecycle.is_validated(review_session)

    rows = list(
        db.execute(select(Invitation).where(Invitation.session_id == review_session.id)).scalars()
    )
    assert len(rows) == 1
    assert rows[0].status == "pending"
    assert rows[0].token_hash
    assert rows[0].sent_at is None

    # The event joins Prepare's run rather than reading as a separate
    # operator action — the plan states this, so it is asserted rather
    # than assumed.
    events = list(
        db.execute(
            select(AuditEvent)
            .where(AuditEvent.session_id == review_session.id)
            .order_by(AuditEvent.id)
        ).scalars()
    )
    generated = [e for e in events if e.event_type == "invitations.generated"]
    started = [e for e in events if e.event_type == "session.workflow_run_started"]
    assert len(generated) == 1
    assert len(started) == 1
    assert generated[0].correlation_id is not None
    assert generated[0].correlation_id == started[0].correlation_id, (
        "the invitations.generated event carries its own correlation id, "
        "so the audit log reads as two unrelated actions"
    )


def test_a_failed_validation_creates_no_invitations(client: TestClient, db: Session) -> None:
    """The reason creation sits *after* `mark_validated`.

    Minting rows for a setup the operator is still fixing is what
    `_require_validated_or_ready` refuses invitations from `draft` to
    prevent, and it is why the plan rejected creating at the Generate
    step, before validate.

    **The roster has to be otherwise good, or this proves nothing.**
    A first draft used an empty session: validation failed, no
    invitations appeared — and a mutant that moved the creation ahead
    of validate passed it, because with no reviewers there was nobody
    eligible to invite either. The duplicate reviewee below fails
    validation *while* the reviewer is fully eligible, so the two
    orderings give different answers: after validate, zero rows;
    before it, one.
    """
    review_session = _seed_pair_plus_pinned(client, db, code="prep-inv-fail")

    # `reviewees.duplicate_id` is an error, and the import route
    # rejects duplicates, so the row goes in directly — the state is
    # reachable by other means (a CSV that differs only in case, a
    # bundle import) and the point here is the validation branch, not
    # how the roster got there.
    existing = (
        db.execute(select(Reviewee).where(Reviewee.session_id == review_session.id))
        .scalars()
        .first()
    )
    assert existing is not None
    db.add(
        Reviewee(
            session_id=review_session.id,
            name="Carol Again",
            email_or_identifier=existing.email_or_identifier,
        )
    )
    db.flush()
    db.commit()

    response = client.post(
        f"/operator/sessions/{review_session.public_id}/workflow/prepare",
        follow_redirects=False,
    )
    assert response.status_code == 303
    assert "super_step=validate" in response.headers["location"]

    db.refresh(review_session)
    assert lifecycle.is_draft(review_session)

    # The reviewer is eligible at this point — assignments were
    # generated before validate ran — so a creation step placed ahead
    # of validate would have minted a row here.
    assert (
        db.execute(
            select(Assignment).where(
                Assignment.session_id == review_session.id,
                Assignment.include.is_(True),
            )
        ).first()
        is not None
    ), "no included assignment, so this test cannot tell the orderings apart"

    assert (
        db.execute(select(Invitation).where(Invitation.session_id == review_session.id)).first()
        is None
    )
    assert "invitations.generated" not in _audit_event_types(db, review_session.id)


def test_re_prepare_is_additive_and_preserves_existing_tokens(
    client: TestClient, db: Session
) -> None:
    """A second Prepare catches up without disturbing what exists.

    `generate_invitations` skips reviewers who already have a row, so
    a re-Prepare must leave every token and state alone while picking
    up anyone newly eligible. Asserted on the **token hash**, not just
    the row count: a regeneration that rotated tokens would keep the
    count identical and silently invalidate every URL already in a
    reviewer's inbox.

    *Reactivation is the lever because importing is not.* A first
    draft added a second reviewer by importing another CSV, and the
    import answered **400** — a roster with rows is not re-importable
    without going through the Unlock panel (19O Item 3). Reactivating
    an inactive reviewer reaches the same state through a route an
    operator actually has.
    """
    review_session = _seed_two_reviewers_plus_pinned(client, db, code="prep-inv-again")
    latecomer = db.execute(
        select(Reviewer).where(
            Reviewer.session_id == review_session.id,
            Reviewer.email == "bob@example.edu",
        )
    ).scalar_one()
    response = client.post(
        f"/operator/sessions/{review_session.public_id}/reviewers/bulk-inactivate",
        data={"reviewer_ids": [latecomer.id]},
        follow_redirects=False,
    )
    assert response.status_code == 303, response.text

    client.post(
        f"/operator/sessions/{review_session.public_id}/workflow/prepare",
        follow_redirects=False,
    )
    first = db.execute(
        select(Invitation).where(Invitation.session_id == review_session.id)
    ).scalar_one()
    original_hash = first.token_hash
    original_id = first.id
    assert first.reviewer_id != latecomer.id

    response = client.post(
        f"/operator/sessions/{review_session.public_id}/reviewers/bulk-reactivate",
        data={"reviewer_ids": [latecomer.id]},
        follow_redirects=False,
    )
    assert response.status_code == 303, response.text

    response = client.post(
        f"/operator/sessions/{review_session.public_id}/workflow/prepare",
        follow_redirects=False,
    )
    assert response.status_code == 303, response.text
    db.refresh(review_session)
    assert lifecycle.is_validated(review_session)

    rows = list(
        db.execute(select(Invitation).where(Invitation.session_id == review_session.id)).scalars()
    )
    assert len(rows) == 2, "the newly eligible reviewer was not picked up"

    kept = next(r for r in rows if r.id == original_id)
    assert kept.token_hash == original_hash, (
        "the re-Prepare rotated an existing token; every invitation URL already sent would be dead"
    )
    assert kept.status == "pending"


def test_the_invite_step_names_itself_in_the_failure_banner(
    client: TestClient, db: Session
) -> None:
    """The new `_step_label_map` entry, rendered.

    The PR body for this rung disclaimed this as "template copy the
    suite cannot render" — wrong, and a cold read caught it.
    `_failure_banner` below already renders this exact banner for
    `validate` and `precondition`, a hundred lines up. A disclosed gap
    that is not a gap costs the reader trust in the disclaimers that
    are real.

    Without the map entry the headline degrades to a bare "Prepare
    session failed." — not wrong, but it stops naming which of the
    three steps went down, which is the whole reason the map exists.
    """
    review_session = _seed_pair_plus_pinned(client, db, code="prep-inv-banner")
    body = _failure_banner(client, review_session.id, button="prepare", step="invite")
    assert "Prepare session failed at the Create invitations." in body


def test_the_create_invites_route_is_gone(client: TestClient, db: Session) -> None:
    """Rung 2's constraint, inverted by rung 3.

    One rung ago this asserted the opposite —
    `test_prepare_does_not_retire_the_create_invites_button`, pinning
    that `POST /invitations/generate` still answered while Prepare
    quietly took over creation. That was the point: the button
    self-conceals on `invitations_generated`, so rung 2 could land
    without touching it, and rung 3 could retire it deliberately
    rather than by accident. This is the same guard pointing the other
    way.
    """
    review_session = _seed_pair_plus_pinned(client, db, code="prep-inv-btn")
    client.post(
        f"/operator/sessions/{review_session.public_id}/workflow/prepare",
        follow_redirects=False,
    )
    rows = list(
        db.execute(select(Invitation).where(Invitation.session_id == review_session.id)).scalars()
    )
    assert len(rows) == 1, "Prepare is the creator now; it made nothing"

    response = client.post(
        f"/operator/sessions/{review_session.public_id}/invitations/generate",
        follow_redirects=False,
    )
    assert response.status_code == 404, (
        "the Create invites route still answers after rung 3 retired it"
    )
