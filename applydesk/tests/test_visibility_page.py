"""Segment AD2V: the Visibility page. Every dossier item a view may name
is a row and every view a column, in Process order; before a save a
gate's view is the items now *Shown to evaluators*, an outcome's empty; a
cell a view cannot name is greyed (rungs 2 and 4)."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from applydesk import sample_data, stages, visibility, visibility_grid, web
from applydesk.tests._host import host_with

pytestmark = pytest.mark.usefixtures("applydesk_db")

EX = "wa9juxbc2t"  # the model exercise: a form, gates and an outcome


def _page() -> str:
    client = TestClient(host_with(("applydesk",))[0])
    got = client.get(f"/applydesk/operator/exercises/{EX}/visibility")
    assert got.status_code == 200
    return got.text


def test_the_tab_sits_after_process() -> None:
    keys = [k for k, _ in web.SETUP_PAGES]
    assert keys.index("visibility") == keys.index("process") + 1
    page = _page()
    assert ">Visibility<" in page and "data-vis" in page


def test_every_gate_and_outcome_is_a_view_in_process_order() -> None:
    columns = stages.plan_of(EX).columns
    views = visibility_grid.grid(EX).views
    gates = [c for c in columns if isinstance(c, stages.Gate)]
    outcomes = [c for c in columns if isinstance(c, stages.Outcome)]
    assert gates and outcomes
    assert len(views) == len(gates) + 2 * len(outcomes)
    assert [v.at for v in views] == sorted(v.at for v in views)
    page = _page()
    for v in views:
        assert f'data-vis-view="{v.key}"' in page


def test_each_question_field_result_and_reason_is_a_row() -> None:
    grid = visibility_grid.grid(EX)
    keys = {it.key for g in grid.groups for it in g.items}
    questions = [
        c for c in sample_data.form_cards(EX) if c.kind == "field" and c.type != "text" and c.label
    ]
    assert {c.key for c in questions} <= keys
    for c in stages.plan_of(EX).columns:
        if isinstance(c, stages.Gate):
            assert {f"{c.key}.{r.key}" for r in c.results} | {f"{c.key}.entry"} <= keys
        else:
            assert f"{c.key}.reason" in keys


def test_a_gate_starts_with_its_seed_and_an_outcome_empty() -> None:
    grid = visibility_grid.grid(EX)
    views = visibility.of(EX)
    items = [it for g in grid.groups for it in g.items]
    seed = sample_data.sample_seen(EX)  # stored by the seed (segment AD2V)
    assert any(it.key in seed for it in items)
    for v in grid.views:
        for it in items:
            want = not v.outcome and it.key in seed and visibility_grid.applies(it, v)
            assert visibility_grid.shows(views, it, v) is want
    # A gate's own results are never in its own view.
    for v in grid.views:
        for it in items:
            if it.since == v.at:
                assert not visibility_grid.applies(it, v)


def test_an_item_no_view_shows_is_flagged() -> None:
    page = _page()
    grid = visibility_grid.grid(EX)
    views = visibility.of(EX)
    unseen = [
        it for g in grid.groups for it in g.items if visibility_grid.unseen(views, it, grid.views)
    ]
    assert unseen
    body = page.split("data-vis", 1)[1].split("</table>", 1)[0]
    assert body.count("data-vis-unseen>") == len(unseen)  # shown, not hidden
    assert 'data-fb-save="/applydesk/operator/exercises/' in page


def test_an_exercise_with_nothing_to_show_says_so_rather_than_failing() -> None:
    """The gap sweep of 2026-12-12: an exercise with no question, gate or
    outcome drew its empty state through a macro call missing its caller,
    a 500; it now says what to add, linking to Form."""
    client = TestClient(host_with(("applydesk",))[0])
    got = client.get("/applydesk/operator/exercises/n5wg8tjr3e/visibility")
    assert got.status_code == 200
    assert "Nothing to show yet" in got.text
    assert 'href="/applydesk/operator/exercises/n5wg8tjr3e/form"' in got.text
