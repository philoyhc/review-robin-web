"""*Invite evaluators* and *Remind those not done* (segment AD7B, rung 5;
`gate_mail`): whom each goes to, once, and what it says as it is written."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from applydesk import db, mail_clock, messages, stages, workflow
from applydesk.models import Exercise, Gate, GateProgress, Message, Pair, Person, RosterEntry
from applydesk.tests._host import host_with
from cordware.app_mail import FakeAppMailer

pytestmark = pytest.mark.usefixtures("applydesk_db")

MODEL = "wa9juxbc2t"
URL = f"/applydesk/operator/exercises/{MODEL}"
BASE = "https://desk.example.edu/applydesk"


@pytest.fixture(autouse=True)
def _no_pace(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(messages, "A_MINUTE", 1000)


@pytest.fixture
def session() -> Iterator[Session]:
    got = db.new_session()
    yield got
    got.close()


@pytest.fixture
def client() -> TestClient:
    return TestClient(host_with(("applydesk",))[0])


def _gate(session: Session, state: str) -> tuple[str, list[int]]:
    """A gate with several people paired, its session ``state``, nobody
    done; its key and who is paired."""
    gate = session.scalars(
        select(Gate)
        .join(Exercise, Exercise.id == Gate.exercise_id)
        .join(Pair, Pair.gate_id == Gate.id)
        .where(Exercise.public_id == MODEL)
        .order_by(Gate.id)
    ).first()
    assert gate is not None
    gate.rr_state = state
    for p in session.scalars(select(GateProgress).where(GateProgress.gate_id == gate.id)):
        p.done = 0
    who = sorted(set(session.scalars(select(Pair.person_id).where(Pair.gate_id == gate.id))))
    session.commit()
    assert len(who) > 2
    return gate.key, who


def _ask(client: TestClient, key: str, kind: str, mark: int | None = None) -> Any:
    return client.post(f"{URL}/evaluations/{key}/mail", json={"kind": kind, "mark": mark})


def _rows(session: Session) -> list[Message]:
    session.rollback()
    found = list(session.scalars(select(Message).order_by(Message.id)))
    session.expunge_all()
    session.rollback()
    return found


def _pass(session: Session) -> FakeAppMailer:
    mailer = FakeAppMailer()
    mail_clock.run_pass(session, lambda: mailer, BASE)
    return mailer


def _done(session: Session, key: str, person_id: int) -> None:
    """Everything of the person's at the gate reported done."""
    gate = session.scalars(
        select(Gate)
        .join(Exercise, Exercise.id == Gate.exercise_id)
        .where(Exercise.public_id == MODEL, Gate.key == key)
    ).one()
    row = session.scalars(
        select(GateProgress).where(
            GateProgress.gate_id == gate.id, GateProgress.person_id == person_id
        )
    ).one()
    row.done = row.pairs = 10_000
    session.commit()


def test_an_invitation_goes_once_to_each_person_paired(
    client: TestClient, session: Session
) -> None:
    key, who = _gate(session, "sent")
    shown = _ask(client, key, "gate-invite").json()
    assert len(shown["names"]) == len(who) and "/reviewrobin/me" in shown["body"]
    assert _rows(session) == []  # shown, not sent
    reply = _ask(client, key, "gate-invite", shown["mark"])
    assert reply.status_code == 200 and f"{len(who)} evaluators" in reply.json()["line"]
    assert sorted(m.person_id for m in _rows(session)) == who
    # Pressed again on the same page, and on one opened since.
    assert "someone else" in _ask(client, key, "gate-invite", shown["mark"]).json()["error"]
    again = _ask(client, key, "gate-invite")
    assert again.status_code == 409 and "has been invited" in again.json()["error"]
    (one, *_) = _pass(session).sent
    assert "https://desk.example.edu/reviewrobin/me" in one.body
    assert "You are asked to review" in one.body and "$" not in one.subject + one.body


def test_an_evaluator_never_signed_in_is_called_as_panels_names_them(
    client: TestClient, session: Session
) -> None:
    key, who = _gate(session, "sent")
    exercise = session.scalars(select(Exercise).where(Exercise.public_id == MODEL)).one()
    found = session.get_one(Person, who[0])
    found.display_name = found.display_name_key = None
    session.execute(delete(RosterEntry).where(RosterEntry.person_id == found.id))
    typed = RosterEntry(exercise_id=exercise.id, person_id=found.id, name="Jörg Weiß", position=900)
    session.add(typed)
    session.commit()
    shown = _ask(client, key, "gate-invite").json()
    assert "Jörg Weiß" in shown["names"]
    assert not [n for n in shown["names"] if "@" in n]  # as the gate's page names them
    _ask(client, key, "gate-invite", shown["mark"])
    assert [m.body for m in _pass(session).sent if m.body.startswith("Dear Jörg Weiß,")]
    page = client.get(f"{URL}/messages", params={"q": "JÖRG WEISS"}).text
    assert page.count("<tr data-ms-row") == 1 and ">Jörg Weiß<" in page
    other = next(n for n in shown["names"] if n != "Jörg Weiß")  # not on the Panels table
    page = client.get(f"{URL}/messages", params={"q": other}).text
    assert page.count("<tr data-ms-row") == 1 and f">{other}<" in page


