"""Segment AD2V rung 4: the Visibility page's *Save*. The whole grid is
kept, guarded by the revision the page opened at; a cell the page does not
offer, a mode or ceiling not among the choices, and a ticked cell a
ceiling bars are refused; an outcome view on *Continue* keeps nothing of
its own; each save is audited."""

from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from applydesk import db, visibility, visibility_grid
from applydesk.models import AuditEvent, Exercise, FormCard
from applydesk.tests._host import host_with

pytestmark = pytest.mark.usefixtures("applydesk_db")

EX = "wa9juxbc2t"
URL = f"/applydesk/operator/exercises/{EX}/visibility"


def _client() -> TestClient:
    return TestClient(host_with(("applydesk",))[0])


def _grid() -> visibility_grid.Grid:
    return visibility_grid.grid(EX)


def _first_gate_and_outcome() -> tuple[visibility_grid.View, visibility_grid.View]:
    views = _grid().views
    gate = next(v for v in views if not v.outcome)
    outcome = next(v for v in views if v.outcome and v.audience == visibility.CANDIDATES)
    return gate, outcome


def _a_question() -> str:
    return next(it.key for it in _grid().groups[0].items)


def _post(client: TestClient, **over: Any) -> Any:
    body: dict[str, Any] = {
        "revision": visibility.revision(EX),
        "items": {},
        "modes": {},
        "ceilings": {},
    }
    body.update(over)
    return client.post(URL, json=body)


def test_a_save_keeps_the_grid_and_the_page_reads_it_back() -> None:
    gate, outcome = _first_gate_and_outcome()
    q = _a_question()
    client = _client()
    got = _post(client, items={gate.key: [q], outcome.key: [q]}, modes={outcome.key: "add"})
    assert got.status_code == 200, got.text
    assert got.json() == {"saved": True, "revision": 1}
    views = visibility.of(EX)
    assert views.saved
    assert views.view(gate.key) == {q}
    assert views.view(outcome.key) == {q} and views.mode(outcome.key) == "add"
    page = client.get(URL).text
    assert 'data-revision="1"' in page
    session = db.new_session()
    try:
        n = session.scalar(
            select(func.count())
            .select_from(AuditEvent)
            .where(AuditEvent.event_type == "exercise.visibility_saved")
        )
    finally:
        session.close()
    assert n == 1


def test_a_save_from_an_older_page_is_refused() -> None:
    client = _client()
    assert _post(client).status_code == 200
    stale = client.post(URL, json={"revision": 0, "items": {}, "modes": {}, "ceilings": {}})
    assert stale.status_code == 409
    assert "saved since the page opened" in stale.json()["error"]


def test_a_cell_the_page_does_not_offer_is_refused() -> None:
    gate, _ = _first_gate_and_outcome()
    own = next(it for g in _grid().groups for it in g.items if it.since == gate.at)
    got = _post(_client(), items={gate.key: [own.key]})
    assert got.status_code == 409  # a gate's own result in its own view
    assert _post(_client(), items={"nope": ["q1"]}).status_code == 409


def test_continue_keeps_nothing_of_its_own() -> None:
    _, outcome = _first_gate_and_outcome()
    got = _post(_client(), items={outcome.key: [_a_question()]}, modes={outcome.key: "continue"})
    assert got.status_code == 200
    assert visibility.of(EX).view(outcome.key) == frozenset()


def test_a_bad_mode_or_ceiling_is_refused() -> None:
    _, outcome = _first_gate_and_outcome()
    assert _post(_client(), modes={outcome.key: "sometimes"}).status_code == 400
    assert _post(_client(), ceilings={_a_question(): "nobody"}).status_code == 400
    assert _post(_client(), ceilings={"g1.r1": "evaluators"}).status_code == 400
    assert _post(_client(), revision="1").status_code == 400


def test_a_ticked_cell_its_ceiling_bars_is_refused_and_a_ceiling_is_kept() -> None:
    gate, _ = _first_gate_and_outcome()
    session = db.new_session()
    try:
        row_id = session.scalars(select(Exercise.id).where(Exercise.public_id == EX)).one()
        q = _a_question()
        if (
            session.scalar(
                select(FormCard.id).where(FormCard.exercise_id == row_id, FormCard.key == q)
            )
            is None
        ):
            session.add(FormCard(exercise_id=row_id, key=q, position=0, kind="field", label=q))
            session.commit()
    finally:
        session.close()
    client = _client()
    barred = _post(client, items={gate.key: [q]}, ceilings={q: "evaluators"})
    assert barred.status_code == 400 and "ceiling" in barred.json()["error"]
    kept = _post(client, ceilings={q: "candidates"}, items={gate.key: [q]})
    assert kept.status_code == 200, kept.text
    assert visibility.of(EX).ceilings[q] == "candidates"
    # Its card names it (rung 7).
    assert visibility_grid.ceiling_labels(EX) == {q: "Never to candidates"}


def test_a_ceiling_on_a_form_never_saved_is_refused() -> None:
    session = db.new_session()
    try:
        row_id = session.scalars(select(Exercise.id).where(Exercise.public_id == EX)).one()
        stored = session.scalar(
            select(func.count()).select_from(FormCard).where(FormCard.exercise_id == row_id)
        )
    finally:
        session.close()
    if stored:
        pytest.skip("the model's form is stored")
    got = _post(_client(), ceilings={_a_question(): "candidates"})
    assert got.status_code == 400 and "Save the Form once" in got.json()["error"]


def test_a_save_builds_the_grid_once_under_the_lock(monkeypatch: pytest.MonkeyPatch) -> None:
    """Codex on #4463: a save checks every ticked cell against one grid,
    read once under the lock, never one grid per cell."""
    gate, _ = _first_gate_and_outcome()
    many = [it.key for g in _grid().groups for it in g.items if it.since < gate.at]
    assert len(many) > 2
    real = visibility_grid.grid
    built: list[str] = []

    def counted(exercise_id: str) -> visibility_grid.Grid:
        built.append(exercise_id)
        return real(exercise_id)

    monkeypatch.setattr(visibility_grid, "grid", counted)
    assert _post(_client(), items={gate.key: many}).status_code == 200
    assert len(built) == 2  # the ceilings' before the lock, the cells' under it
