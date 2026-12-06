"""Coverage for the Segment 18G Part 2 (PR 2A) auto-send invite trigger.

Tests run the observer end-to-end with a stub ``build_invite_url``
closure so the dispatch path runs without a live FastAPI Request.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import (
    Assignment,
    AuditEvent,
    EmailOutbox,
    Instrument,
    Invitation,
    Reviewee,
    Reviewer,
    ReviewSession,
    User,
)
from app.schemas.sessions import SessionCreate
from app.services import (
    invitations as invitations_service,
)
from app.services import (
    scheduled_events,
)
from app.services import (
    session_lifecycle as lifecycle,
)
from app.services import (
    sessions as sessions_service,
)

from ._full_matrix import pin_full_matrix_on_all_instruments
from ._lookups import detail_of

# --------------------------------------------------------------------------- #
# Fixtures                                                                    #
# --------------------------------------------------------------------------- #


def _stub_build_url(token: str) -> str:
    return f"https://example.test/me/invite/{token}"


def _seed_session_with_reviewers(
    db: Session,
    code: str,
    *,
    reviewer_count: int = 2,
) -> ReviewSession:
    """Create a session with N reviewers + one reviewee + a pinned
    rule. Returns the session in ``draft`` (status flip is the test's
    responsibility)."""
    op = User(email=f"op-{code}@example.edu", display_name="Op")
    db.add(op)
    db.flush()

    rs = sessions_service.create_session(
        db,
        user=op,
        payload=SessionCreate(name=code.title(), code=code, description="d"),
    )

    for i in range(reviewer_count):
        db.add(
            Reviewer(
                session_id=rs.id,
                name=f"R{i}",
                email=f"r{i}-{code}@example.edu",
            )
        )
    db.add(
        Reviewee(
            session_id=rs.id,
            name="Carol",
            email_or_identifier=f"carol-{code}@example.edu",
        )
    )
    db.flush()

    # Wave 5 PR 5.2 — lazily materialise the Full Matrix
    # ``session_rule_sets`` row (auto-seed retired).
    pin_full_matrix_on_all_instruments(db, rs.id)
    db.refresh(rs)
    return rs


def _audit_rows(db: Session, rs: ReviewSession, event_type: str) -> list[AuditEvent]:
    return list(
        db.execute(
            select(AuditEvent)
            .where(AuditEvent.session_id == rs.id)
            .where(AuditEvent.event_type == event_type)
            .order_by(AuditEvent.id)
        ).scalars()
    )


def _seed_assignments(db: Session, rs: ReviewSession) -> None:
    """Create one ``include=True`` Assignment per (reviewer, reviewee)
    + instrument so ``generate_invitations`` has candidates to enrol.
    Bypasses the rule engine — the test fixtures pre-pin Full Matrix,
    but materialise_session_rule_eligibility isn't worth running for
    this layer of tests."""
    instrument = db.execute(select(Instrument).where(Instrument.session_id == rs.id)).scalar_one()
    reviewers = db.execute(select(Reviewer).where(Reviewer.session_id == rs.id)).scalars().all()
    reviewees = db.execute(select(Reviewee).where(Reviewee.session_id == rs.id)).scalars().all()
    for reviewer in reviewers:
        for reviewee in reviewees:
            db.add(
                Assignment(
                    session_id=rs.id,
                    instrument_id=instrument.id,
                    reviewer_id=reviewer.id,
                    reviewee_id=reviewee.id,
                    include=True,
                )
            )
    db.flush()
    db.commit()


def _generate_invitations(db: Session, rs: ReviewSession, op: User) -> None:
    """Call the existing operator path that materialises Invitation
    rows for every assigned reviewer."""
    _seed_assignments(db, rs)
    invitations_service.generate_invitations(db, review_session=rs, user=op, correlation_id=None)


def _operator(db: Session, rs: ReviewSession) -> User:
    user = db.get(User, rs.created_by_user_id)
    assert user is not None
    return user


# --------------------------------------------------------------------------- #
# No-op paths                                                                 #
# --------------------------------------------------------------------------- #


def test_no_op_when_invite_offsets_unset(db: Session) -> None:
    rs = _seed_session_with_reviewers(db, "noop-empty")
    rs.scheduled_activate_at = datetime.now(UTC) + timedelta(days=1)
    db.flush()
    db.commit()

    scheduled_events.observe_scheduled_events(db, rs, build_invite_url=_stub_build_url)
    assert _audit_rows(db, rs, "session.scheduled_invites_fired") == []
    assert _audit_rows(db, rs, "session.scheduled_invites_skipped") == []


def test_no_op_when_anchor_unset(db: Session) -> None:
    """invite_offsets set but scheduled_activate_at None → inert."""
    rs = _seed_session_with_reviewers(db, "noop-anchor-null")
    rs.invite_offsets = ["-P1D"]
    db.flush()
    db.commit()

    scheduled_events.observe_scheduled_events(db, rs, build_invite_url=_stub_build_url)
    assert _audit_rows(db, rs, "session.scheduled_invites_fired") == []


def test_no_op_when_build_invite_url_missing(db: Session) -> None:
    """Without a URL builder we can't dispatch → silent no-op."""
    rs = _seed_session_with_reviewers(db, "noop-no-url")
    rs.scheduled_activate_at = datetime.now(UTC) + timedelta(days=1)
    rs.invite_offsets = ["-P30D"]
    db.flush()
    db.commit()

    scheduled_events.observe_scheduled_events(db, rs)
    assert _audit_rows(db, rs, "session.scheduled_invites_fired") == []


