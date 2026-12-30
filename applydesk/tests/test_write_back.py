"""A submit written back to its Create dossiers dossier (segment AD4F rung
4, `picking.write_back`): the *Pre-fill, editable* answers over their
fields under the fields' rules, a *Show only* question drawn live and
never answered, and a removed dossier refused."""

from __future__ import annotations

import html
import re
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from applydesk import candidates, db, form_store, submissions
from applydesk.models import (
    Application,
    AuditEvent,
    Candidate,
    Dossier,
    DossierField,
    Exercise,
    Person,
)
from applydesk.tests._host import host_with
from applydesk.tests._later_form import later_form

pytestmark = pytest.mark.usefixtures("applydesk_db")

ME = "admin@example.edu"  # the tests' fake account (`conftest`)


@pytest.fixture
def session() -> Iterator[Session]:
    s = db.new_session()
    yield s
    s.close()


@pytest.fixture
def exercise(session: Session) -> Exercise:
    public_id = later_form([(ME, "Mine", "Physics", "Seen before"), (ME, "Other", "", "")])
    return session.scalars(select(Exercise).where(Exercise.public_id == public_id)).one()


@pytest.fixture
def me(session: Session, exercise: Exercise) -> Person:
    found = candidates.on_record(session, ME)
    assert found is not None
    return found


def _entry(session: Session, title: str = "Mine") -> Candidate:
    session.expire_all()
    return session.scalars(select(Candidate).where(Candidate.title == title)).one()


def _draft(session: Session, exercise: Exercise, me: Person, title: str = "Mine") -> Application:
    wanted = session.scalars(
        select(Dossier.public_id)
        .join(Candidate, Candidate.id == Dossier.candidate_id)
        .where(Candidate.title == title)
    ).one()
    made = submissions.start(session, exercise, me, wanted)
    session.commit()
    return made


def _keys(session: Session, app: Application) -> dict[str, str]:
    return {c.label: c.key for c in submissions.cards(session, app)}


def _submit(
    session: Session, exercise: Exercise, app: Application, me: Person, **sent: str
) -> dict[str, str]:
    keys = _keys(session, app)
    answers = {keys[k]: v for k, v in sent.items()}
    found = submissions.submit(
        session, exercise, app, me, answers, app.revision, lambda _p, _a: True
    )
    session.commit()
    return found


def _written(session: Session) -> list[dict[str, object]]:
    return [
        dict(e.detail or {})
        for e in session.scalars(
            select(AuditEvent)
            .where(AuditEvent.event_type == "candidate.fields_written")
            .order_by(AuditEvent.id)
        )
    ]


def test_a_submit_writes_its_answers_over_the_fields(
    session: Session, exercise: Exercise, me: Person
) -> None:
    app = _draft(session, exercise, me)
    keys = _keys(session, app)
    # Saved, not yet the applicant's answer: the dossier is untouched.
    submissions.save(session, exercise, app, me, {keys["Department"]: "Chemistry"}, app.revision)
    session.commit()
    assert _entry(session).fields == {"d1": "Physics", "d2": "Seen before"}
    assert _submit(session, exercise, app, me, Department="Chemistry", Note="x", Plain="p") == {}
    # What is shown only is neither answered nor written.
    assert app.answers == {keys["Department"]: "Chemistry", keys["Plain"]: "p"}
    entry = _entry(session)
    assert entry.fields == {"d1": "Chemistry", "d2": "Seen before"}
    (event,) = _written(session)
    assert event["counts"] == {"changed": 1} and event["context"] == {"fields": "d1"}
    assert event["refs"] == {"application_id": app.id, "candidate_id": entry.id}
    # Returned and submitted unchanged, it writes nothing more.
    submissions.return_to_draft(session, exercise, app, None, "")
    session.commit()
    assert _submit(session, exercise, app, me, Department="Chemistry") == {}
    assert len(_written(session)) == 1


