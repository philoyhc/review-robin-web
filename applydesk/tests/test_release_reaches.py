"""Whom an outcome's release reaches (segment AD7A, R8): Process's *Update
timeline* ticks, kept with the outcome and read when it is released."""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from applydesk import cells, db, locks, process_save, process_store, stages
from applydesk.lookups import exercise_or_404
from applydesk.models import Exercise, Outcome, OutcomeRelease
from applydesk.tests._host import host_with

pytestmark = pytest.mark.usefixtures("applydesk_db")

MODEL = "wa9juxbc2t"
BOTH = ("Applicants", "Evaluators")


def _reach(key: str, to: tuple[str, ...]) -> None:
    session = db.new_session()
    try:
        row = session.scalars(
            select(Outcome)
            .join(Exercise, Exercise.id == Outcome.exercise_id)
            .where(Exercise.public_id == MODEL, Outcome.key == key)
        ).one()
        row.reaches_applicants, row.reaches_evaluators = (a in to for a in BOTH)
        session.commit()
    finally:
        session.close()


def _live(key: str) -> list[str]:
    session = db.new_session()
    try:
        return sorted(
            session.scalars(
                select(OutcomeRelease.audience)
                .join(Outcome, Outcome.id == OutcomeRelease.outcome_id)
                .join(Exercise, Exercise.id == Outcome.exercise_id)
                .where(
                    Exercise.public_id == MODEL,
                    Outcome.key == key,
                    OutcomeRelease.withdrawn_at.is_(None),
                )
            )
        )
    finally:
        session.close()


def _release(key: str, **over: Any) -> Any:
    return TestClient(host_with(("applydesk",))[0]).post(
        f"/applydesk/operator/exercises/{MODEL}/dossiers/cells",
        json={
            "revision": cells.revision(MODEL),
            "cells": [],
            "releases": [{"key": key, "on": True, **over}],
            "waiting": [key],
        },
    )


def _outcome(key: str) -> stages.Outcome:
    column = next(c for c in stages.plan_of(MODEL).columns if c.key == key)
    assert isinstance(column, stages.Outcome)
    return column


@pytest.mark.parametrize(
    ("to", "live"),
    [
        (("Applicants",), ["applicants"]),
        (("Evaluators",), ["reviewers"]),
        (BOTH, ["applicants", "reviewers"]),
    ],
)
def test_a_release_reaches_whom_process_ticks(
    monkeypatch: pytest.MonkeyPatch, to: tuple[str, ...], live: list[str]
) -> None:
    """The sample emails both for it; whom it emails no longer decides."""
    monkeypatch.setattr(locks, "release_lock", lambda e, o: locks.OPEN)
    _reach("o2", to)
    assert _release("o2").status_code == 200
    assert _live("o2") == live


def test_one_that_reaches_nobody_is_not_released() -> None:
    _reach("o2", ())
    lock = locks.release_lock(exercise_or_404(MODEL), _outcome("o2"))
    assert lock.fixed and lock.reason.startswith("It reaches nobody")
    reply = _release("o2")
    assert reply.status_code == 409 and "reaches nobody" in reply.json()["error"]
    assert _live("o2") == []


def test_a_waiting_release_set_again_follows_the_ticks(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(locks, "release_lock", lambda e, o: locks.OPEN)
    assert _release("o2", opens="2026-12-05T09:00").status_code == 200
    _reach("o2", ("Applicants",))
    assert _live("o2") == ["applicants", "reviewers"]  # until it is set again
    assert _release("o2", opens="2026-12-06T09:00").status_code == 200
    assert _live("o2") == ["applicants"]


@pytest.mark.parametrize(
    ("sent", "reaches"),
    [
        ({}, ("Applicants",)),  # a page opened before the ticks were kept
        ({"evaluators_email": True}, ("Evaluators",)),  # as the migration left it
        ({"applicants_email": True, "evaluators_email": True}, BOTH),
        ({"applicants_timeline": False}, ()),
        ({"applicants_timeline": False, "evaluators_timeline": True}, ("Evaluators",)),
        ({"applicants_timeline": True, "evaluators_timeline": True}, BOTH),
    ],
)
def test_the_ticks_are_read_from_the_snapshot(
    sent: dict[str, object], reaches: tuple[str, ...]
) -> None:
    sends: set[tuple[str, str]] = set()
    posted = {"applicants_email": False, "evaluators_email": False, **sent}
    assert process_save._reaches(posted, "o1", 1, sends) == reaches
    assert sends == {("o1", a) for a in BOTH if posted[f"{a.lower()}_email"]}


def test_an_email_to_someone_it_does_not_reach_is_refused() -> None:
    with pytest.raises(process_save.Refused, match="tick Update timeline"):
        process_save._reaches(
            {"applicants_email": False, "evaluators_email": True, "evaluators_timeline": False},
            "o1",
            1,
            set(),
        )


def _tick(key: str, to: tuple[str, ...]) -> None:
    """Process saved with the outcome's ticks set to ``to``."""
    built = tuple(
        replace(
            st,
            status="Draft",
            columns=tuple(replace(c, reaches=to) if c.key == key else c for c in st.columns),
        )
        for st in stages.plan_of(MODEL).stages
    )
    session = db.new_session()
    try:
        revision = session.scalars(
            select(Exercise.process_revision).where(Exercise.public_id == MODEL)
        ).one()
        process_store.save(session, MODEL, built, revision, None)
        session.commit()
    finally:
        session.close()


def test_the_ticks_are_kept_with_the_timeline() -> None:
    _tick("o2", ("Evaluators",))
    assert _outcome("o2").reaches == ("Evaluators",) and _outcome("o1").reaches == ("Applicants",)


def test_a_release_still_to_open_follows_the_ticks(monkeypatch: pytest.MonkeyPatch) -> None:
    """One unticked must not see it open; one ticked has it at that time."""
    monkeypatch.setattr(locks, "release_lock", lambda e, o: locks.OPEN)
    assert _release("o2", opens="2026-12-05T09:00").status_code == 200
    opens = _outcome("o2").opens
    _tick("o2", ("Evaluators",))
    assert _live("o2") == ["reviewers"] and _outcome("o2").opens == opens
    _tick("o2", BOTH)
    assert _live("o2") == ["applicants", "reviewers"] and _outcome("o2").opens == opens
    _tick("o2", ())
    assert _live("o2") == [] and _outcome("o2").opens == ""


def test_an_open_release_waits_until_it_is_next_released() -> None:
    before = _live("o1")
    _tick("o1", ("Evaluators",))
    assert before == ["applicants"] == _live("o1")


def test_a_released_outcome_says_when_its_ticks_are_read_next() -> None:
    page = TestClient(host_with(("applydesk",))[0]).get(
        f"/applydesk/operator/exercises/{MODEL}/process"
    )
    assert "to applicants. A change to whom it reaches waits" in page.text