def test_no_op_when_offset_in_future(db: Session) -> None:
    """Resolved fire moment hasn't arrived yet → no-op for that entry."""
    rs = _seed_session_with_reviewers(db, "future-offset")
    rs.scheduled_activate_at = datetime.now(UTC) + timedelta(days=10)
    rs.invite_offsets = ["-P1D"]
    db.flush()
    db.commit()

    scheduled_events.observe_scheduled_events(db, rs, build_invite_url=_stub_build_url)
    assert _audit_rows(db, rs, "session.scheduled_invites_fired") == []


# --------------------------------------------------------------------------- #
# Precondition skip                                                           #
# --------------------------------------------------------------------------- #


def test_skip_when_not_prepared(db: Session) -> None:
    """invite_offsets due but session still in draft → skip with
    reason=not_prepared (the trigger gates on validated/ready to
    match the operator route's `_require_validated_or_ready`)."""
    rs = _seed_session_with_reviewers(db, "skip-not-prep")
    start = datetime.now(UTC) - timedelta(hours=1)
    rs.scheduled_activate_at = start  # past → entry resolves to past
    rs.invite_offsets = ["-PT2H"]
    db.flush()
    db.commit()

    scheduled_events.observe_scheduled_events(db, rs, build_invite_url=_stub_build_url)
    skipped = _audit_rows(db, rs, "session.scheduled_invites_skipped")
    assert len(skipped) == 1
    assert detail_of(skipped[0])["reason"] == "not_prepared"
    assert detail_of(skipped[0])["context"]["offset_index"] == 0

    # Second observer pass should not re-emit (dedup keyed on entry).
    scheduled_events.observe_scheduled_events(db, rs, build_invite_url=_stub_build_url)
    assert len(_audit_rows(db, rs, "session.scheduled_invites_skipped")) == 1


def test_skip_when_invitations_not_created(db: Session) -> None:
    """invite_offsets due + session prepared (validated) but no
    Invitation rows → skip + dedup entry."""
    rs = _seed_session_with_reviewers(db, "skip-no-inv")
    rs.status = lifecycle.SessionStatus.validated.value
    start = datetime.now(UTC) - timedelta(hours=1)
    rs.scheduled_activate_at = start  # in the past — entry resolves to past
    rs.invite_offsets = ["-PT2H"]  # 2h before start → now - 3h, due
    db.flush()
    db.commit()

    scheduled_events.observe_scheduled_events(db, rs, build_invite_url=_stub_build_url)
    skipped = _audit_rows(db, rs, "session.scheduled_invites_skipped")
    assert len(skipped) == 1
    assert detail_of(skipped[0])["reason"] == "invitations_not_created"
    assert detail_of(skipped[0])["context"]["offset_index"] == 0

    # Second observer pass should not re-emit (dedup keyed on entry).
    scheduled_events.observe_scheduled_events(db, rs, build_invite_url=_stub_build_url)
    assert len(_audit_rows(db, rs, "session.scheduled_invites_skipped")) == 1


# --------------------------------------------------------------------------- #
# Happy fire                                                                  #
# --------------------------------------------------------------------------- #