def test_someone_paired_since_is_invited_by_pressing_again(
    client: TestClient, session: Session
) -> None:
    key, who = _gate(session, "sent")
    _ask(client, key, "gate-invite", 0)
    mine = session.scalars(select(Message).where(Message.person_id == who[0])).one()
    session.delete(mine)  # as if not paired at the time
    session.commit()
    shown = _ask(client, key, "gate-invite").json()
    assert len(shown["names"]) == 1
    assert _ask(client, key, "gate-invite", shown["mark"]).status_code == 200
    assert sorted(m.person_id for m in _rows(session)) == who


def test_one_canceled_before_it_went_is_invited_again(client: TestClient, session: Session) -> None:
    """Unpaired while theirs waited, then paired again (the spec pass)."""
    key, who = _gate(session, "sent")
    _ask(client, key, "gate-invite", 0)
    mine = session.scalars(select(Message).where(Message.person_id == who[0])).one()
    mine.state, mine.why = "canceled", "gate"
    session.commit()
    shown = _ask(client, key, "gate-invite").json()
    assert len(shown["names"]) == 1
    assert _ask(client, key, "gate-invite", shown["mark"]).status_code == 200
    session.expire_all()  # the route wrote it in a session of its own
    assert {(m.state, m.why) for m in _rows(session)} == {("waiting", "")}
    assert "has been invited" in _ask(client, key, "gate-invite").json()["error"]


def test_a_new_session_invites_everyone_again(client: TestClient, session: Session) -> None:
    key, who = _gate(session, "sent")
    _ask(client, key, "gate-invite", 0)
    gate = session.scalars(select(Gate).where(Gate.key == key, Gate.rr_state == "sent")).first()
    assert gate is not None
    gate.rr_round += 1
    session.commit()
    assert len(_ask(client, key, "gate-invite").json()["names"]) == len(who)
    assert _pass(session).sent == []  # those of the old session are canceled
    assert {(m.state, m.why) for m in _rows(session)} == {("canceled", "gate")}


def test_a_reminder_goes_to_those_not_done_as_it_is_written(
    client: TestClient, session: Session
) -> None:
    key, who = _gate(session, "sent")
    assert "not open" in _ask(client, key, "gate-remind").json()["error"]
    key, who = _gate(session, "opened")
    _done(session, key, who[0])
    shown = _ask(client, key, "gate-remind").json()
    assert len(shown["names"]) == len(who) - 1 and "still to finish" in shown["body"]
    assert _ask(client, key, "gate-remind", shown["mark"]).status_code == 200
    waiting = _ask(client, key, "gate-remind")
    assert waiting.status_code == 409 and "waiting to go" in waiting.json()["error"]
    _done(session, key, who[1])  # finished before it was written
    assert len(_pass(session).sent) == len(who) - 2
    # Once gone, it may be sent again.
    assert len(_ask(client, key, "gate-remind").json()["names"]) == len(who) - 2


@pytest.mark.parametrize("state", ["", "closed", "detached", "results_in"])
def test_a_gate_with_no_session_to_work_in_emails_nobody(
    client: TestClient, session: Session, state: str
) -> None:
    key, _ = _gate(session, state)
    for kind in ("gate-invite", "gate-remind"):
        assert _ask(client, key, kind, 0).status_code == 409
    assert _rows(session) == []


def test_each_gate_has_its_own_two_templates(client: TestClient, session: Session) -> None:
    key, who = _gate(session, "sent")
    gates = [c for c in stages.plan_of(MODEL).columns if isinstance(c, stages.Gate)]
    mine = [e for e in workflow.usual_emails(MODEL) if e.kind in workflow.GATE_MAIL]
    assert len(mine) == 2 * len(gates) and all(e.ok and e.usual for e in mine)
    email = next(e for e in mine if e.item == f"gate-invite-{key}")
    page = client.get(f"{URL}/emails").text
    assert all(e.name.replace("&", "&amp;") in page for e in mine)
    sent = {
        "item": email.item,
        "audience": email.audience,
        "name": email.name,
        "subject": "Come and review",
        "body": "$gate_name: $dossiers",
        "version": 0,
        "revision": workflow.process_revision(MODEL),
    }
    assert client.post(f"{URL}/emails", json=sent).status_code == 200
    named = {**sent, "version": 1, "body": "$applicant_name"}
    assert "$applicant_name" in client.post(f"{URL}/emails", json=named).json()["error"]
    assert _ask(client, key, "gate-invite").json()["subject"] == "Come and review"
    _ask(client, key, "gate-invite", 0)
    gone = _pass(session).sent
    assert len(gone) == len(who) and all(m.subject == "Come and review" for m in gone)


def test_a_post_that_is_malformed_is_refused(client: TestClient, session: Session) -> None:
    key, _ = _gate(session, "sent")
    for sent in ({"kind": "other"}, {"kind": "gate-invite", "mark": True}, []):
        assert client.post(f"{URL}/evaluations/{key}/mail", json=sent).status_code == 400
