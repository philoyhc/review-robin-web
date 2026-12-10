"""Segment AD2V rung 2: the Visibility page's scaffold. Every dossier
item a view may name is a row and every view a column, in Process order;
a gate's view starts with the items now *Shown to evaluators*, an
outcome's empty; a cell a view cannot name is greyed; nothing saves."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from applydesk import sample_data, stages, visibility_grid, web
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


def test_a_gate_starts_with_what_is_shown_to_evaluators_and_an_outcome_empty() -> None:
    grid = visibility_grid.grid(EX)
    items = [it for g in grid.groups for it in g.items]
    shown = [it for it in items if it.seeded]
    assert shown  # the model's form shows some answers to evaluators
    for v in grid.views:
        for it in items:
            want = not v.outcome and it.seeded and visibility_grid.applies(it, v)
            assert visibility_grid.seeded(it, v) is want
    # A gate's own results are never in its own view.
    for v in grid.views:
        for it in items:
            if it.since == v.at:
                assert not visibility_grid.applies(it, v)


def test_an_item_no_view_shows_is_flagged_and_nothing_saves() -> None:
    page = _page()
    grid = visibility_grid.grid(EX)
    unseen = [it for g in grid.groups for it in g.items if visibility_grid.unseen(it, grid.views)]
    assert unseen
    assert page.count("data-vis-unseen") == len(unseen)
    # The scaffold's controls are all inert.
    assert "<form" not in page.split("data-vis", 1)[1].split("</table>", 1)[0]
    body = page.split("data-vis", 1)[1].split("</table>", 1)[0]
    assert body.count('type="checkbox" disabled') == body.count('type="checkbox"')
