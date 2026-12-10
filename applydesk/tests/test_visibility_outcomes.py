"""Segment AD2V rung 6: what released outcomes open (ruling 79). To a
candidate, the current candidate view's items of what gates and outcomes
wrote; to a past evaluator (their gate's results in), the current
evaluator view, once an outcome released to evaluators comes after their
gate: their dossier opens to them again, read-only. Resolved in Process
order, so a *Reset* closes what came before."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from applydesk import db, evaluators, sample_data, visibility, visibility_grid
from applydesk.tests._host import host_with
from applydesk.tests.test_evaluator_access import BLIND, HERS, PRIYA, _as
from applydesk.tests.test_pages import _get_as_owner

pytestmark = pytest.mark.usefixtures("applydesk_db")

EX = "wa9juxbc2t"


def _save(exercise: str, items: dict[str, list[str]], modes: dict[str, str]) -> None:
    grid = visibility_grid.grid(exercise)
    session = db.new_session()
    try:
        visibility.save(
            session,
            exercise,
            visibility.revision(exercise),
            items,
            modes,
            {},
            None,
            allowed=lambda view, item: visibility_grid.offered(grid, view, item),
            ceilinged=visibility_grid.ceilinged(grid),
        )
        session.commit()
    finally:
        session.close()


def _outcome_after_a_gate(exercise: str) -> tuple[visibility_grid.View, visibility_grid.Item]:
    """An outcome's candidates view and a gate result written before it."""
    grid = visibility_grid.grid(exercise)
    outcome = next(v for v in grid.views if v.outcome and v.audience == visibility.CANDIDATES)
    item = next(
        it
        for g in grid.groups
        for it in g.items
        if 0 <= it.since < outcome.at and it.key.endswith((".r1", ".entry"))
    )
    return outcome, item


def test_a_candidate_reads_what_a_released_outcome_opens(monkeypatch: pytest.MonkeyPatch) -> None:
    outcome, item = _outcome_after_a_gate(EX)
    key = outcome.key.split(":")[0]
    monkeypatch.setattr(
        visibility_grid,
        "released_to",
        lambda exercise_id, audience: (
            ((key, outcome.at),) if audience == visibility.CANDIDATES else ()
        ),
    )
    client = TestClient(host_with(("applydesk",))[0])
    path = "/applydesk/me/exercises/wa9juxbc2t/applications/m3qx8vkt2n"
    assert "data-me-opened" not in _get_as_owner(client, path).text  # nothing opened yet
    _save(EX, {outcome.key: [item.key]}, {outcome.key: "add"})
    page = _get_as_owner(client, path).text
    assert "data-me-opened" in page and "From the evaluation" in page


def test_a_reset_closes_what_an_earlier_outcome_opened() -> None:
    views = visibility.Views(
        True,
        {"o1:candidates": frozenset({"g1.r1"}), "o2:candidates": frozenset()},
        {"o1:candidates": "add", "o2:candidates": "reset"},
        {},
    )
    assert visibility.current(views, ["o1"], visibility.CANDIDATES) == {"g1.r1"}
    assert visibility.current(views, ["o1", "o2"], visibility.CANDIDATES) == frozenset()


def test_a_past_evaluator_reads_their_dossier_again(monkeypatch: pytest.MonkeyPatch) -> None:
    grid = visibility_grid.grid(BLIND)
    gate = next(v for v in grid.views if not v.outcome)
    outcome = next(
        v
        for v in grid.views
        if v.outcome and v.audience == visibility.EVALUATORS and v.at > gate.at
    )
    question = next(it for it in grid.groups[0].items)
    key = outcome.key.split(":")[0]
    monkeypatch.setattr(evaluators, "gates_for", lambda e, i, d: ())
    monkeypatch.setattr(evaluators, "past_gates_for", lambda e, i, d: (gate.key,))
    monkeypatch.setattr(
        visibility_grid,
        "released_to",
        lambda exercise_id, audience: (
            ((key, outcome.at),) if audience == visibility.EVALUATORS else ()
        ),
    )
    client = _as(monkeypatch, PRIYA)
    url = f"/applydesk/me/exercises/{BLIND}/dossiers/{HERS}"
    _save(BLIND, {}, {})  # saved, but the outcome opens nothing: still closed
    assert client.get(url).status_code == 404
    _save(BLIND, {outcome.key: [question.key]}, {outcome.key: "add"})
    page = client.get(url)
    assert page.status_code == 200
    assert f"<dt>{question.label}</dt>" in page.text
    # A past evaluator of no gate before the outcome is not let in.
    monkeypatch.setattr(
        visibility_grid,
        "released_to",
        lambda exercise_id, audience: (
            ((key, gate.at - 1),) if audience == visibility.EVALUATORS else ()
        ),
    )
    assert client.get(url).status_code == 404
    assert sample_data.exercise(BLIND) is not None
