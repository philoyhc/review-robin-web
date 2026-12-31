"""An application for a *Create dossiers* dossier (segment AD4F rung 2,
`applydesk/picking.py` and `submissions.start`): the person's own dossiers
offered, one live application each, a withdrawn one freeing it, and the
*Pre-fill, editable* answers copied into the draft."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime

import pytest
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from applydesk import candidates, db, picking, submissions
from applydesk.models import (
    AuditEvent,
    Candidate,
    Dossier,
    DossierField,
    Exercise,
    Gate,
    GateEntry,
    Person,
    Stage,
)
from applydesk.submissions import Refused
from applydesk.tests._later_form import later_form

pytestmark = pytest.mark.usefixtures("applydesk_db")

ANA, BEN = "ana@example.edu", "ben@example.edu"


@pytest.fixture
def session() -> Iterator[Session]:
    s = db.new_session()
    yield s
    s.close()


@pytest.fixture
def exercise(session: Session) -> Exercise:
    public_id = later_form(
        [
            (ANA, "First", "Physics", "Seen before"),
            (ANA, "Second", "", ""),
            (BEN, "Only", "Chemistry", ""),
        ]
    )
    return session.scalars(select(Exercise).where(Exercise.public_id == public_id)).one()


def _person(session: Session, address: str) -> Person:
    found = candidates.on_record(session, address)
    assert found is not None
    return found


def _refused(session: Session, exercise: Exercise, person: Person, wanted: str = "") -> str:
    with pytest.raises(Refused) as refused:
        submissions.start(session, exercise, person, wanted)
    return refused.value.key


def test_one_free_dossier_needs_no_pick_and_is_filled_from(
    session: Session, exercise: Exercise
) -> None:
    ben = _person(session, BEN)
    (only,) = picking.offered(session, exercise, ben)
    assert (only.title, only.free) == ("Only", True)
    draft = submissions.start(session, exercise, ben)
    asked = {c.label: c.key for c in submissions.cards(session, draft)}
    # The editable link alone is copied: a *Show only* one takes no answer.
    assert draft.answers == {asked["Department"]: "Chemistry"}
    assert draft.dossier_id == only.row_id
    event = session.scalars(
        select(AuditEvent)
        .where(AuditEvent.event_type == "application.started")
        .order_by(AuditEvent.id.desc())
    ).first()
    assert event is not None
    assert (event.detail or {})["refs"] == {
        "application_id": draft.id,
        "dossier_id": only.row_id,
    }
    # Its dossier taken, there is none to start for; the draft is still
    # worked on.
    session.commit()
    assert _refused(session, exercise, ben) == "none_free"
    assert submissions.start_refusal(exercise.public_id, ben.id) == "none_free"
    assert submissions.workable(exercise.public_id, ben.id)


def test_several_free_are_picked_from_one_application_each(
    session: Session, exercise: Exercise
) -> None:
    ana, ben = _person(session, ANA), _person(session, BEN)
    first, second = picking.offered(session, exercise, ana)
    assert [d.title for d in (first, second)] == ["First", "Second"]
    assert _refused(session, exercise, ana) == "pick"
    assert submissions.start_refusal(exercise.public_id, ana.id) == ""
    # Another's dossier, or none there is, is not hers to pick.
    (theirs,) = picking.offered(session, exercise, ben)
    assert _refused(session, exercise, ana, theirs.public_id) == "not_your_dossier"
    assert _refused(session, exercise, ana, "nosuch") == "not_your_dossier"
    # A draft for each, beyond the Form's own maximum of one.
    assert exercise.dossiers_per_person == 1
    a = submissions.start(session, exercise, ana, second.public_id)
    assert a.dossier_id == second.row_id and a.answers == {}
    assert _refused(session, exercise, ana, second.public_id) == "dossier_taken"
    b = submissions.start(session, exercise, ana)  # the one left
    assert b.dossier_id == first.row_id
    for app in (a, b):
        key = next(c.key for c in submissions.cards(session, app) if c.label == "Department")
        sent = {key: "Physics"}
        assert submissions.submit(session, exercise, app, ana, sent, 0, lambda _p, _a: True) == {}
    assert {a.state, b.state} == {"submitted"}


def test_a_withdrawn_application_frees_its_dossier(session: Session, exercise: Exercise) -> None:
    ben = _person(session, BEN)
    first = submissions.start(session, exercise, ben)
    key = next(c.key for c in submissions.cards(session, first) if c.label == "Department")
    submissions.submit(session, exercise, first, ben, {key: "Physics"}, 0, lambda _p, _a: True)
    assert _refused(session, exercise, ben) == "none_free"
    session.commit()
    submissions.withdraw(session, exercise, first, ben, "")
    again = submissions.start(session, exercise, ben)
    assert again.id != first.id and again.dossier_id == first.dossier_id


def test_a_new_application_for_a_dossier_leaves_it_undecided(
    session: Session, exercise: Exercise
) -> None:
    """A later form's gate, not yet sent: the dossier's first application
    leaves its entry; another after a withdrawal sends it back to undecided,
    as one submitted again does (the author, 2026-12-31)."""
    ben = _person(session, BEN)
    (free,) = picking.offered(session, exercise, ben)
    stage = Stage(exercise_id=exercise.id, key="s9", position=9, status="published")
    session.add(stage)
    session.flush()
    gate = Gate(exercise_id=exercise.id, stage_id=stage.id, key="g9", label="Review", position=0)
    session.add(gate)
    session.flush()
    session.add(
        GateEntry(
            dossier_id=free.row_id,
            gate_id=gate.id,
            entered=True,
            how="hand",
            set_at=datetime.now(UTC),
        )
    )
    session.commit()
    left: list[int] = []
    for _ in range(2):
        app = submissions.start(session, exercise, ben)
        key = next(c.key for c in submissions.cards(session, app) if c.label == "Department")
        submissions.submit(session, exercise, app, ben, {key: "Physics"}, 0, lambda _p, _a: True)
        session.commit()
        left.append(
            len(session.scalars(select(GateEntry.id).where(GateEntry.gate_id == gate.id)).all())
        )
        submissions.withdraw(session, exercise, app, ben, "")
        session.commit()
    assert left == [1, 0]


def test_returned_to_draft_beside_another_draft(session: Session, exercise: Exercise) -> None:
    """One draft at a time is each dossier's, so a draft for another
    dossier does not stop a return; the link is kept."""
    ana = _person(session, ANA)
    first, second = picking.offered(session, exercise, ana)
    app = submissions.start(session, exercise, ana, first.public_id)
    key = next(c.key for c in submissions.cards(session, app) if c.label == "Department")
    submissions.submit(session, exercise, app, ana, {key: "Physics"}, 0, lambda _p, _a: True)
    submissions.start(session, exercise, ana, second.public_id)
    session.commit()
    submissions.return_to_draft(session, exercise, app, None, "")
    assert app.state == "draft" and app.dossier_id == first.row_id


def test_a_dossier_not_minted_or_removed_is_not_offered(
    session: Session, exercise: Exercise
) -> None:
    ana, ben = _person(session, ANA), _person(session, BEN)
    first, _ = picking.offered(session, exercise, ana)
    entry = session.scalar(select(Dossier.candidate_id).where(Dossier.id == first.row_id))
    assert entry is not None
    candidates.remove(session, exercise.public_id, entry, None)
    assert [d.title for d in picking.offered(session, exercise, ana)] == ["Second"]
    assert _refused(session, exercise, ana, first.public_id) == "not_your_dossier"
    # An entry with no dossier yet: Ben's is taken away, as before publishing.
    (only,) = picking.offered(session, exercise, ben)
    session.delete(session.get_one(Dossier, only.row_id))
    session.flush()
    assert picking.offered(session, exercise, ben) == ()
    assert _refused(session, exercise, ben) == "no_dossier"


def test_an_untitled_dossier_goes_by_its_place(session: Session, exercise: Exercise) -> None:
    ana = _person(session, ANA)
    session.execute(update(Candidate).where(Candidate.title == "Second").values(title=""))
    assert [d.title for d in picking.offered(session, exercise, ana)] == ["First", "Dossier 2"]


def test_a_field_retired_or_no_longer_fitting_fills_nothing(
    session: Session, exercise: Exercise
) -> None:
    ben = _person(session, BEN)
    session.execute(
        update(DossierField).where(DossierField.key == "d1").values(options="Physics, Biology")
    )
    session.expire_all()
    assert submissions.start(session, exercise, ben).answers == {}