def test_an_answer_the_field_refuses_keeps_the_draft(
    session: Session, exercise: Exercise, me: Person
) -> None:
    app = _draft(session, exercise, me)
    session.execute(update(DossierField).where(DossierField.key == "d1").values(options="Physics"))
    session.commit()
    found = _submit(session, exercise, app, me, Department="Chemistry")
    assert found == {_keys(session, app)["Department"]: "Choose from the options given."}
    assert app.state == "draft" and _entry(session).fields == {
        "d1": "Physics",
        "d2": "Seen before",
    }
    assert not _written(session)


def test_a_removed_dossier_s_application_is_not_taken(
    session: Session, exercise: Exercise, me: Person
) -> None:
    app = _draft(session, exercise, me)
    public_id, app_id = exercise.public_id, app.public_id
    candidates.remove(session, public_id, _entry(session).id, None)
    session.commit()
    client = TestClient(host_with(("applydesk",))[0], follow_redirects=False)
    where = f"/applydesk/me/exercises/{public_id}/applications/{app_id}"
    page = client.get(where).text
    assert "data-ap-removed" in page and "so it cannot be submitted" in page
    key = _keys(session, app)["Department"]
    sent = {"revision": "0", "action": "submit", key: "Chemistry"}
    session.commit()  # its read ends, so SQLite takes the post's write
    refused = client.post(where, data=sent)
    assert refused.status_code == 409
    assert submissions.REMOVED in html.unescape(refused.text)
    session.expire_all()
    assert app.state == "draft" and app.answers == {key: "Chemistry"}  # kept


def test_a_submitted_one_reads_dossier_removed(
    session: Session, exercise: Exercise, me: Person
) -> None:
    app = _draft(session, exercise, me)
    assert _submit(session, exercise, app, me, Department="Physics") == {}
    client = TestClient(host_with(("applydesk",))[0])
    where = f"/applydesk/me/exercises/{exercise.public_id}/applications/{app.public_id}"
    assert "data-ap-removed" not in client.get(where).text
    candidates.remove(session, exercise.public_id, _entry(session).id, None)
    session.commit()
    page = client.get(where).text
    assert "Dossier removed." in page and "cannot be submitted" not in page


def test_what_is_shown_only_is_drawn_as_it_is_now(
    session: Session, exercise: Exercise, me: Person
) -> None:
    app = _draft(session, exercise, me)
    keys = _keys(session, app)
    client = TestClient(host_with(("applydesk",))[0])
    where = f"/applydesk/me/exercises/{exercise.public_id}/applications/{app.public_id}"
    page = client.get(where).text
    shown = re.search(rf'data-ap-shown="{keys["Note"]}".*?Seen before', page, re.S)
    assert shown is not None and f'name="{keys["Note"]}"' not in page
    entry = _entry(session)
    # A later upload: what is shown follows, the applicant's own answer not.
    entry.fields = {"d1": "Chemistry", "d2": "<b>New</b>"}
    session.commit()
    page = client.get(where).text
    assert "&lt;b&gt;New&lt;/b&gt;" in page and "Seen before" not in page
    assert re.search(r'value="Physics" checked', page) is not None


def _published(session: Session, exercise: Exercise, **department: object) -> None:
    """The form published again with *Department* changed."""
    version = form_store.current_version(session, exercise)
    assert version is not None
    from applydesk.models import FormVersion

    frozen = dict(version.frozen)
    cards = [dict(c) for c in frozen["cards"]]
    for card in cards:
        if card["label"] == "Department":
            card.update(department)
    session.add(
        FormVersion(
            exercise_id=exercise.id,
            number=version.number + 1,
            form_revision=version.form_revision,
            frozen={**frozen, "cards": cards},
        )
    )
    session.commit()


def test_a_blank_answer_clears_the_field(session: Session, exercise: Exercise, me: Person) -> None:
    _published(session, exercise, required=False)
    app = _draft(session, exercise, me)
    assert _submit(session, exercise, app, me) == {}
    assert _entry(session).fields == {"d2": "Seen before"}


def test_a_question_linked_since_is_filled_before_it_can_clear(
    session: Session, exercise: Exercise, me: Person
) -> None:
    """A draft on a version whose *Department* drew on nothing, submitted
    once it does: the field's value is taken, never cleared unseen."""
    _published(session, exercise, required=False, prefill="", prefill_mode="")
    app = _draft(session, exercise, me)
    assert app.answers == {}
    _published(session, exercise, required=False, prefill="d1", prefill_mode="edit")
    assert _submit(session, exercise, app, me) == {}
    assert app.answers == {_keys(session, app)["Department"]: "Physics"}
    assert _entry(session).fields == {"d1": "Physics", "d2": "Seen before"}


