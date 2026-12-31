"""Home's *Close exercise* card (segment AD3): closing, what it stops and
what it keeps, and reopening; and every move from every state."""

from __future__ import annotations

import re
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from applydesk import (
    closing,
    db,
    evaluators,
    exercises,
    gate,
    local_seed,
    locks,
    me_lobby,
    operators,
    rr_store,
    sample_data,
    standing,
    submissions,
    workflow,
)
from applydesk.lookups import exercise_or_404
from applydesk.models import Application, AuditEvent, Exercise, Gate, GateTransfer, Person
from applydesk.tests._host import host_with
from cordware.identity import Identity

PUBLISHED = "wa9juxbc2t"
DRAFT = "c4xh2ndv6s"
BLIND = "k7mfr3pq8z"  # its g1 is out at Review Robin
LOBBY = "/applydesk/operator/exercises"
EARLY = {"anyway": "1", "reason": "  Merged into\n another exercise "}


def _get(path: str = "") -> str:
    reply = TestClient(host_with(("applydesk",))[0]).get(f"/applydesk/operator/exercises{path}")
    assert reply.status_code == 200
    return reply.text


def _section(body: str) -> str:
    found = re.search(r'<section class="card" id="closing".*?</section>', body, re.S)
    assert found
    return found.group(0)


def _live(html: str) -> list[str]:
    """The controls that are not disabled."""
    return [t for t in re.findall(r"<(?:button|input|textarea)[^>]*>", html) if "disabled" not in t]


def _client() -> TestClient:
    return TestClient(host_with(("applydesk",))[0], follow_redirects=False)


def _close(public_id: str) -> None:
    reply = _client().post(f"{LOBBY}/{public_id}/close", data=EARLY)
    assert reply.status_code == 303 and "close_said=closed" in reply.headers["location"]


def _row(public_id: str) -> Exercise:
    session = db.new_session()
    try:
        return session.scalars(select(Exercise).where(Exercise.public_id == public_id)).one()
    finally:
        session.close()


def _details(kind: str) -> list[dict[str, object]]:
    session = db.new_session()
    try:
        found = session.scalars(select(AuditEvent).where(AuditEvent.event_type == kind))
        return [dict(e.detail) for e in found]
    finally:
        session.close()


def test_the_card_names_what_is_outstanding() -> None:
    e = sample_data.exercise(PUBLISHED)
    assert e
    card = closing.of(e, locks.stage_rows(e))
    assert card and card.outstanding
    html = _section(_get(f"/{PUBLISHED}"))
    assert all(w.replace("'", "&#39;") in html for w in card.outstanding)
    assert 'name="reason"' in html and 'name="anyway"' in html


