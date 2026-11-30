"""*Withdraw* (segment AD4D rung 4; rulings 45 and 49): an applicant takes
back a submitted application until a gate holding its dossier has *Results
in*, whatever the form's window; the reason is optional; the move is
audited; the dossier is kept and the place freed (G4)."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from applydesk import db, submissions, workflow
from applydesk.models import Application, AuditEvent, Dossier, Person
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
    found = submissions.submit(
        session, exercise, draft, person, _valid(_keys(session, draft)), 0, _anyone
    )
    assert found == {}
    session.commit()
    return draft


def test_a_submitted_application_is_withdrawn_and_frees_its_place(
    session: Session, open_form: str
) -> None:
    exercise = _exercise(session, open_form)
    exercise.dossiers_per_person = 1
    person = _applicant(session)
    app = _submitted(session, open_form, person)
    assert submissions.start_refusal(open_form, person.id) == "at_most"
    submissions.withdraw(session, exercise, app, person, "  Moved   abroad \n" + "x" * 600)
    session.commit()
    assert app.state == "withdrawn" and app.withdrawn_at is not None
    assert app.withdraw_reason.startswith("Moved abroad x") and len(app.withdraw_reason) == 500
    event = session.scalar(
        select(AuditEvent).where(AuditEvent.event_type == "application.withdrawn")
    )
    assert event is not None and (event.detail or {})["refs"] == {"application_id": app.id}
    assert (event.detail or {})["reason"] == app.withdraw_reason
    # Its dossier is kept; its place is free.
    assert session.scalar(select(Dossier).where(Dossier.application_id == app.id)) is not None
    assert submissions.held(session, exercise, person) == 0
    assert submissions.start_refusal(open_form, person.id) == ""


def test_only_a_submitted_application_of_one_s_own_is_withdrawn(
    session: Session, open_form: str
) -> None:
    exercise = _exercise(session, open_form)
    person = _applicant(session)
    draft = submissions.start(session, exercise, person)
    with pytest.raises(Refused) as refused:
        submissions.withdraw(session, exercise, draft, person, "")
    assert refused.value.key == "not_submitted"
    app = _submitted(session, open_form, person)
    other = _applicant(session, "someone.else@example.edu")
    with pytest.raises(Refused) as refused:
        submissions.withdraw(session, exercise, app, other, "")
    assert refused.value.key == "not_yours"
    submissions.withdraw(session, exercise, app, person, "")
    with pytest.raises(Refused) as refused:
        submissions.withdraw(session, exercise, app, person, "")
    assert refused.value.key == "not_submitted" and "already withdrawn" in str(refused.value)


def test_a_gate_with_results_in_ends_withdrawal(
    session: Session, open_form: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    exercise = _exercise(session, open_form)
    person = _applicant(session)
    app = _submitted(session, open_form, person)
    monkeypatch.setattr(workflow, "withdrawal_closed_by", lambda _e, _a: "Peer review")
    with pytest.raises(Refused) as refused:
        submissions.withdraw(session, exercise, app, person, "")
    assert refused.value.key == "gone_to_gate" and "Peer review" in str(refused.value)
    assert app.state == "submitted"


def test_withdrawal_does_not_wait_on_the_form_s_window(
    session: Session, open_form: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    exercise = _exercise(session, open_form)
    person = _applicant(session)
    app = _submitted(session, open_form, person)
    monkeypatch.setattr(submissions, "is_open", lambda *_a, **_k: False)
    submissions.withdraw(session, exercise, app, person, "")
    assert app.state == "withdrawn"


def test_the_page_withdraws_and_says_so(open_form: str) -> None:
    client = TestClient(host_with(("applydesk",))[0], follow_redirects=False)
    base = f"/applydesk/me/exercises/{open_form}"
    assert client.post(f"{base}/applications").status_code == 303
    session = db.new_session()
    try:
        draft = session.scalars(
            select(Application)
            .where(Application.state == "draft")
            .order_by(Application.id.desc())
            .limit(1)
        ).one()
        asked = _keys(session, draft)
        draft_id = draft.public_id
    finally:
        session.close()
    page = f"{base}/applications/{draft_id}"
    form = {"revision": "0", "action": "submit"} | {
        k: v for k, v in _valid(asked).items() if isinstance(v, str)
    }
    assert client.post(page, data=form).status_code == 303
    shown = client.get(page).text
    assert '<summary class="btn btn-alert">Withdraw</summary>' in shown
    reply = client.post(f"{page}/withdraw", data={"reason": "Changed my mind"})
    assert reply.status_code == 303 and reply.headers["location"].endswith("?said=withdrawn")
    shown = client.get(reply.headers["location"]).text
    assert "Withdrawn." in shown and "You withdrew this application." in shown
    assert ">Withdraw</summary>" not in shown
    # Sent again from a stale page: refused, said, nothing changed.
    again = client.post(f"{page}/withdraw", data={"reason": ""})
    assert again.status_code == 409 and "already withdrawn" in again.text


def test_the_route_is_the_applicant_s_own_and_same_site(
    open_form: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Cold read: someone else's application and a cross-site post are
    refused, and an exercise off /me (archived) is read-only."""
    from applydesk import participant

    session = db.new_session()
    try:
        app = _submitted(session, open_form, _applicant(session, "other.person@example.edu"))
        name = app.public_id
    finally:
        session.close()
    client = TestClient(host_with(("applydesk",))[0], follow_redirects=False)
    url = f"/applydesk/me/exercises/{open_form}/applications/{name}/withdraw"
    assert client.post(url, data={}).status_code == 404  # not the signed-in person's
    cross = client.post(url, data={}, headers={"sec-fetch-site": "cross-site"})
    assert cross.status_code == 403
    monkeypatch.setattr(participant, "owns", lambda _p, _a: True)
    monkeypatch.setattr(participant, "on_me", lambda _e, _a: False)
    assert client.post(url, data={}).status_code == 404
