"""Route + helper coverage for the four-datetime schedule
ordering chain on Session Edit Details and Create New Session.

Order:
    scheduled_activate_at < deadline ≤ responses_release_at <
    responses_release_until

The four per-field parsers handle parse + intra-field rules
(lead-time floors, magnitude caps, ``until > at``). The shared
``scheduled_events.validate_schedule_ordering`` handles the two
inter-field pairs the parsers don't cover
(``End > Start``, ``Release-from ≥ End``); the routes call it
right after the individual parsers and translate the raised
:class:`ScheduledActivateError` to HTTP 422. Pairs with either
side ``None`` skip silently.

The client-side ``min`` / ``max`` attributes on the four
``datetime-local`` inputs make the picker block invalid choices
at the operator's keyboard / fingertip — but the server stays
the load-bearing safety net, which is what these tests pin.

The dates are a century out, so that none becomes a past date a route
refuses, as 2027's did on 2027-01-01.
"""

from __future__ import annotations

# ── Helper-direct unit ─────────────────────────────────────────────────
import datetime as _dt

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import ReviewSession
from app.services.scheduled_events import (
    ScheduledActivateError,
    validate_schedule_ordering,
)


def _ts(year: int, month: int, day: int, hour: int = 0) -> _dt.datetime:
    return _dt.datetime(year, month, day, hour, tzinfo=_dt.UTC)


def test_validate_schedule_ordering_accepts_chain_in_order() -> None:
    validate_schedule_ordering(
        scheduled_activate_at=_ts(2127, 1, 1),
        deadline=_ts(2127, 1, 10),
        responses_release_at=_ts(2127, 1, 10),
    )


def test_validate_schedule_ordering_skips_pairs_with_null() -> None:
    """Each pair is checked only when both members are set —
    one side ``None`` means the pair carries no constraint."""
    # Start NULL: Start-End pair skipped; End-Release-from still
    # checked and (in-order) passes.
    validate_schedule_ordering(
        scheduled_activate_at=None,
        deadline=_ts(2127, 1, 1),
        responses_release_at=_ts(2127, 1, 10),
    )
    # End NULL: Start-End and End-Release-from skip; with no End the
    # release ends the review, so Release-from after Start passes
    # (segment 14E) and before it is refused.
    validate_schedule_ordering(
        scheduled_activate_at=_ts(2127, 1, 5),
        deadline=None,
        responses_release_at=_ts(2127, 1, 10),
    )
    with pytest.raises(ScheduledActivateError, match="With no End"):
        validate_schedule_ordering(
            scheduled_activate_at=_ts(2127, 1, 10),
            deadline=None,
            responses_release_at=_ts(2127, 1, 5),
        )
    # Release-from NULL: Start-End checked (in order, passes);
    # End-Release-from pair skipped.
    validate_schedule_ordering(
        scheduled_activate_at=_ts(2127, 1, 1),
        deadline=_ts(2127, 1, 10),
        responses_release_at=None,
    )


def test_validate_schedule_ordering_rejects_end_before_start() -> None:
    with pytest.raises(ScheduledActivateError, match="End must be after Start"):
        validate_schedule_ordering(
            scheduled_activate_at=_ts(2127, 1, 10),
            deadline=_ts(2127, 1, 1),
            responses_release_at=None,
        )


def test_validate_schedule_ordering_rejects_release_before_end() -> None:
    with pytest.raises(
        ScheduledActivateError,
        match="Release responses from must be on or after End",
    ):
        validate_schedule_ordering(
            scheduled_activate_at=None,
            deadline=_ts(2127, 1, 10),
            responses_release_at=_ts(2127, 1, 5),
        )


