"""Segment AD2V rung 3: the views stored, and read. Before an exercise's
first save each gate's view is what is *Shown to evaluators* and each
outcome's is empty; once saved, the stored rows are the views. An
outcome's view continues, adds to or resets the previous one's, resolved
in Process order; a ceiling bounds every view (ruling 71)."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from sqlalchemy import select

from applydesk import db, sample_data, stages, visibility, visibility_grid
from applydesk.models import Exercise, FormCard, ViewItem, ViewMode
from applydesk.models import Visibility as VisibilityRow

pytestmark = pytest.mark.usefixtures("applydesk_db")

EX = "wa9juxbc2t"


def _gates() -> list[str]:
    return [c.key for c in stages.plan_of(EX).columns if isinstance(c, stages.Gate)]


def _save(items: dict[str, set[str]], modes: dict[str, str] | None = None) -> None:
    session = db.new_session()
    try:
        row = session.scalars(select(Exercise).where(Exercise.public_id == EX)).one()
        session.add(VisibilityRow(exercise_id=row.id, revision=1, saved_at=datetime.now(UTC)))
        for view, keys in items.items():
            for key in keys:
                session.add(ViewItem(exercise_id=row.id, view=view, item=key))
        for view, mode in (modes or {}).items():
            session.add(ViewMode(exercise_id=row.id, view=view, mode=mode))
        session.commit()
    finally:
        session.close()


def test_before_a_save_each_gate_shows_its_seed() -> None:
    views = visibility.of(EX)
    assert not views.saved
    shown = sample_data.sample_seen(EX)  # stored by the seed
    assert shown and views.view(visibility.SEED) == shown
    for gate in _gates():
        assert visibility.gate_view(views, gate) == shown
    assert visibility.current(views, ["o1"], visibility.CANDIDATES) == frozenset()


def test_once_saved_the_stored_rows_are_the_views() -> None:
    first, *rest = _gates()
    _save({first: {"q1"}})
    views = visibility.of(EX)
    assert views.saved
    assert visibility.gate_view(views, first) == {"q1"}
    for gate in rest:  # a gate the save names nothing for shows nothing
        assert visibility.gate_view(views, gate) == frozenset()


def test_an_outcome_continues_adds_or_resets_in_order() -> None:
    c = visibility.CANDIDATES
    _save(
        {"o1:candidates": {"g1.r1"}, "o2:candidates": {"d1"}, "o3:candidates": {"q2"}},
        {"o1:candidates": "add", "o2:candidates": "add", "o3:candidates": "reset"},
    )
    views = visibility.of(EX)
    assert visibility.current(views, ["o1"], c) == {"g1.r1"}
    assert visibility.current(views, ["o1", "o2"], c) == {"g1.r1", "d1"}
    # A reset drops what came before; it is never unioned back.
    assert visibility.current(views, ["o1", "o2", "o3"], c) == {"q2"}


def test_continue_keeps_the_previous_view_and_names_nothing_of_its_own() -> None:
    c = visibility.CANDIDATES
    _save({"o1:candidates": {"q1"}, "o2:candidates": {"q2"}}, {"o1:candidates": "add"})
    views = visibility.of(EX)
    assert visibility.current(views, ["o1", "o2"], c) == {"q1"}  # o2 continues
    assert visibility.current(views, ["o2"], c) == frozenset()  # the first continues nothing


def test_a_ceiling_bounds_every_view() -> None:
    first = _gates()[0]
    session = db.new_session()
    try:
        row_id = session.scalars(select(Exercise.id).where(Exercise.public_id == EX)).one()
        for n, (key, ceiling) in enumerate((("q901", "evaluators"), ("q902", "both"))):
            session.add(
                FormCard(
                    exercise_id=row_id,
                    key=key,
                    position=900 + n,
                    kind="field",
                    label=key,
                    ceiling=ceiling,
                )
            )
        session.commit()
    finally:
        session.close()
    both = {"q901", "q902"}
    _save({first: both, "o1:candidates": both}, {"o1:candidates": "add"})
    views = visibility.of(EX)
    assert visibility.gate_view(views, first) == frozenset()
    assert visibility.current(views, ["o1"], visibility.CANDIDATES) == {"q901"}


def test_an_entry_shows_its_own_reason_never_the_gates_result() -> None:
    """Codex on #4464: a view naming a gate's entry but not its results
    reads the entry's own row, not Dossiers' note, which carries the
    headline result."""
    from applydesk import extract

    plan = stages.plan_of(EX)
    gate = next(c for c in plan.columns if isinstance(c, stages.Gate))
    row = next(
        r
        for r in plan.rows
        if (c := r.cells.get(gate.key)) is not None
        and c.result is not None
        and c.note
        and r.application
    )
    note = row.cells[gate.key].note  # Dossiers' note: the headline result
    assert extract.result_values(row.cells[gate.key], gate)[0]
    [(label, value)] = visibility_grid.viewed_results(
        EX, row.dossier.key, frozenset({f"{gate.key}.entry"})
    )
    assert label.endswith("Entry")
    assert note not in value
    assert value == "—" or value.startswith(("Entered", "Not entered"))


def test_a_text_headline_is_read() -> None:
    """Codex on #4464: a headline that is text sits in ``head``."""
    from applydesk import extract

    gate = next(c for c in stages.plan_of(EX).columns if isinstance(c, stages.Gate))
    cell = stages.Cell(value="", result=None, head="Strong yes")
    assert extract.result_values(cell, gate)[0] == "Strong yes"


@pytest.mark.parametrize(
    ("exercise", "labels"),
    [
        (
            "wa9juxbc2t",
            [
                "Year of study",
                "Faculty",
                "Currently an RA?",
                "Residence",
                "Why you want to be an RA",
                "Relevant experience",
            ],
        ),
        (
            "r6tm4kq9wz",
            [
                "Project title",
                "Summary",
                "Methods",
                "Months the project will run",
                "Field of study",
            ],
        ),
    ],
)
def test_a_samples_seed_is_what_its_switch_showed(exercise: str, labels: list[str]) -> None:
    """The questions each sample marked *Shown to evaluators* before the
    switch retired (the rung 7 read: pinned, not derived)."""
    seen = sample_data.sample_seen(exercise)
    assert [c.label for c in sample_data.sample_form(exercise) if c.key in seen] == labels


def test_the_seed_is_stored_once_and_a_save_replaces_it() -> None:
    """Segment AD2V rung 7: the seed is kept as rows, seeded once; a save
    drops it, and a second seed then writes nothing."""
    session = db.new_session()
    try:
        row = session.scalars(select(Exercise).where(Exercise.public_id == EX)).one()
        assert visibility.seed_sample(session, row, None) == 0  # kept already
        session.rollback()
    finally:
        session.close()
    _save({})
    assert visibility.of(EX).view(visibility.SEED) == frozenset()  # a save is the views
    session = db.new_session()
    try:
        row = session.scalars(select(Exercise).where(Exercise.public_id == EX)).one()
        assert visibility.seed(session, row, ["q2"]) == 0  # never after a save
    finally:
        session.close()