def test_a_draft_whose_only_dossier_was_removed_keeps_its_answers(
    session: Session, exercise: Exercise, me: Person
) -> None:
    """With no entry left the person is no longer admitted, yet the draft
    still saves and its submit says why it is not taken."""
    app = _draft(session, exercise, me)
    public_id = exercise.public_id
    for title in ("Mine", "Other"):
        candidates.remove(session, public_id, _entry(session, title).id, None)
    session.commit()
    key = _keys(session, app)["Department"]
    session.commit()
    client = TestClient(host_with(("applydesk",))[0], follow_redirects=False)
    where = f"/applydesk/me/exercises/{public_id}/applications/{app.public_id}"
    assert f'name="{key}"' in client.get(where).text
    refused = client.post(where, data={"revision": "0", "action": "submit", key: "Chemistry"})
    assert refused.status_code == 409
    assert submissions.REMOVED in html.unescape(refused.text)
    session.expire_all()
    assert app.state == "draft" and app.answers == {key: "Chemistry"}


def test_one_pick_kept_as_a_list_is_drawn_and_two_are_not_cleared(
    session: Session, exercise: Exercise, me: Person
) -> None:
    """A field uploaded as choose any, then made choose one."""
    _published(session, exercise, required=False)
    _entry(session).fields = {"d1": ["Physics"]}
    _entry(session, "Other").fields = {"d1": ["Physics", "Chemistry"]}
    session.commit()
    one = _draft(session, exercise, me)
    assert one.answers == {_keys(session, one)["Department"]: "Physics"}
    two = _draft(session, exercise, me, "Other")
    assert two.answers == {}
    assert _submit(session, exercise, two, me) == {}
    assert _entry(session, "Other").fields == {"d1": ["Physics", "Chemistry"]}


def test_a_link_that_did_not_fit_is_filled_once_it_does(
    session: Session, exercise: Exercise, me: Person
) -> None:
    _published(session, exercise, required=False, options="Physics")
    app = _draft(session, exercise, me)
    assert app.answers == {}
    field = session.scalars(select(DossierField).where(DossierField.key == "d1")).one()
    _published(session, exercise, required=False, options=field.options)
    assert _submit(session, exercise, app, me) == {}
    assert _entry(session).fields == {"d1": "Physics", "d2": "Seen before"}


def test_with_no_draft_and_no_dossier_free_there_is_nothing_to_work_on(
    session: Session, exercise: Exercise, me: Person
) -> None:
    for title in ("Mine", "Other"):
        app = _draft(session, exercise, me, title)
        assert submissions.workable(exercise.public_id, me.id)
        assert _submit(session, exercise, app, me, Department="Physics") == {}
    assert submissions.start_refusal(exercise.public_id, me.id) == "none_free"
    assert not submissions.workable(exercise.public_id, me.id)


def test_a_draft_from_before_the_link_is_still_worked_on(
    session: Session, exercise: Exercise, me: Person
) -> None:
    """Started before segment AD4F, it names no dossier; every dossier
    taken since, its form is still drawn and saved."""
    old = _draft(session, exercise, me)
    old.dossier_id = None
    session.commit()
    for title in ("Mine", "Other"):
        app = _draft(session, exercise, me, title)
        assert _submit(session, exercise, app, me, Department="Physics") == {}
    assert submissions.start_refusal(exercise.public_id, me.id) == "none_free"
    key = _keys(session, old)["Department"]
    session.commit()
    client = TestClient(host_with(("applydesk",))[0], follow_redirects=False)
    where = f"/applydesk/me/exercises/{exercise.public_id}/applications/{old.public_id}"
    assert f'name="{key}"' in client.get(where).text
    sent = {"revision": str(old.revision), "action": "save", key: "Chemistry"}
    session.commit()
    assert client.post(where, data=sent).status_code == 303