def test_validate_schedule_ordering_emits_start_end_first_when_both_violate() -> None:
    """Start vs End is checked first; the operator sees the
    upstream-most error before any downstream one."""
    with pytest.raises(ScheduledActivateError, match="End must be after Start"):
        validate_schedule_ordering(
            scheduled_activate_at=_ts(2127, 1, 10),
            deadline=_ts(2127, 1, 1),
            responses_release_at=_ts(2026, 12, 1),
        )


# ── Route-level — Edit + Create ────────────────────────────────────────


def _make_session(
    client: TestClient,
    db: Session,
    *,
    code: str,
    data: dict[str, str] | None = None,
) -> ReviewSession:
    payload = {"name": "S", "code": code, "description": ""}
    if data:
        payload.update(data)
    response = client.post("/operator/sessions", data=payload, follow_redirects=False)
    assert response.status_code == 303, response.text
    return db.execute(select(ReviewSession).where(ReviewSession.code == code)).scalar_one()


def _submit_edit(
    client: TestClient,
    review_session: ReviewSession,
    **overrides: str,
) -> tuple[int, str]:
    data: dict[str, str] = {
        "name": review_session.name,
        "code": review_session.code,
        "description": review_session.description or "",
        "display_timezone": "UTC",
    }
    data.update(overrides)
    response = client.post(
        f"/operator/sessions/{review_session.public_id}/config",
        data=data,
        follow_redirects=False,
    )
    return response.status_code, response.text


def test_create_rejects_end_before_start(client: TestClient, db: Session) -> None:
    response = client.post(
        "/operator/sessions",
        data={
            "name": "S",
            "code": "ord-end-before-start",
            "description": "",
            "scheduled_activate_at": "2127-02-01T09:00",
            "deadline": "2127-01-01T09:00",
            "display_timezone": "UTC",
        },
        follow_redirects=False,
    )
    assert response.status_code == 422
    assert "End must be after Start" in response.text


def test_create_rejects_release_before_end(client: TestClient, db: Session) -> None:
    response = client.post(
        "/operator/sessions",
        data={
            "name": "S",
            "code": "ord-rel-before-end",
            "description": "",
            "deadline": "2127-02-01T09:00",
            "responses_release_at": "2127-01-15T09:00",
            "display_timezone": "UTC",
        },
        follow_redirects=False,
    )
    assert response.status_code == 422
    assert "Release responses from must be on or after End" in response.text


def test_edit_rejects_end_before_start(client: TestClient, db: Session) -> None:
    review_session = _make_session(client, db, code="ord-edit-start")
    status_code, body = _submit_edit(
        client,
        review_session,
        scheduled_activate_at="2127-02-01T09:00",
        deadline="2127-01-01T09:00",
    )
    assert status_code == 422
    assert "End must be after Start" in body


def test_edit_rejects_release_before_end(client: TestClient, db: Session) -> None:
    review_session = _make_session(client, db, code="ord-edit-rel")
    status_code, body = _submit_edit(
        client,
        review_session,
        deadline="2127-02-01T09:00",
        responses_release_at="2127-01-15T09:00",
    )
    assert status_code == 422
    assert "Release responses from must be on or after End" in body


def test_edit_accepts_chain_in_order(client: TestClient, db: Session) -> None:
    """Positive control — a fully-ordered chain saves cleanly."""
    review_session = _make_session(client, db, code="ord-good-chain")
    status_code, _body = _submit_edit(
        client,
        review_session,
        scheduled_activate_at="2127-01-01T09:00",
        deadline="2127-01-15T09:00",
        responses_release_at="2127-01-20T09:00",
        responses_release_until="2127-01-30T09:00",
    )
    assert status_code == 303


# ── Client-side: min / max attributes on the inputs ────────────────────