def test_fires_pending_invitations_at_due_time(db: Session) -> None:
    """invite_offsets due + invitations created + URL builder →
    invitations dispatched, audit emitted with counts.sent."""
    rs = _seed_session_with_reviewers(db, "fire-happy", reviewer_count=3)
    op = _operator(db, rs)
    # Session has to be at least validated for generate_invitations.
    rs.status = lifecycle.SessionStatus.validated.value
    db.flush()
    db.commit()

    _generate_invitations(db, rs, op)

    # Schedule for 1 day in the future, with an entry 2 days before
    # Start (resolves to 1 day in the past → due).
    rs.scheduled_activate_at = datetime.now(UTC) + timedelta(days=1)
    rs.invite_offsets = ["-P2D"]
    db.flush()
    db.commit()

    scheduled_events.observe_scheduled_events(db, rs, build_invite_url=_stub_build_url)

    fired = _audit_rows(db, rs, "session.scheduled_invites_fired")
    assert len(fired) == 1
    assert detail_of(fired[0])["counts"]["sent"] == 3
    assert detail_of(fired[0])["context"]["offset_index"] == 0
    assert "actual_fired_at" in detail_of(fired[0])["context"]
    assert "scheduled_at" in detail_of(fired[0])["context"]

    # Queued, not sent (14G Item 1, findings N10): every invitation stays
    # pending, with one queued invitation email each, until a send of
    # the row stamps it.
    pending = (
        db.execute(
            select(Invitation).where(
                Invitation.session_id == rs.id,
                Invitation.status == "pending",
            )
        )
        .scalars()
        .all()
    )
    assert len(pending) == 3
    assert all(inv.sent_at is None for inv in pending)
    queued_rows = (
        db.execute(
            select(EmailOutbox).where(
                EmailOutbox.session_id == rs.id, EmailOutbox.kind == "invitation"
            )
        )
        .scalars()
        .all()
    )
    assert [row.status for row in queued_rows] == ["queued"] * 3

    # invitation.queued audit rows carry context.trigger=scheduled; none reads sent
    assert _audit_rows(db, rs, "invitation.sent") == []
    invite_queued = _audit_rows(db, rs, "invitation.queued")
    assert len(invite_queued) == 3
    for row in invite_queued:
        assert detail_of(row)["context"]["trigger"] == "scheduled"


def test_idempotent_on_repeated_observer_calls(db: Session) -> None:
    """A second observer pass after a successful fire does not re-fire
    the same entry (dedup via audit log)."""
    rs = _seed_session_with_reviewers(db, "idempotent")
    op = _operator(db, rs)
    rs.status = lifecycle.SessionStatus.validated.value
    db.flush()
    db.commit()
    _generate_invitations(db, rs, op)

    rs.scheduled_activate_at = datetime.now(UTC) + timedelta(days=1)
    rs.invite_offsets = ["-P2D"]
    db.flush()
    db.commit()

    for _ in range(3):
        scheduled_events.observe_scheduled_events(db, rs, build_invite_url=_stub_build_url)

    fired = _audit_rows(db, rs, "session.scheduled_invites_fired")
    assert len(fired) == 1
    invite_queued = _audit_rows(db, rs, "invitation.queued")
    assert len(invite_queued) == 2  # two reviewers, one queued email each


def test_multi_entry_fires_in_chronological_order(db: Session) -> None:
    """Two past-due entries fire on a single observer pass, earliest first."""
    rs = _seed_session_with_reviewers(db, "multi-entry", reviewer_count=1)
    op = _operator(db, rs)
    rs.status = lifecycle.SessionStatus.validated.value
    db.flush()
    db.commit()
    _generate_invitations(db, rs, op)

    rs.scheduled_activate_at = datetime.now(UTC) + timedelta(days=1)
    # Both offsets resolve to the past so both are due in one pass.
    # Order in the list is out of chronological order — observer fires
    # earliest-resolved (most negative offset) first.
    rs.invite_offsets = ["-P2D", "-P10D"]
    db.flush()
    db.commit()

    scheduled_events.observe_scheduled_events(db, rs, build_invite_url=_stub_build_url)

    fired = _audit_rows(db, rs, "session.scheduled_invites_fired")
    assert len(fired) == 2
    # Earlier fire moment → smaller audit id (it was emitted first)
    first_scheduled = detail_of(fired[0])["context"]["scheduled_at"]
    second_scheduled = detail_of(fired[1])["context"]["scheduled_at"]
    assert first_scheduled < second_scheduled
    # The second fire queues nothing — the first's email is still
    # waiting to be sent (14G Item 1), so it is not queued again.
    assert detail_of(fired[0])["counts"]["sent"] == 1
    assert detail_of(fired[1])["counts"]["sent"] == 0


def test_reschedule_resets_per_entry_dedup(db: Session) -> None:
    """Changing scheduled_activate_at (different anchor_at) lets an
    already-fired entry fire again against the new anchor."""
    rs = _seed_session_with_reviewers(db, "reanchor", reviewer_count=1)
    op = _operator(db, rs)
    rs.status = lifecycle.SessionStatus.validated.value
    db.flush()
    db.commit()
    _generate_invitations(db, rs, op)

    first_anchor = datetime.now(UTC) + timedelta(days=1)
    rs.scheduled_activate_at = first_anchor
    rs.invite_offsets = ["-P2D"]
    db.flush()
    db.commit()

    scheduled_events.observe_scheduled_events(db, rs, build_invite_url=_stub_build_url)
    assert len(_audit_rows(db, rs, "session.scheduled_invites_fired")) == 1

    # Operator reschedules; one invitation was sent already so we
    # manually create a fresh "pending" invitation for the test.
    new_reviewer = Reviewer(session_id=rs.id, name="Late", email="late-reanchor@example.edu")
    db.add(new_reviewer)
    db.flush()
    invitations_service.generate_invitations(db, review_session=rs, user=op, correlation_id=None)

    new_anchor = datetime.now(UTC) + timedelta(days=2)
    rs.scheduled_activate_at = new_anchor
    db.flush()
    db.commit()

    scheduled_events.observe_scheduled_events(db, rs, build_invite_url=_stub_build_url)
    fired = _audit_rows(db, rs, "session.scheduled_invites_fired")
    assert len(fired) == 2  # entry fires again against the new anchor
    # The second fire's anchor_at differs from the first
    assert (
        detail_of(fired[0])["context"]["anchor_at"] != detail_of(fired[1])["context"]["anchor_at"]
    )