def test_a_completed_exercise_closes_without_a_reason(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(locks, "stage_status", lambda e, st, now=None: "Completed")
    html = _section(_get(f"/{PUBLISHED}"))
    assert "Every stage is completed." in html and 'name="reason"' not in html
    reply = _client().post(f"{LOBBY}/{PUBLISHED}/close")
    assert "close_said=closed" in reply.headers["location"]
    [event] = _details("exercise.closed")
    assert event.get("reason") is None


def test_a_draft_has_no_card_and_does_not_close() -> None:
    assert 'id="closing"' not in _get(f"/{DRAFT}")
    reply = _client().post(f"{LOBBY}/{DRAFT}/close", data=EARLY)
    assert "close_said=close_draft" in reply.headers["location"]
    assert _row(DRAFT).closed_at is None


@pytest.mark.parametrize("sent", [{}, {"anyway": "1", "reason": "  "}, {"reason": "Why"}])
def test_an_early_close_needs_the_tick_and_a_reason(sent: dict[str, str]) -> None:
    reply = _client().post(f"{LOBBY}/{PUBLISHED}/close", data=sent)
    assert "close_said=early" in reply.headers["location"]
    assert _row(PUBLISHED).closed_at is None and not _details("exercise.closed")


def test_an_exercise_closes_and_reopens() -> None:
    _close(PUBLISHED)
    found = exercise_or_404(PUBLISHED)
    assert found.state == "Closed" and locks.exercise_status(found) == "Closed"
    [event] = _details("exercise.closed")
    assert event["reason"] == "Merged into another exercise"
    html = _section(_get(f"/{PUBLISHED}"))
    assert f", by {exercises.closed_by(PUBLISHED)}" in html
    assert ">Reopen exercise</button>" in html and "Close exercise</button>" not in html
    assert "data-exercise-closed" in _get(f"/{PUBLISHED}/process")
    again = _client().post(f"{LOBBY}/{PUBLISHED}/close", data=EARLY)
    assert "close_said=closed_already" in again.headers["location"]
    reply = _client().post(f"{LOBBY}/{PUBLISHED}/reopen")
    assert "close_said=reopened" in reply.headers["location"]
    row = _row(PUBLISHED)
    assert row.closed_at is None and row.closed_by_id is None
    assert exercise_or_404(PUBLISHED).state != "Closed"
    assert "data-exercise-closed" not in _get(f"/{PUBLISHED}/process")
    assert len(_details("exercise.reopened")) == 1


def test_only_an_owner_closes_or_reopens() -> None:
    session = db.new_session()
    try:
        nobody = operators.Actor(None)
        for move in (
            lambda: exercises.close(
                session,
                PUBLISHED,
                nobody,
                lambda: ("Completed", (), False),
                anyway=False,
                reason="",
            ),
            lambda: exercises.reopen(session, PUBLISHED, nobody),
        ):
            with pytest.raises(exercises.Refused) as refused:
                move()
            assert refused.value.key == "not_owner"
    finally:
        session.rollback()
        session.close()


STATES = ("Draft", "Published", "Completed", "Closed", "Archived")


@pytest.mark.parametrize("state", STATES)
@pytest.mark.parametrize("move", sorted(standing.MOVES))
def test_every_move_from_every_state(move: str, state: str) -> None:
    """The transition table walked: a move goes through from the states it
    names, and is refused with a key from every other."""
    at = datetime(2026, 12, 1, tzinfo=UTC)
    session = db.new_session()
    try:
        row = session.scalars(select(Exercise).where(Exercise.public_id == PUBLISHED)).one()
        row.closed_at = at if state == "Closed" else None
        row.archived_at = at if state == "Archived" else None
        session.flush()
        session.refresh(row)  # as stored: SQLite keeps no time zone
        was = (row.closed_at, row.archived_at)
        actor = operators.Actor(None, platform=True)

        def go() -> None:
            if move == "close":
                now = lambda: (state, (), False)  # noqa: E731
                exercises.close(session, PUBLISHED, actor, now, anyway=False, reason="")
            elif move == "archive":
                exercises.archive(session, [PUBLISHED], actor, lambda _: state == "Draft")
            else:
                getattr(exercises, move)(session, PUBLISHED, actor)

        if state in standing.MOVES[move]:
            go()
            closed = move == "close" or (move == "archive" and state == "Closed")
            assert (row.closed_at is not None) == closed
            assert (row.archived_at is not None) == (move == "archive")
        else:
            with pytest.raises(exercises.Refused) as refused:
                go()
            no = standing.refusal(move, state)
            assert no is not None and refused.value.key == no.key
            assert (row.closed_at, row.archived_at) == was
    finally:
        session.rollback()
        session.close()


def test_a_closed_exercise_refuses_every_change_but_downloads() -> None:
    """The route gate refuses every post to its pages, the Lobby's panel its
    own; each store refuses again under its lock (`standing.read_only`)."""
    _close(PUBLISHED)
    client = _client()
    home = client.get(f"{LOBBY}/{PUBLISHED}").text
    assert f'data-dt-lock disabled title="{standing.CLOSED.message}"' in home
    assert "data-tl-form " not in home
    for path, body in (("details", {"revision": 1}), ("form/move", {"to": "closed"})):
        reply = client.post(f"{LOBBY}/{PUBLISHED}/{path}", json=body)
        assert reply.status_code == 409
        assert reply.json()["detail"] == standing.CLOSED.message
    tagged = client.post(
        f"{LOBBY}/panel", data={"action": "add_tags", "id": PUBLISHED, "tags": "x"}
    )
    assert "exercise_closed" in tagged.headers["location"]
    names = re.findall(r'href="([^"]*(?:extract|bundle)[^"]*)"', _get(f"/{PUBLISHED}/extract"))
    for name in names:
        assert client.get(name).status_code == 200


def test_applicants_of_a_closed_exercise_keep_their_pages_and_cannot_withdraw() -> None:
    made = next(m for m in local_seed.seed_local() if m.name == local_seed.OPEN_FORM)
    grant = made.public_id
    assert workflow.form_state(exercise_or_404(grant)) == "Open"
    _close(grant)
    found = exercise_or_404(grant)
    assert workflow.form_state(found) == "Closed" and workflow.form_action(found) is None
    assert workflow.form_closed(found)  # when the exercise closed
    assert me_lobby.current_stage(found) == ("Exercise closed", "")
    page = _client().get(f"/applydesk/me/exercises/{grant}")
    assert page.status_code == 200 and "This exercise is closed." in page.text
    session = db.new_session()
    try:
        exercise = session.scalars(select(Exercise).where(Exercise.public_id == grant)).one()
        assert not submissions.is_open(session, exercise)
        for row in session.scalars(
            select(Application).where(
                Application.exercise_id == exercise.id, Application.state == "submitted"
            )
        ):
            person = session.get_one(Person, row.person_id)
            with pytest.raises(submissions.Refused) as refused:
                submissions.withdraw(session, exercise, row, person, "")
            assert refused.value.key == "exercise_closed"
            break
        else:
            pytest.fail("the seed holds no submitted application")
    finally:
        session.rollback()
        session.close()


def test_evaluators_of_an_unfinished_gate_lose_its_dossiers_until_reopened() -> None:
    who = Identity(principal_id="o-p", email="priya.rao@example.edu", name="Priya", tenant_id="t")
    assert evaluators.reviewing(exercise_or_404(BLIND), who)
    _close(BLIND)
    assert not evaluators.reviewing(exercise_or_404(BLIND), who)
    assert _client().post(f"{LOBBY}/{BLIND}/reopen").status_code == 303
    assert evaluators.reviewing(exercise_or_404(BLIND), who)


def test_an_operator_who_is_not_an_owner_reads_the_card(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(operators, "is_owner", lambda session, exercise, actor: False)
    monkeypatch.setattr(gate, "operates", lambda request, public_id: True)
    html = _section(_get(f"/{PUBLISHED}"))
    assert not _live(html) and "Closing is an Owner's." in html


def test_an_archived_exercise_s_pages_point_to_the_archive() -> None:
    """One closed first is not said to be reopened on Home, which an
    archived exercise does not offer (the cold read)."""
    _close(BLIND)
    assert "Reopen it on Home" in _get(f"/{BLIND}/process")
    session = db.new_session()
    try:
        exercises.archive(session, [BLIND], operators.Actor(None, platform=True), lambda _: False)
        session.commit()
    finally:
        session.close()
    page = _get(f"/{BLIND}/process")
    assert "Reopen it on Home" not in page and "data-exercise-archived" in page
    home = _get(f"/{BLIND}")
    assert "Reopen it on Home" not in home and home.count("Restore it from the Archive") == 1


def test_closing_names_a_gate_waiting_for_review_robin() -> None:
    """Its answer would be refused once closed (the cold read); one that
    has waited too long is expired on the next press, so it is not named."""
    session = db.new_session()
    try:
        gate_id = session.scalars(
            select(Gate.id)
            .join(Exercise, Exercise.id == Gate.exercise_id)
            .where(Exercise.public_id == BLIND, Gate.key == "g1")
        ).one()
        row = GateTransfer(
            gate_id=gate_id,
            transfer_id="t-waiting",
            kind="resend",
            session_name="x",
            session_code="x",
            status=rr_store.PENDING,
            made_at=datetime.now(UTC),
        )
        session.add(row)
        session.commit()
        assert "is waiting for Review Robin" in _section(_get(f"/{BLIND}"))
        row.made_at = datetime.now(UTC) - rr_store.PENDING_FOR - timedelta(minutes=1)
        session.commit()
    finally:
        session.close()
    assert "is waiting for Review Robin" not in _section(_get(f"/{BLIND}"))
