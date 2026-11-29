"""The User Lobby as one table (segment AD4H rung 2, the scaffold):
`me_lobby.rows` makes a row per exercise admitted or applied in, each
application a pill; `/me` draws them, or the empty state."""

from __future__ import annotations

import dataclasses

import pytest
from fastapi.testclient import TestClient

from applydesk import me_lobby, sample_data
from applydesk.tests._host import host_with

pytestmark = pytest.mark.usefixtures("applydesk_db")


def _app(exercise_id: str, public_id: str, state: str) -> sample_data.Application:
    base = sample_data.APPLICATIONS[0]
    return dataclasses.replace(base, exercise_id=exercise_id, public_id=public_id, state=state)


def _open(_: sample_data.Exercise) -> str:
    return "Open"


def test_one_row_per_exercise_admitted_or_applied_in() -> None:
    a, b, c = sample_data.EXERCISES[:3]
    mine = (_app(b.public_id, "app1", "Submitted"), _app(a.public_id, "app2", "Draft"))
    rows = me_lobby.rows(((a, "invited"),), mine, (a, b, c), _open)
    # Admitted first, then the rest as their applications were started.
    assert [r.exercise.public_id for r in rows] == [a.public_id, b.public_id]
    first, second = rows
    assert [(p.label, p.state) for p in first.pills] == [("Application form", "Draft")]
    assert first.note == ""  # a pill says it; no note
    assert second.pills[0].href == f"/me/exercises/{b.public_id}/applications/app1"


def test_several_applications_are_numbered_and_a_bare_admission_has_its_note() -> None:
    a, b = sample_data.EXERCISES[:2]
    mine = (_app(a.public_id, "x1", "Submitted"), _app(a.public_id, "x2", "Draft"))
    rows = me_lobby.rows(((a, "open"), (b, "dossier")), mine, (a, b), _open)
    assert [p.label for p in rows[0].pills] == ["Application form 1", "Application form 2"]
    assert rows[1].pills == () and rows[1].note == "Dossier held"


def test_an_application_in_an_exercise_not_shown_has_no_row() -> None:
    a = sample_data.EXERCISES[0]
    assert me_lobby.rows((), (_app("gone", "x1", "Draft"),), (a,), _open) == ()


def test_the_lobby_is_one_table_or_the_empty_state(monkeypatch: pytest.MonkeyPatch) -> None:
    client = TestClient(host_with(("applydesk",))[0])
    monkeypatch.setattr(sample_data, "EXERCISES", ())
    page = client.get("/applydesk/me").text
    assert "data-me-empty" in page and "data-me-lobby" not in page
    assert "Use the link its organizers sent you." in page
    for old in ("My applications", "Open to me", "Dossiers I am asked to evaluate"):
        assert old not in page