def test_unparseable_offset_skipped_silently(db: Session) -> None:
    """A malformed entry in invite_offsets resolves to None and is
    skipped — no audit event, no exception, observer continues."""
    rs = _seed_session_with_reviewers(db, "bad-offset")
    op = _operator(db, rs)
    rs.status = lifecycle.SessionStatus.validated.value
    db.flush()
    db.commit()
    _generate_invitations(db, rs, op)

    rs.scheduled_activate_at = datetime.now(UTC) + timedelta(days=1)
    rs.invite_offsets = ["NOT-AN-ISO-DURATION", "-P2D"]
    db.flush()
    db.commit()

    scheduled_events.observe_scheduled_events(db, rs, build_invite_url=_stub_build_url)
    # The good entry fired; the bad one was silently skipped (no fire,
    # no skip audit — the editor save-time validator is responsible
    # for catching these, not the runtime trigger).
    fired = _audit_rows(db, rs, "session.scheduled_invites_fired")
    assert len(fired) == 1
    assert detail_of(fired[0])["context"]["offset"] == "-P2D"


# --------------------------------------------------------------------------- #
# 19Q Item 2 rung 1 — eligibility applies to the unattended path too          #
# --------------------------------------------------------------------------- #


def test_scheduled_fire_skips_a_reviewer_who_is_no_longer_eligible(
    db: Session,
) -> None:
    """The auto-send path filters on eligibility, like Send all.

    `_dispatch_pending_invitations` queried every `pending` row on the
    session and knew nothing about eligibility, so a reviewer
    inactivated after an earlier Prepare was emailed by the scheduler.
    **This is the worse of the two send paths**: `Send all` at least
    happens while an operator is looking at the page, and this one
    fires from a timer with nobody present.
    """
    rs = _seed_session_with_reviewers(db, "sched-elig", reviewer_count=3)
    op = _operator(db, rs)
    rs.status = lifecycle.SessionStatus.validated.value
    db.flush()
    db.commit()

    _generate_invitations(db, rs, op)

    # One reviewer goes inactive after the invitations exist. This is
    # what `reviewers.bulk_inactivate` does — `status` only, the
    # invitation row untouched.
    stranded = (
        db.execute(select(Reviewer).where(Reviewer.session_id == rs.id).order_by(Reviewer.email))
        .scalars()
        .first()
    )
    assert stranded is not None
    stranded.status = "inactive"
    db.flush()
    db.commit()

    rs.scheduled_activate_at = datetime.now(UTC) + timedelta(days=1)
    rs.invite_offsets = ["-P2D"]
    db.flush()
    db.commit()

    scheduled_events.observe_scheduled_events(db, rs, build_invite_url=_stub_build_url)

    fired = _audit_rows(db, rs, "session.scheduled_invites_fired")
    assert len(fired) == 1
    assert detail_of(fired[0])["counts"]["sent"] == 2, (
        "the count must report what was actually sent, not what was "
        "pending — an audit row saying 3 here would be a false record"
    )

    # Read the recipient off `EmailOutbox`, not off the audit row.
    # A first draft asserted `row.detail["context"].get("to_email")`,
    # which `invitation.sent` has never carried — it writes
    # `context={"trigger": trigger}` and nothing else
    # (`app/services/invitations.py:391`), so the set was `{None}` and
    # the assertion was **vacuously true**: it would have passed
    # unchanged if the scheduler mailed the stranded reviewer. Caught
    # by a cold read, which is the third time in two days an assertion
    # in this repo proved less than it claimed.
    mailed = {
        row.to_email
        for row in db.execute(select(EmailOutbox).where(EmailOutbox.session_id == rs.id)).scalars()
    }
    assert mailed, "nothing was mailed at all; the fixture is not exercising a send"
    assert stranded.email not in mailed

    # Skipped, not consumed: the row stays available for a reactivation.
    still_pending = db.execute(
        select(Invitation).where(
            Invitation.session_id == rs.id,
            Invitation.reviewer_id == stranded.id,
        )
    ).scalar_one()
    assert still_pending.status == "pending"
    assert still_pending.sent_at is None
