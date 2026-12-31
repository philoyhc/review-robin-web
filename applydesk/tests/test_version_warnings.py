"""An application submitted again after its gate was sent (segment AD3
rung 3, R4): the warning, naming both versions, on Evaluations, the gate's
page, Dossiers and the dossier's page; *Return to draft*'s stronger
warning; and the earlier versions on the operator's dossier page."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from applydesk import cells, db, stages, submissions, versions, workflow
from applydesk.models import (
    Application,
    ApplicationPhoto,
    ApplicationVersion,
    AuditEvent,
    Dossier,
    Gate,
    GateEntry,
    GateTransfer,
    Person,
)
from applydesk.tests._host import host_with
from applydesk.tests._later_form import later_form
from applydesk.tests._rr import put
from applydesk.tests.test_photo_answer import PHOTO
from applydesk.tests.test_photo_read import _submitted as _with_pictures
from applydesk.tests.test_return_to_draft import _dossier, _submitted
from applydesk.tests.test_submissions import _anyone, _applicant, _exercise, _keys, _valid
from applydesk.tests.test_submissions import open_form as open_form  # the fixture

pytestmark = pytest.mark.usefixtures("applydesk_db")


@pytest.fixture
def session() -> Iterator[Session]:
    s = db.new_session()
    yield s
    s.close()


def _get(path: str) -> str:
    client = TestClient(host_with(("applydesk",))[0], follow_redirects=False)
    reply = client.get(f"/applydesk/operator/exercises/{path}")
    assert reply.status_code == 200, path
    return reply.text


@dataclass
class Sent:
    """An application at a gate that was sent holding its version 1."""

    app: Application
    person: Person
    dossier: str
    gate: str


def _transfer(session: Session, gate: Gate, note: dict[str, Any] | None, **over: Any) -> None:
    made: dict[str, Any] = {
        "gate_id": gate.id,
        "transfer_id": f"t-{len(session.scalars(select(GateTransfer.id)).all())}",
        "kind": "send",
        "session_name": "Review",
        "session_code": "R1",
        "status": "created",
        "made_at": datetime.now(UTC),
        "session_round": gate.rr_round,
        "versions": note,
    }
    session.add(GateTransfer(**{**made, **over}))
    session.commit()


def _gate(session: Session, open_form: str, key: str) -> Gate:
    exercise = _exercise(session, open_form)
    return session.scalars(
        select(Gate).where(Gate.exercise_id == exercise.id, Gate.key == key)
    ).one()


@pytest.fixture
def sent(session: Session, open_form: str) -> Sent:
    person = _applicant(session)
    app = _submitted(session, open_form, person)
    dossier = _dossier(session, app).public_id
    key = next(c.key for c in stages.plan_of(open_form).columns if isinstance(c, stages.Gate))
    cells.save(
        session,
        open_form,
        cells.revision(open_form),
        (cells.Change(app.public_id, key, "Entered", "hand"),),
        None,
        lambda g: False,
        datetime.now(UTC),
    )
    session.commit()
    _transfer(
        session, _gate(session, open_form, key), versions.entered(session, {dossier: app.public_id})
    )
    put(open_form, key, "opened", 0.0)
    return Sent(app, person, dossier, key)


def _again(session: Session, open_form: str, sent: Sent, title: str = "Herb garden, two") -> None:
    exercise = _exercise(session, open_form)
    submissions.return_to_draft(session, exercise, sent.app, None, "")
    session.commit()
    assert versions.newer(open_form) == {}  # none while it is a draft
    keys = _keys(session, sent.app)
    answers = {**_valid(keys), keys["Project title"].key: title}
    app, person = sent.app, sent.person
    assert submissions.submit(session, exercise, app, person, answers, app.revision, _anyone) == {}
    session.commit()


def test_submitted_again_is_said_on_every_page(
    session: Session, open_form: str, sent: Sent
) -> None:
    pages = ("evaluations", f"evaluations/{sent.gate}", "dossiers", f"dossiers/{sent.dossier}")
    assert versions.newer(open_form) == {}
    assert all("data-newer" not in _get(f"{open_form}/{page}") for page in pages)
    _again(session, open_form, sent)
    found = versions.newer(open_form)[sent.gate][sent.dossier]
    assert (found.sent, found.now, found.again) == (1, 2, True)
    assert found.said.startswith("Submitted again on ")
    assert found.said.endswith("after this gate was sent (version 1 sent, version 2 now)")
    got = {page: _get(f"{open_form}/{page}") for page in pages}
    assert "Submitted again since it was sent: 1 dossier<" in got["evaluations"]
    for page in pages[1:]:
        assert found.said in got[page], page


def test_a_send_after_it_clears_the_warning(session: Session, open_form: str, sent: Sent) -> None:
    """Only the latest received send of the gate's current session counts."""
    _again(session, open_form, sent)
    gate = _gate(session, open_form, sent.gate)
    note = versions.entered(session, {sent.dossier: sent.app.public_id})
    _transfer(session, gate, note, kind="resend", status="pending")
    assert versions.newer(open_form)  # not received
    _transfer(session, gate, note, kind="resend", status="updated")
    assert versions.newer(open_form) == {}


