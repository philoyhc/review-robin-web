"""A release at a set time (segment AD7A, R1 to R3): kept at *Lock*,
unreleased to every reader until the time has passed, checked as pages are
read; the sample's clock is moved past it here."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from applydesk import (
    cells,
    clock,
    closing,
    db,
    home_ops,
    locks,
    process_store,
    stages,
    timeline,
    visibility,
    visibility_grid,
    workflow,
)
from applydesk.lookups import exercise_or_404
from applydesk.models import Exercise, Outcome, OutcomeRelease
from applydesk.tests._host import host_with
from applydesk.tests.test_changes import _details

pytestmark = pytest.mark.usefixtures("applydesk_db")

MODEL = "wa9juxbc2t"  # its fixed day is 17 Nov 2026, midday in Singapore
URL = f"/applydesk/operator/exercises/{MODEL}/dossiers/cells"
OPENS = "2026-12-05T09:00"


@pytest.fixture(autouse=True)
def _emails_written(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(locks, "release_lock", lambda e, o: locks.OPEN)


def _at(monkeypatch: pytest.MonkeyPatch, now: datetime) -> None:
    monkeypatch.setattr(clock, "moment", lambda zone, sample=False: now)


def _lock(
    releases: list[dict[str, Any]],
    changed: list[dict[str, Any]] | None = None,
    waiting: tuple[str, ...] = (),
) -> Any:
    return TestClient(host_with(("applydesk",))[0]).post(
        URL,
        json={
            "revision": cells.revision(MODEL),
            "cells": changed or [],
            "releases": releases,
            "waiting": list(waiting),
        },
    )


def _o(key: str = "o2") -> stages.Outcome:
    column = next(c for c in stages.plan_of(MODEL).columns if c.key == key)
    assert isinstance(column, stages.Outcome)
    return column


def _rows(key: str = "o2") -> list[tuple[str, bool, str]]:
    """Each release row: audience, live, when it opens in UTC."""
    session = db.new_session()
    try:
        return [
            (
                r.audience,
                r.withdrawn_at is None,
                r.opens_at.strftime("%Y-%m-%d %H:%M") if r.opens_at else "",
            )
            for r in session.scalars(
                select(OutcomeRelease)
                .join(Outcome, Outcome.id == OutcomeRelease.outcome_id)
                .join(Exercise, Exercise.id == Outcome.exercise_id)
                .where(Exercise.public_id == MODEL, Outcome.key == key)
                .order_by(OutcomeRelease.id)
            )
        ]
    finally:
        session.close()


def test_a_release_waits_for_its_time_and_then_opens(monkeypatch: pytest.MonkeyPatch) -> None:
    exercise = exercise_or_404(MODEL)
    reply = _lock([{"key": "o2", "on": True, "opens": OPENS}])
    assert reply.status_code == 200, reply.text
    assert all(live and opens == "2026-12-05 01:00" for _, live, opens in _rows())
    # Until then nobody but an operator can tell.
    held = _o()
    assert held.released == "" and held.opens == "5 Dec 2026, 09:00"
    assert held.opens_at == datetime(2026, 12, 5, 9)
    for audience in (visibility.CANDIDATES, visibility.EVALUATORS):
        assert "o2" not in dict(visibility_grid.released_to(MODEL, audience))
    shown = str(timeline.of(exercise, applicant=True))
    assert "9:00" not in shown and "5 Dec" not in shown
    # Operators see when.
    rows = [r for st in home_ops.of(exercise) for r in st if "opens" in r.detail]
    assert [r.detail.partition(" · opens ")[2] for r in rows] == ["5 Dec 2026, 09:00"]
    assert "Opens 5 Dec 2026, 09:00" in str(workflow.steps(exercise))
    stage = next(st for st in stages.plan_of(MODEL).stages if held in st.columns)
    assert any(
        "not released until 5 Dec 2026, 09:00" in w for w in locks.outstanding(exercise, stage)
    )
    card = closing.of(exercise, locks.stage_rows(exercise))
    assert card is not None and any("5 Dec 2026, 09:00" in line for line in card.outstanding)
    # Nothing runs at the time: the next read finds it open.
    _at(monkeypatch, datetime(2026, 12, 5, 0, 59, 59, tzinfo=UTC))
    assert _o().released == ""
    _at(monkeypatch, datetime(2026, 12, 5, 1, 0, tzinfo=UTC))
    assert _o().released.startswith("5 Dec · to ") and _o().opens == ""
    assert "o2" in dict(visibility_grid.released_to(MODEL, visibility.CANDIDATES))


def test_a_waiting_release_is_moved_made_now_or_taken_off() -> None:
    """R3: freely, as nobody has seen it."""
    assert _lock([{"key": "o2", "on": True, "opens": OPENS}]).status_code == 200
    n = len(_rows())
    later = [{"key": "o2", "on": True, "opens": "2026-12-06T09:00"}]
    assert _lock(later, waiting=("o2",)).status_code == 200
    assert len(_rows()) == n and _o().opens == "6 Dec 2026, 09:00"
    assert _lock([{"key": "o2", "on": False}], waiting=("o2",)).status_code == 200
    assert _o().opens == "" and not any(live for _, live, _ in _rows())
    assert _lock(later).status_code == 200  # again: a row of its own
    assert len(_rows()) == 2 * n
    now = [{"key": "o2", "on": True, "opens": ""}]
    assert _lock(now, waiting=("o2",)).status_code == 200
    assert _o().released.startswith("17 Nov · to ") and len(_rows()) == 2 * n


def test_an_open_release_set_to_a_time_is_hidden_until_then() -> None:
    assert _o("o1").released
    timed = {"key": "o1", "on": True, "opens": OPENS}
    assert "a reason for withdrawing" in _lock([timed]).json()["error"]
    assert _lock([timed | {"reason": "Too early"}]).status_code == 200
    assert _o("o1").released == "" and _o("o1").opens == "5 Dec 2026, 09:00"
    assert [live for _, live, _ in _rows("o1")][0] is False


@pytest.mark.parametrize("opens", ["2026-11-17T12:00", "2026-03-05T09:00"])
def test_a_time_already_past_is_refused(opens: str) -> None:
    reply = _lock([{"key": "o2", "on": True, "opens": opens}])
    assert reply.status_code == 409 and "has passed" in reply.json()["error"]
    assert _rows() == []


@pytest.mark.parametrize(
    "opens", ["tomorrow", "2026-13-05T09:00", "2026-12-05", 5, "9999-12-31T23:59"]
)
def test_a_malformed_time_is_refused(opens: object) -> None:
    assert _lock([{"key": "o2", "on": True, "opens": opens}]).status_code == 400


def test_one_that_opened_while_the_table_was_unlocked_is_not_changed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert _lock([{"key": "o2", "on": True, "opens": OPENS}]).status_code == 200
    _at(monkeypatch, datetime(2026, 12, 5, 2, tzinfo=UTC))
    row = next(r for r in stages.plan_of(MODEL).rows if r.cells["o1"].value == "Interview")
    cell = {"row": row.dossier.key, "key": "o2", "value": "Selected", "how": "hand"}
    for reply in (
        _lock([{"key": "o2", "on": False}], waiting=("o2",)),
        _lock([], [cell], waiting=("o2",)),
    ):
        assert reply.status_code == 409 and "has just been released" in reply.json()["error"]
    assert _o().released


def test_a_new_timezone_keeps_the_time_on_the_wall() -> None:
    """R2: 09:00 stays 09:00; one already open never moves; one it would
    bring into the past is refused, with nothing moved."""
    assert _lock([{"key": "o2", "on": True, "opens": OPENS}]).status_code == 200
    before = _rows("o1")
    session = db.new_session()
    try:
        exercise = session.scalars(select(Exercise).where(Exercise.public_id == MODEL)).one()
        assert process_store.move_releases(session, exercise, "Europe/London") == ""
        exercise.timezone = "Europe/London"
        session.commit()
    finally:
        session.close()
    assert {opens for _, _, opens in _rows()} == {"2026-12-05 09:00"}
    assert _o().opens == "5 Dec 2026, 09:00" and _rows("o1") == before


def test_a_time_clocks_go_forward_over_is_refused() -> None:
    """01:30 on 28 March 2027 is on no clock in London (Codex on #4571)."""
    assert _lock([{"key": "o2", "on": True, "opens": "2027-03-28T01:30"}]).status_code == 200
    held = _rows()
    session = db.new_session()
    try:
        exercise = session.scalars(select(Exercise).where(Exercise.public_id == MODEL)).one()
        assert "clocks go forward" in process_store.move_releases(
            session, exercise, "Europe/London"
        )
        session.rollback()
        exercise = session.scalars(select(Exercise).where(Exercise.public_id == MODEL)).one()
        exercise.timezone = "Europe/London"
        session.commit()
    finally:
        session.close()
    assert _rows() == held
    reply = _lock([{"key": "o2", "on": True, "opens": "2027-03-28T01:30"}])
    assert reply.status_code == 409 and "clocks go forward" in reply.json()["error"]
    assert _lock([{"key": "o2", "on": True, "opens": "2027-03-28T02:30"}]).status_code == 200


def test_a_new_timezone_that_would_open_it_early_is_refused() -> None:
    # Midday in Singapore is the clock: 13:00 there is still to come, 13:00
    # in Sydney has gone.
    assert _lock([{"key": "o2", "on": True, "opens": "2026-11-17T13:00"}]).status_code == 200
    held = _rows()
    session = db.new_session()
    try:
        exercise = session.scalars(select(Exercise).where(Exercise.public_id == MODEL)).one()
        why = process_store.move_releases(session, exercise, "Australia/Sydney")
        assert _o().label in why and "already passed" in why
        session.commit()
    finally:
        session.close()
    assert _rows() == held
    # Exercise Home's details say so, by the same check.
    reply = TestClient(host_with(("applydesk",))[0]).post(
        f"/applydesk/operator/exercises/{MODEL}/details",
        json=_details(MODEL, timezone="Australia/Sydney"),
    )
    assert reply.status_code != 200 and "has already passed" in reply.text
    assert _rows() == held


def test_a_page_opened_before_a_new_timezone_cannot_set_a_time() -> None:
    """Its time was read in the old one (Codex on #4571)."""
    client = TestClient(host_with(("applydesk",))[0])
    opened = cells.revision(MODEL)
    reply = client.post(
        f"/applydesk/operator/exercises/{MODEL}/details",
        json=_details(MODEL, timezone="Europe/London"),
    )
    assert reply.status_code == 200
    sent = {
        "revision": opened,
        "cells": [],
        "releases": [{"key": "o2", "on": True, "opens": OPENS}],
        "waiting": [],
    }
    reply = client.post(URL, json=sent)
    assert reply.status_code == 409 and "since this page opened" in reply.json()["error"]
    assert _rows() == []
    assert client.post(URL, json={**sent, "revision": cells.revision(MODEL)}).status_code == 200
    assert _rows()
