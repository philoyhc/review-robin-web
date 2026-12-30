"""The operator's *Return to draft* (segment AD4D rung 5; rulings 45 and
49): a submitted application back to a draft its applicant edits and
submits again, under withdrawal's limit; refused while its applicant holds
another draft; its dossier kept, so its ID stands; per row and for the
ticked rows, each on its own."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from applydesk import applications, db, submissions, versions, workflow
from applydesk.models import Application, ApplicationVersion, AuditEvent, Dossier, Person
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


def _submitted(session: Session, open_form: str, person: Person) -> Application:
    exercise = _exercise(session, open_form)
    draft = submissions.start(session, exercise, person)
    sent = _valid(_keys(session, draft))
    assert submissions.submit(session, exercise, draft, person, sent, draft.revision, _anyone) == {}
    session.commit()
    return draft


def _dossier(session: Session, app: Application) -> Dossier:
    return session.scalars(select(Dossier).where(Dossier.application_id == app.id)).one()


def test_returned_and_submitted_again_it_keeps_its_dossier(
    session: Session, open_form: str
) -> None:
    exercise = _exercise(session, open_form)
    person = _applicant(session)
    operator = _applicant(session, "operator.one@example.edu")
    app = _submitted(session, open_form, person)
    first = _dossier(session, app).public_id
    submissions.return_to_draft(session, exercise, app, operator, "Fix the title")
    session.commit()
    assert app.state == "draft" and app.submitted_at is None
    event = session.scalar(
        select(AuditEvent).where(AuditEvent.event_type == "application.returned_to_draft")
    )
    assert event is not None and (event.detail or {})["reason"] == "Fix the title"
    # As a draft it shows no dossier and no longer counts (ruling 32).
    (read,) = (a for a in applications.of(open_form) if a.public_id == app.public_id)
    assert read.state == "Draft" and read.dossier_id == ""
    assert submissions.held(session, exercise, person) == 0
    # Its applicant continues it and submits again: the same dossier.
    assert submissions.start(session, exercise, person).id == app.id
    sent = _valid(_keys(session, app))
    assert submissions.submit(session, exercise, app, person, sent, app.revision, _anyone) == {}
    session.commit()
    assert app.state == "submitted" and _dossier(session, app).public_id == first


def test_each_submit_keeps_a_version_and_an_edit_changes_none(
    session: Session, open_form: str
) -> None:
    """Segment AD3 rung 2 (R3)."""
    exercise = _exercise(session, open_form)
    person = _applicant(session)
    app = _submitted(session, open_form, person)
    keys = _keys(session, app)
    first = dict(app.answers or {})
    submissions.return_to_draft(session, exercise, app, None, "")
    # A draft's save is no version.
    label, card = next((k, c) for k, c in keys.items() if c.type == "string")
    changed = {**_valid(keys), card.key: f"{label}, corrected"}
    submissions.save(session, exercise, app, person, changed, app.revision)
    assert submissions.submit(session, exercise, app, person, changed, app.revision, _anyone) == {}
    session.commit()
    session.expire_all()  # both read back, as SQLite drops the zone
    kept = session.scalars(
        select(ApplicationVersion)
        .where(ApplicationVersion.application_id == app.id)
        .order_by(ApplicationVersion.number)
    ).all()
    assert [v.number for v in kept] == [1, 2]
    assert kept[0].answers == first and kept[1].answers == app.answers != first
    assert kept[1].submitted_at == app.submitted_at
    assert kept[0].form_version_id == app.form_version_id
    # What a send notes is the latest.
    assert versions.entered(session, {"d-one": app.public_id, "d-two": "zzzzzzzzzz"}) == {
        "d-one": {"application": app.public_id, "version": 2}
    }


def test_what_is_refused(session: Session, open_form: str, monkeypatch: pytest.MonkeyPatch) -> None:
    exercise = _exercise(session, open_form)
    exercise.dossiers_per_person = 2
    person = _applicant(session)
    operator = _applicant(session, "operator.one@example.edu")
    app = _submitted(session, open_form, person)
    # Another draft held by its applicant: one draft at a time (AD4C).
    other = submissions.start(session, exercise, person)
    with pytest.raises(Refused) as refused:
        submissions.return_to_draft(session, exercise, app, operator, "")
    assert refused.value.key == "has_draft"
    session.delete(other)
    session.flush()
    # A gate holding its dossier with Results in ends it, as withdrawal.
    monkeypatch.setattr(workflow, "withdrawal_closed_by", lambda _e, _a: "Peer review")
    with pytest.raises(Refused) as refused:
        submissions.return_to_draft(session, exercise, app, operator, "")
    assert refused.value.key == "gone_to_gate"
    monkeypatch.undo()
    # A withdrawn one is never reopened.
    submissions.withdraw(session, exercise, app, person, "")
    with pytest.raises(Refused) as refused:
        submissions.return_to_draft(session, exercise, app, operator, "")
    assert refused.value.key == "not_submitted"


def test_the_ticked_rows_are_each_returned_on_their_own(open_form: str) -> None:
    session = db.new_session()
    try:
        a = _submitted(session, open_form, _applicant(session, "a.one@example.edu"))
        b_person = _applicant(session, "b.two@example.edu")
        b = _submitted(session, open_form, b_person)
        exercise = _exercise(session, open_form)
        exercise.dossiers_per_person = 2
        session.flush()  # `start` reads the exercise afresh
        submissions.start(session, exercise, b_person)  # b holds another draft
        session.commit()
        names = [a.public_id, b.public_id, "zzzzzzzzzz"]
    finally:
        session.close()
    client = TestClient(host_with(("applydesk",))[0], follow_redirects=False)
    url = f"/applydesk/operator/exercises/{open_form}/dossiers/redraft"
    reply = client.post(url, json={"applications": names, "reason": ""})
    assert reply.status_code == 200
    got = reply.json()
    assert got["returned"] == [names[0]]
    assert set(got["refused"]) == {names[1], names[2]}
    assert "another draft" in got["refused"][names[1]]
    assert client.post(url, json={"applications": []}).status_code == 400
    page = client.get(f"/applydesk/operator/exercises/{open_form}/dossiers").text
    assert "data-ap-redraft=" in page and "data-ap-redraft-one" in page


def test_an_archived_exercise_returns_none(
    session: Session, open_form: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Cold read: under the exercise's lock, refused whole once archived;
    the gates' closings are worked out once for every row."""
    from datetime import UTC, datetime

    app = _submitted(session, open_form, _applicant(session))
    calls: list[str] = []
    real = workflow.closed_by
    monkeypatch.setattr(workflow, "closed_by", lambda e: calls.append(e) or real(e))
    returned, refused = submissions.return_many(
        session, open_form, [app.public_id, "zzzzzzzzzz"], None, ""
    )
    assert returned == (app.public_id,) and list(refused) == ["zzzzzzzzzz"]
    assert len(calls) == 1
    session.rollback()
    _exercise(session, open_form).archived_at = datetime.now(UTC)
    session.flush()
    with pytest.raises(Refused) as why:
        submissions.return_many(session, open_form, [app.public_id], None, "")
    assert why.value.key == "archived"


def test_the_prompt_warns_once_the_form_stops_taking_submissions(
    open_form: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Codex on #4331: the warning follows the window submissions keep, a
    scheduled close passed included, not only the operator's state."""
    client = TestClient(host_with(("applydesk",))[0], follow_redirects=False)
    page = f"/applydesk/operator/exercises/{open_form}/dossiers"
    flag = " data-ap-form-closed>Return ticked to draft"
    assert flag not in client.get(page).text
    monkeypatch.setattr(submissions, "is_open", lambda *_a, **_k: False)
    assert flag in client.get(page).text
