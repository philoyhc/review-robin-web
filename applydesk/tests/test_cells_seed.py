"""The Dossiers grid's cells, kept (segment AD2H rung 2): the seed stores
each sample's timeline as Process would, then records its cells against it
(`applydesk/cells.py`), once; the model exercise's release is recorded and
read back; a hand-set cell keeps its reason."""

from __future__ import annotations

import pytest
from sqlalchemy import func, select

from applydesk import cells, db, process_store, seed, stages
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
