"""A submission's dossier (segment AD4D rung 2, `dossiers.for_application`):
where the Form is the first item, a submit mints the application's dossier
in the same transaction, audited; a draft or a refused submit has none; one
already held is kept; a Form after Create dossiers mints none (AD4F's)."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from applydesk import applications, db, dossiers, submissions
from applydesk.models import AuditEvent, Dossier
from applydesk.models import Stage as StageRow
from applydesk.tests._host import host_with
from applydesk.tests.test_submissions import (
    _anyone,
    _applicant,
    _exercise,
    _keys,
    _valid,
)
from applydesk.tests.test_submissions import open_form as open_form  # the fixture

pytestmark = pytest.mark.usefixtures("applydesk_db")


@pytest.fixture
def session() -> Iterator[Session]:
    s = db.new_session()
    yield s
    s.close()


def _count(session: Session, application_id: int) -> int:
    return (
        session.scalar(
            select(func.count())
            .select_from(Dossier)
            .where(Dossier.application_id == application_id)
        )
        or 0
    )


def test_a_submit_mints_its_dossier_and_a_draft_has_none(session: Session, open_form: str) -> None:
    exercise = _exercise(session, open_form)
    person = _applicant(session)
    draft = submissions.start(session, exercise, person)
    asked = _keys(session, draft)
    # A refused submit stays a draft, with no dossier (ruling 32).
    broken = _valid(asked) | {asked["Weeks it will run"].key: "13"}
    assert submissions.submit(session, exercise, draft, person, broken, 0, _anyone)
    assert _count(session, draft.id) == 0
    found = submissions.submit(session, exercise, draft, person, _valid(asked), 1, _anyone)
    session.commit()
    assert found == {} and _count(session, draft.id) == 1
    dossier = session.scalars(select(Dossier).where(Dossier.application_id == draft.id)).one()
    assert dossier.public_id != draft.public_id and dossier.exercise_id == exercise.id
    # The latest: the seed's submitted applications hold dossiers of their own.
    event = session.scalars(
        select(AuditEvent)
        .where(AuditEvent.event_type == "dossier.created")
        .order_by(AuditEvent.id.desc())
    ).first()
    assert event is not None
    assert (event.detail or {})["refs"] == {"application_id": draft.id, "dossier_id": dossier.id}
    # The readers see it: the application carries its Dossier ID, and
    # Dossiers lists it.
    (read,) = (a for a in applications.of(open_form) if a.public_id == draft.public_id)
    assert read.dossier_id == dossier.public_id
    client = TestClient(host_with(("applydesk",))[0], follow_redirects=False)
    page = client.get(f"/applydesk/operator/exercises/{open_form}/dossiers").text
    assert dossier.public_id in page
    # Extract's applications file carries it too (the cold read).
    # Its download is audited, and SQLite refuses that write while this
    # session's reads are open.
    minted = dossier.public_id
    session.rollback()
    extract = client.get(f"/applydesk/operator/exercises/{open_form}/extract/applications.csv")
    assert extract.status_code == 200 and minted in extract.text


def test_a_dossier_held_is_kept(session: Session, open_form: str) -> None:
    """An application returned to draft and submitted again keeps its
    dossier (rung 5 relies on it)."""
    exercise = _exercise(session, open_form)
    person = _applicant(session)
    draft = submissions.start(session, exercise, person)
    submissions.submit(session, exercise, draft, person, _valid(_keys(session, draft)), 0, _anyone)
    first = dossiers.for_application(session, exercise, draft, person)
    again = dossiers.for_application(session, exercise, draft, person)
    session.commit()
    assert first is not None and again is not None and first.id == again.id
    assert _count(session, draft.id) == 1


def test_a_form_after_create_dossiers_mints_none(session: Session, open_form: str) -> None:
    """A Form that follows Create dossiers writes to the dossier made for
    the person (AD4F), so its submissions mint none here."""
    exercise = _exercise(session, open_form)
    person = _applicant(session)
    draft = submissions.start(session, exercise, person)
    session.execute(
        update(StageRow)
        .where(StageRow.exercise_id == exercise.id, StageRow.kind == "form")
        .values(position=99)
    )
    first = session.scalars(
        select(StageRow)
        .where(StageRow.exercise_id == exercise.id, StageRow.retired_at.is_(None))
        .order_by(StageRow.position, StageRow.id)
    ).first()
    assert first is not None
    first.kind = "candidates"
    session.flush()
    assert not dossiers.form_first(session, exercise)
    assert dossiers.for_application(session, exercise, draft, person) is None
    assert _count(session, draft.id) == 0
