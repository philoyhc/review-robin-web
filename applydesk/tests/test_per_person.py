"""*Max dossiers per person* held on the server (segment AD4D rung 3): a
person's submitted, not withdrawn, applications count; *Start* is refused
at the maximum unless a draft is there to continue; a submit past it is
refused after its save, the answers kept as a draft; a withdrawn
application frees its place (G4)."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from applydesk import db, ids, submissions
from applydesk.models import Application, Person
from applydesk.submissions import Refused
from applydesk.tests._host import host_with
from applydesk.tests.test_submissions import _anyone, _applicant, _exercise, _keys, _valid
from applydesk.tests.test_submissions import open_form as open_form  # the fixture

pytestmark = pytest.mark.usefixtures("applydesk_db")


@pytest.fixture
def session() -> Iterator[Session]:
    s = db.new_session()
    yield s
    s.close()


def _submitted(
    session: Session, exercise_id: int, person: Person, state: str = "submitted"
) -> None:
    """An application already submitted (or withdrawn), as one made earlier."""
    now = datetime.now(UTC)
    session.add(
        Application(
            public_id=ids.generate_public_id(),
            exercise_id=exercise_id,
            person_id=person.id,
            name="Earlier",
            title="",
            state=state,
            started_at=now,
            submitted_at=now,
            withdrawn_at=now if state == "withdrawn" else None,
            answers={},
            revision=0,
        )
    )
    session.flush()


def _submit(session: Session, open_form: str, person: Person) -> Application:
    exercise = _exercise(session, open_form)
    draft = submissions.start(session, exercise, person)
    found = submissions.submit(
        session, exercise, draft, person, _valid(_keys(session, draft)), 0, _anyone
    )
    assert found == {}
    return draft


def test_under_the_maximum_a_person_submits_again(session: Session, open_form: str) -> None:
    exercise = _exercise(session, open_form)
    exercise.dossiers_per_person = 2
    person = _applicant(session)
    _submit(session, open_form, person)
    assert submissions.held(session, exercise, person) == 1
    _submit(session, open_form, person)
    session.commit()
    assert submissions.held(session, exercise, person) == 2


def test_at_the_maximum_start_is_refused_and_a_withdrawn_one_frees_a_place(
    session: Session, open_form: str
) -> None:
    exercise = _exercise(session, open_form)
    exercise.dossiers_per_person = 1
    person = _applicant(session)
    first = _submit(session, open_form, person)
    session.commit()
    with pytest.raises(Refused) as refused:
        submissions.start(session, exercise, person)
    assert refused.value.key == "at_most"
    assert "one application" in str(refused.value)
    assert submissions.start_refusal(open_form, person.id) == "at_most"
    # Withdrawn, its place is free (G4).
    first.state = "withdrawn"
    first.withdrawn_at = datetime.now(UTC)
    session.commit()
    assert submissions.held(session, exercise, person) == 0
    assert submissions.start_refusal(open_form, person.id) == ""
    assert submissions.start(session, exercise, person).state == "draft"


def test_a_draft_is_continued_at_the_maximum_but_not_submitted(
    session: Session, open_form: str
) -> None:
    """A draft is not a dossier, so it is continued at the maximum; its
    submit is refused, its answers kept (the maximum lowered, or an
    application returned to draft)."""
    exercise = _exercise(session, open_form)
    exercise.dossiers_per_person = 1
    person = _applicant(session)
    draft = submissions.start(session, exercise, person)
    _submitted(session, exercise.id, person)  # one made since
    session.commit()
    assert submissions.start(session, exercise, person).id == draft.id
    assert submissions.start_refusal(open_form, person.id) == ""
    sent = _valid(_keys(session, draft))
    with pytest.raises(Refused) as refused:
        submissions.submit(session, exercise, draft, person, sent, 0, _anyone)
    assert refused.value.key == "at_most"
    assert draft.state == "draft" and draft.answers == sent  # saved before refusing


def test_a_withdrawn_or_draft_application_does_not_count(session: Session, open_form: str) -> None:
    exercise = _exercise(session, open_form)
    person = _applicant(session)
    _submitted(session, exercise.id, person, "withdrawn")
    submissions.start(session, exercise, person)
    assert submissions.held(session, exercise, person) == 0


def test_the_page_keeps_the_answers_when_the_maximum_refuses(open_form: str) -> None:
    """Through the route: the refusal is said, and the save stands."""
    client = TestClient(host_with(("applydesk",))[0], follow_redirects=False)
    base = f"/applydesk/me/exercises/{open_form}"
    assert client.post(f"{base}/applications").status_code == 303
    session = db.new_session()
    try:
        exercise = _exercise(session, open_form)
        exercise.dossiers_per_person = 1
        draft = session.scalars(  # the one just started, newest
            select(Application)
            .where(Application.exercise_id == exercise.id, Application.state == "draft")
            .order_by(Application.id.desc())
            .limit(1)
        ).one()
        person = session.get(Person, draft.person_id)
        assert person is not None
        _submitted(session, exercise.id, person)
        asked = _keys(session, draft)
        draft_id = draft.public_id
        session.commit()
    finally:
        session.close()
    form = {"revision": "0", "action": "submit"} | {
        k: v for k, v in _valid(asked).items() if isinstance(v, str)
    }
    reply = client.post(f"{base}/applications/{draft_id}", data=form)
    assert reply.status_code == 409
    assert "the most this exercise allows" in reply.text
    session = db.new_session()
    try:
        kept = session.scalars(select(Application).where(Application.public_id == draft_id)).one()
        assert kept.state == "draft" and kept.answers and kept.revision == 1
    finally:
        session.close()
    page = client.get(base).text
    assert "Continue your draft" in page