def test_no_note_and_an_earlier_session_give_no_warning(
    session: Session, open_form: str, sent: Sent
) -> None:
    _again(session, open_form, sent)
    gate = _gate(session, open_form, sent.gate)
    gate.rr_round += 1  # a detached gate's new session (AD6D)
    session.commit()
    assert versions.newer(open_form) == {}
    _transfer(session, gate, None)  # sent before versions were kept
    assert versions.newer(open_form) == {}


def _entry(session: Session, sent: Sent) -> str:
    """The dossier's entry at the gate: Entered, Not entered, or "" undecided."""
    session.expire_all()
    entered = session.scalar(
        select(GateEntry.entered)
        .join(Gate, Gate.id == GateEntry.gate_id)
        .join(Dossier, Dossier.id == GateEntry.dossier_id)
        .where(Dossier.public_id == sent.dossier, Gate.key == sent.gate)
    )
    return "" if entered is None else "Entered" if entered else "Not entered"


def _undecided(session: Session) -> list[int]:
    """What each `application.submitted` says went back to undecided."""
    events = session.scalars(
        select(AuditEvent)
        .where(AuditEvent.event_type == "application.submitted")
        .order_by(AuditEvent.id)
    )
    return [(e.detail or {})["context"]["undecided"] for e in events]


@pytest.mark.parametrize("state", ["", "set_up"])
@pytest.mark.parametrize("entered", ["Entered", "Not entered"])
def test_submitted_again_is_undecided_at_a_gate_not_sent(
    session: Session, open_form: str, sent: Sent, state: str, entered: str
) -> None:
    """The author, 2026-12-31: the operator decides on the new version."""
    gate = _gate(session, open_form, sent.gate)
    gate.rr_state = state
    row = session.scalars(select(GateEntry).where(GateEntry.gate_id == gate.id)).one()
    row.entered = entered == "Entered"
    session.commit()
    assert _entry(session, sent) == entered
    _again(session, open_form, sent)
    assert _entry(session, sent) == ""
    assert _undecided(session) == [0, 0]  # it went at the return
    returned = session.scalars(
        select(AuditEvent).where(AuditEvent.event_type == "application.returned_to_draft")
    ).one()
    assert (returned.detail or {})["context"] == {"undecided": 1}


@pytest.mark.parametrize(("minutes", "left"), [(1, "Entered"), (20, "")])
def test_a_send_waiting_for_its_answer_counts_as_sent(
    session: Session, open_form: str, sent: Sent, minutes: int, left: str
) -> None:
    """Its rosters are out (cold read), until it has waited too long."""
    gate = _gate(session, open_form, sent.gate)
    gate.rr_state = "set_up"
    transfer = session.scalars(select(GateTransfer)).one()
    transfer.status = "pending"
    transfer.made_at = datetime.now(UTC) - timedelta(minutes=minutes)
    session.commit()
    _again(session, open_form, sent)
    assert _entry(session, sent) == left


def test_a_send_that_fails_leaves_the_entry_to_the_next_submit(
    session: Session, open_form: str, sent: Sent
) -> None:
    """Kept at the return, its send waiting; gone at the submit, once the
    send was refused and the gate is not sent after all."""
    exercise = _exercise(session, open_form)
    _gate(session, open_form, sent.gate).rr_state = "set_up"
    transfer = session.scalars(select(GateTransfer)).one()
    transfer.status = "pending"
    session.commit()
    submissions.return_to_draft(session, exercise, sent.app, None, "")
    transfer.status = "refused"
    session.commit()
    assert _entry(session, sent) == "Entered"
    app = sent.app
    answers = _valid(_keys(session, app))
    assert (
        submissions.submit(session, exercise, app, sent.person, answers, app.revision, _anyone)
        == {}
    )
    session.commit()
    assert _entry(session, sent) == ""
    assert _undecided(session) == [0, 1]


@pytest.mark.parametrize("decided", [True, False])
def test_a_dossiers_page_opened_before_is_refused(
    session: Session, open_form: str, sent: Sent, decided: bool
) -> None:
    """Else its *Lock* could enter a version no one had looked at (cold
    read), its dossier undecided before or not (Codex on #4561)."""
    gate = _gate(session, open_form, sent.gate)
    gate.rr_state = ""
    if not decided:
        session.delete(session.scalars(select(GateEntry).where(GateEntry.gate_id == gate.id)).one())
    session.commit()
    opened = cells.revision(open_form)
    _again(session, open_form, sent)
    with pytest.raises(cells.Refused, match="saved since this page opened"):
        cells.save(
            session,
            open_form,
            opened,
            (cells.Change(sent.app.public_id, sent.gate, "Entered", "hand"),),
            None,
            lambda g: False,
            datetime.now(UTC),
        )