def test_edit_form_renders_ordered_chain_prefills(client: TestClient, db: Session) -> None:
    """The Session Home config card (edit mode) renders the full
    four-datetime chain with each field's saved value prefilled, so
    the operator sees and can edit the ordered chain. (The Edit
    page's ``min`` / ``max`` picker-clamp progressive enhancement is
    not carried by the in-place config card — the server-side
    ordering validation pinned by the route tests above is the
    load-bearing safety net.)"""
    review_session = _make_session(
        client,
        db,
        code="ord-bounds",
        data={
            "scheduled_activate_at": "2127-01-01T09:00",
            "deadline": "2127-01-15T09:00",
            "responses_release_at": "2127-01-20T09:00",
            "responses_release_until": "2127-01-30T09:00",
            "display_timezone": "UTC",
        },
    )
    body = client.get(f"/operator/sessions/{review_session.public_id}?editing=1").text
    # All four datetime inputs render, each prefilled with its saved
    # value as the box's 24-hour text (19X Item 6).
    assert 'name="scheduled_activate_at"' in body
    assert 'value="2127-01-01 09:00"' in body
    assert 'name="deadline"' in body
    assert 'value="2127-01-15 09:00"' in body
    assert 'name="responses_release_at"' in body
    assert 'value="2127-01-20 09:00"' in body
    assert 'name="responses_release_until"' in body
    assert 'value="2127-01-30 09:00"' in body


def test_new_session_form_includes_live_update_script(client: TestClient, db: Session) -> None:
    """The Create New Session form has no prefill; the
    ``min``/``max`` attributes start absent. The live-update
    script wires them up as the operator types."""
    body = client.get("/operator/sessions/new").text
    # The shared partial's distinctive IDS array is the cheapest
    # marker that the script is on the page.
    assert (
        'IDS = [\n      "scheduled_activate_at",\n      "deadline",\n'
        '      "responses_release_at",\n      "responses_release_until",\n    ]' in body
    )


def test_edit_does_not_check_a_pair_neither_box_changed(client: TestClient, db: Session) -> None:
    """Close early, then Release, stamps Release-from before End; after
    a Revert every Save re-submits both stored values. A pair whose two
    boxes both still hold their stored values is not checked, so the
    Save goes through; editing either side checks the pair again
    (findings L6)."""
    from app.services import date_formatting, sessions

    review_session = _make_session(client, db, code="ord-l6-stored")
    review_session.deadline = _ts(2127, 2, 1, 9)
    # What **Release responses** leaves on a session closed before End.
    review_session.responses_release_at = _ts(2127, 1, 15, 9)
    db.commit()
    zone = sessions.resolve_session_timezone(review_session)

    def _box(value: _dt.datetime | None) -> str:
        return date_formatting.format_datetime_local(value, zone)

    status_code, body = _submit_edit(
        client,
        review_session,
        display_timezone=zone,
        name="Renamed",
        deadline=_box(review_session.deadline),
        responses_release_at=_box(review_session.responses_release_at),
    )
    assert status_code == 303, body
    db.refresh(review_session)
    assert review_session.name == "Renamed"

    status_code, body = _submit_edit(
        client,
        review_session,
        display_timezone=zone,
        deadline=_box(review_session.deadline),
        responses_release_at=_box(_ts(2127, 1, 20, 9)),
    )
    assert status_code == 422
    assert "Release responses from must be on or after End" in body


