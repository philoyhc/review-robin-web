"""What a draft lacks before it is published (`sample_data.setup_missing`):
its dates are its first stage's as Process saved them. The author's check
(2026-11-29): Home listed *Dates* under Blocking publication although
Process had saved the stage's dates, reading the exercise's sample fields,
which an exercise made with New exercise never sets."""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime

import pytest
from fastapi.testclient import TestClient

from applydesk import db, process_store, sample_data, stages
from applydesk.lookups import exercise_or_404
from applydesk.tests._host import host_with

pytestmark = pytest.mark.usefixtures("applydesk_db")

LOBBY = "/applydesk/operator/exercises"
DATED = stages.StageDates(datetime(2026, 11, 29, 15, 34), datetime(2026, 11, 30, 15, 34))


def _client() -> TestClient:
    return TestClient(host_with(("applydesk",))[0], follow_redirects=False)


def _made(client: TestClient) -> str:
    made = client.post(f"{LOBBY}/new", data={"name": "Dates check"})
    return made.headers["location"].rsplit("/", 1)[-1]


def _save_first_stage(public_id: str, when: stages.StageDates | None) -> None:
    plan = stages.plan_of(public_id).stages
    built = (replace(plan[0], when=when, status="Draft"), *plan[1:])
    session = db.new_session()
    try:
        process_store.save(session, public_id, built, 0, None)
        session.commit()
    finally:
        session.close()


def _missing(public_id: str) -> set[str]:
    return {label for label, _ in sample_data.setup_missing(exercise_or_404(public_id))}


def test_a_draft_stage_saved_with_dates_does_not_list_dates() -> None:
    client = _client()
    made = _made(client)
    _save_first_stage(made, DATED)
    assert "Dates" not in _missing(made)
    home = client.get(f"{LOBBY}/{made}").text
    assert ">Dates</a> not set" not in home
    assert "has no start and end" not in home


def test_an_exercise_process_never_saved_lists_dates() -> None:
    made = _made(_client())
    assert "Dates" in _missing(made)


def test_a_first_stage_saved_without_dates_lists_dates() -> None:
    client = _client()
    made = _made(client)
    _save_first_stage(made, None)
    assert "Dates" in _missing(made)
    assert ">Dates</a> not set" in client.get(f"{LOBBY}/{made}").text