@pytest.mark.parametrize("state", workflow.SENT)
def test_submitted_again_keeps_its_entry_at_a_sent_gate(
    session: Session, open_form: str, sent: Sent, state: str
) -> None:
    """Clearing it would hold up a gate under review (AD3, R4)."""
    _gate(session, open_form, sent.gate).rr_state = state
    session.commit()
    exercise = _exercise(session, open_form)
    if state == "results_in":  # no form stays open past results
        assert workflow.concluded_after_form(open_form)
        assert submissions._undecide(session, exercise, sent.app) == 0
    else:
        _again(session, open_form, sent)
    assert _entry(session, sent) == "Entered"


def test_another_application_for_the_dossier_is_said_so(session: Session) -> None:
    """Segment AD4F: a Create dossiers dossier whose noted application was
    withdrawn, and another submitted; their numbers do not compare."""
    public_id = later_form([("new.applicant@example.edu", "One", "Physics", "")])
    exercise = _exercise(session, public_id)
    dossier = session.scalars(select(Dossier).where(Dossier.exercise_id == exercise.id)).one()
    person = _applicant(session)
    now = datetime.now(UTC)
    apps: list[Application] = []
    for n, state in enumerate(("withdrawn", "submitted")):
        app = Application(
            public_id=f"zzzzzzzzz{n + 2}",
            exercise_id=exercise.id,
            person_id=person.id,
            name="New Applicant",
            title="",
            state=state,
            started_at=now,
            submitted_at=now,
            dossier_id=dossier.id,
        )
        session.add(app)
        session.flush()
        session.add(
            ApplicationVersion(
                application_id=app.id, number=1, answers={}, pictures={}, submitted_at=now
            )
        )
        apps.append(app)
    gate = Gate(exercise_id=exercise.id, key="g9", label="Review", position=0)
    gate.stage_id = _any_stage(session, exercise.id)
    session.add(gate)
    session.flush()
    _transfer(session, gate, {dossier.public_id: {"application": apps[0].public_id, "version": 1}})
    found = versions.newer(public_id)["g9"][dossier.public_id]
    assert not found.again and found.numbers == ""
    assert found.said.startswith("A new application was submitted on ")
    # What the gate was sent can still be read, under the current answers.
    url = f"{public_id}/dossiers/{dossier.public_id}"
    earlier = _get(url).split('data-od-card="earlier"', 1)[1]
    assert earlier.count("data-od-version=") == 1 and apps[0].public_id in earlier
    # With no answers on the page, every version is listed.
    apps[1].state = "withdrawn"
    session.commit()
    assert _get(url).count("data-od-version=") == 2


def _any_stage(session: Session, exercise_id: int) -> int:
    from applydesk.models import Stage

    return session.scalars(select(Stage.id).where(Stage.exercise_id == exercise_id)).first() or 0


def test_return_to_draft_warns_at_a_sent_gate(session: Session, open_form: str, sent: Sent) -> None:
    label = workflow.sent_with(open_form)
    assert list(label) == [sent.app.public_id]
    page = _get(f"{open_form}/dossiers")
    assert page.count("data-sent-gate=") == 1
    put(open_form, sent.gate, "")
    assert workflow.sent_with(open_form) == {}


def test_the_dossier_page_shows_earlier_versions(
    session: Session, open_form: str, sent: Sent
) -> None:
    page = f"{open_form}/dossiers/{sent.dossier}"
    assert 'data-od-card="earlier"' not in _get(page)
    _again(session, open_form, sent)
    earlier = _get(page).split('data-od-card="earlier"', 1)[1]
    assert 'data-od-version="1"' in earlier and 'data-od-version="2"' not in earlier
    assert "<dd>Herb garden</dd>" in earlier and "Herb garden, two" not in earlier
    # Its operators' alone: the page evaluators open shows none.
    client = TestClient(host_with(("applydesk",))[0], follow_redirects=False)
    me = client.get(f"/applydesk/me/exercises/{open_form}/dossiers/{sent.dossier}")
    assert me.status_code == 200 and "Earlier versions" not in me.text


@pytest.mark.parametrize(
    ("change", "said"),
    [("none", ""), ("replaced", "Picture since replaced"), ("removed", "Picture since removed")],
)
def test_an_earlier_versions_picture(
    session: Session, open_form: str, change: str, said: str
) -> None:
    """Shown while the application holds the same one, else said to be gone."""
    client, app_id, dossier_id = _with_pictures(open_form)
    app = session.scalars(select(Application).where(Application.public_id == app_id)).one()
    versions.keep(session, app)  # a second submit
    photo = session.scalars(
        select(ApplicationPhoto).where(
            ApplicationPhoto.application_id == app.id, ApplicationPhoto.question_key == PHOTO
        )
    ).one()
    if change == "replaced":
        photo.sha256 = "0" * 64
    elif change == "removed":
        session.delete(photo)
    session.commit()
    base = f"/applydesk/operator/exercises/{open_form}/dossiers/{dossier_id}"
    earlier = client.get(base).text.split('data-od-card="earlier"', 1)[1]
    assert (f'src="{base}/photos/{PHOTO}.jpg"' in earlier) == (change == "none")
    assert said in earlier
