"""The Dossiers grid's cells, kept (segment AD2H rung 2): the seed stores
each sample's timeline as Process would, then records its cells against it
(`applydesk/cells.py`), once; the model exercise's release is recorded and
read back; a hand-set cell keeps its reason."""

from __future__ import annotations

import pytest
from sqlalchemy import func, select

from applydesk import cells, db, process_store, sample_data, seed, stages
from applydesk.models import (
    AuditEvent,
    Dossier,
    Exercise,
    GateEntry,
    GateResultValue,
    Outcome,
    OutcomeDecision,
    OutcomeRelease,
)

pytestmark = pytest.mark.usefixtures("applydesk_db")

MODEL = "wa9juxbc2t"


def _count(model: type) -> int:
    session = db.new_session()
    try:
        return session.scalar(select(func.count()).select_from(model)) or 0
    finally:
        session.close()


def test_the_model_s_cells_are_recorded_once_from_its_draw() -> None:
    plan = stages.plan_of(MODEL)
    submitted = [r for r in plan.rows if r.dossier.state == "Submitted"]
    entries = sum(
        1 for r in submitted for c in r.cells.values() if c.value in ("Entered", "Not entered")
    )
    decided = sum(
        1
        for r in submitted
        for k, c in r.cells.items()
        if k.startswith("o") and c.value not in ("", "Pending")
    )
    session = db.new_session()
    try:
        ex = session.scalars(select(Exercise).where(Exercise.public_id == MODEL)).one()
        mine = (
            select(func.count())
            .select_from(GateEntry)
            .join(Dossier, Dossier.id == GateEntry.dossier_id)
            .where(Dossier.exercise_id == ex.id)
        )
        assert session.scalar(mine) == entries
        decisions = (
            select(func.count())
            .select_from(OutcomeDecision)
            .join(Outcome, Outcome.id == OutcomeDecision.outcome_id)
            .where(Outcome.exercise_id == ex.id)
        )
        assert session.scalar(decisions) == decided
        # The one set by hand keeps its reason.
        hand = session.scalars(select(OutcomeDecision).where(OutcomeDecision.how == "hand")).one()
        assert hand.reason == "panel request"
        # Results are numbers where the draw has them.
        assert session.scalar(
            select(func.count())
            .select_from(GateResultValue)
            .where(GateResultValue.number.is_not(None))
        )
        event = session.scalars(
            select(AuditEvent).where(AuditEvent.event_type == "cell.seeded")
        ).first()
        assert event is not None and event.detail["counts"]["entries"] >= entries
    finally:
        session.close()
    before = (_count(GateEntry), _count(GateResultValue), _count(OutcomeDecision))
    session = db.new_session()
    try:
        seed.seed(session)  # a second run records nothing
    finally:
        session.close()
    assert (_count(GateEntry), _count(GateResultValue), _count(OutcomeDecision)) == before


def test_the_timeline_is_stored_with_its_release() -> None:
    session = db.new_session()
    try:
        stored = process_store.load(session, MODEL)
        assert stored is not None and stored.revision == 1
        ex = session.scalars(select(Exercise).where(Exercise.public_id == MODEL)).one()
        assert not cells.store_sample_timeline(session, ex, None)  # once
        release = session.scalars(select(OutcomeRelease)).one()
        assert release.audience == "applicants" and release.withdrawn_at is None
    finally:
        session.close()
    shortlisting = next(c for c in stages.plan_of(MODEL).columns if c.key == "o1")
    assert isinstance(shortlisting, stages.Outcome)
    assert shortlisting.released == "6 Nov · to applicants"


@pytest.mark.parametrize("exercise_id", [MODEL, "k7mfr3pq8z"])
def test_a_sample_s_grid_read_from_the_store_is_its_draw(exercise_id: str) -> None:
    """Rung 3's promise: the grid reads the store, and each dossier's cells
    are the ones its code draws, the value, result, results and hand flag
    alike. An outcome's note is derived as the draw writes it; a gate's is
    its headline result's text, so a gate cell with no result has none
    (author, 2026-12-01)."""
    plan = stages.plan_of(exercise_id)
    drawn = {
        r.dossier.key: r.cells
        for r in stages.sample_cells(exercise_id, sample_data.sample_applications(exercise_id))
    }
    gates = {c.key for c in plan.columns if isinstance(c, stages.Gate)}
    compared = 0
    for row in plan.rows:
        if not row.dossier.enterable:
            assert all(not c.value for c in row.cells.values())  # a draft has no cells
            continue
        for key, cell in row.cells.items():
            was = drawn[row.dossier.key].get(key, stages.Cell(""))
            assert (cell.value, cell.result, cell.extra, cell.by_hand) == (
                was.value,
                was.result,
                was.extra,
                was.by_hand,
            ), (row.dossier.key, key)
            note = was.note if key not in gates or was.result is not None else ""
            assert cell.note == note, (row.dossier.key, key)
            compared += 1
    assert compared