def test_edit_does_not_check_a_release_window_neither_box_changed(
    client: TestClient, db: Session
) -> None:
    """A Settings import (no cap, by design), or Stop releasing a year
    after Release and then a Revert, stores a window past the 365-day
    cap; a Save that leaves both boxes alone goes through, and editing
    either side checks the pair again (findings L1)."""
    from app.services import date_formatting, sessions

    review_session = _make_session(client, db, code="ord-l1-window")
    review_session.responses_release_at = _ts(2127, 1, 1, 9)
    review_session.responses_release_until = _ts(2128, 3, 1, 9)
    db.commit()
    zone = sessions.resolve_session_timezone(review_session)

    def _box(value: _dt.datetime | None) -> str:
        return date_formatting.format_datetime_local(value, zone)

    def _save(**boxes: _dt.datetime) -> tuple[int, str]:
        stored = {
            "responses_release_at": review_session.responses_release_at,
            "responses_release_until": review_session.responses_release_until,
        }
        stored.update(boxes)
        return _submit_edit(
            client,
            review_session,
            display_timezone=zone,
            name="Renamed",
            **{key: _box(value) for key, value in stored.items()},
        )

    status_code, body = _save()
    assert status_code == 303, body
    db.refresh(review_session)
    assert review_session.name == "Renamed"
    release_until = review_session.responses_release_until
    assert release_until is not None
    assert release_until.replace(tzinfo=_dt.UTC) == _ts(2128, 3, 1, 9)

    status_code, body = _save(responses_release_until=_ts(2128, 3, 2, 9))
    assert status_code == 422
    assert "within 365 days of Release responses from" in body

    status_code, body = _save(responses_release_at=_ts(2127, 1, 2, 9))
    assert status_code == 422
    assert "within 365 days of Release responses from" in body


def test_edit_does_not_check_an_inverted_release_window_neither_box_changed(
    client: TestClient, db: Session
) -> None:
    """An imported window that closes before it opens is kept the same
    way; moving Release-until checks the order again (findings L1)."""
    from app.services import date_formatting, sessions

    review_session = _make_session(client, db, code="ord-l1-inverted")
    review_session.responses_release_at = _ts(2127, 3, 1, 9)
    review_session.responses_release_until = _ts(2127, 2, 1, 9)
    db.commit()
    zone = sessions.resolve_session_timezone(review_session)

    def _box(value: _dt.datetime | None) -> str:
        return date_formatting.format_datetime_local(value, zone)

    status_code, body = _submit_edit(
        client,
        review_session,
        display_timezone=zone,
        name="Renamed",
        responses_release_at=_box(review_session.responses_release_at),
        responses_release_until=_box(review_session.responses_release_until),
    )
    assert status_code == 303, body

    status_code, body = _submit_edit(
        client,
        review_session,
        display_timezone=zone,
        responses_release_at=_box(review_session.responses_release_at),
        responses_release_until=_box(_ts(2127, 2, 2, 9)),
    )
    assert status_code == 422
    assert "must be after Release responses from" in body


def test_an_end_equal_to_start_is_refused() -> None:
    """Findings L3 (author, 2026-11-06): the ordering is strict, since a
    session whose End is its Start closes as it opens, and Validate's
    `session.end_passed` refuses it."""
    with pytest.raises(ScheduledActivateError, match="End must be after Start"):
        validate_schedule_ordering(
            scheduled_activate_at=_ts(2127, 1, 10),
            deadline=_ts(2127, 1, 10),
            responses_release_at=None,
        )
    with pytest.raises(ScheduledActivateError, match="With no End"):
        validate_schedule_ordering(
            scheduled_activate_at=_ts(2127, 1, 10),
            deadline=None,
            responses_release_at=_ts(2127, 1, 10),
        )
    # Release from at End stays allowed: results open as the review closes.
    validate_schedule_ordering(
        scheduled_activate_at=_ts(2127, 1, 1),
        deadline=_ts(2127, 1, 10),
        responses_release_at=_ts(2127, 1, 10),
    )


def test_edit_with_no_end_refuses_release_from_equal_to_start(
    client: TestClient, db: Session
) -> None:
    """Findings L3, the cold read: with no End, Start and Release-from
    are a pair of their own, checked when either box is edited alone."""
    review_session = _make_session(client, db, code="ord-noend-rel")
    status_code, _ = _submit_edit(client, review_session, scheduled_activate_at="2127-02-01T09:00")
    assert status_code == 303
    status_code, body = _submit_edit(
        client,
        review_session,
        scheduled_activate_at="2127-02-01T09:00",
        responses_release_at="2127-02-01T09:00",
    )
    assert status_code == 422
    assert "With no End" in body
