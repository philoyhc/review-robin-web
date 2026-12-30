"""A real gate's Review Robin steps (segment AD6 rung 2): prepared on the
server as a pending transfer whose envelope the browser sends, then
recorded from Review Robin's answer, received, retried with the same
transfer or refused (`spec/handoffs.md` §4–§7). The sample gate g3 is run
as a real one, the stand-in switched off."""

from __future__ import annotations

import csv
import io
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.exc import OperationalError

from applydesk import db, handoff, pairs, routes_operator, rr_store
from applydesk.models import AuditEvent
from applydesk.tests.test_rr_steps import EX, PAGE, _client, _post, _transfers

pytestmark = pytest.mark.usefixtures("applydesk_db")


@pytest.fixture(autouse=True)
def _live(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(rr_store, "simulated", lambda public_id: False)


def _answer(client: TestClient, transfer: str, answer: str) -> Any:
    return client.post(f"{PAGE}/g3/rr/answer", json={"transfer": transfer, "answer": answer})


def _events(event_type: str) -> int:
    session = db.new_session()
    try:
        return (
            session.scalar(
                select(func.count())
                .select_from(AuditEvent)
                .where(AuditEvent.event_type == event_type)
            )
            or 0
        )
    finally:
        session.close()


def _fields(settings: str) -> list[str]:
    return [r[0] for r in list(csv.reader(io.StringIO(settings)))[1:]]


def test_a_set_up_is_pending_until_review_robin_answers() -> None:
    client = _client()
    got = _post(client, "set_up").json()
    pending = got["pending"]
    assert pending["creates"] is True and pending["path"] == "sessions"
    body = pending["body"]
    assert body["operation"] == "reviewrobin.create_draft_session"
    assert body["transfer_id"] == pending["transfer"]
    assert body["session_suggestion"] == {"name": "RA interviews", "code": f"{EX}-g3"}
    assert set(body["files"]) == {"settings"}  # a set-up sends settings alone (§4)
    # Nothing has moved yet: no state, no audit, the card's revision kept.
    assert rr_store.kept(EX, "g3").state == ""
    assert _events("gate.set_up") == 0
    assert got["revision"] == rr_store.card(EX, "g3").revision
    # Pressed again, the same transfer is sent again (§6).
    again = _post(client, "set_up").json()["pending"]
    assert again["transfer"] == pending["transfer"] and again["body"] == body
    assert len(_transfers()) == 1


def test_a_received_answer_records_the_step() -> None:
    client = _client()
    pending = _post(client, "set_up").json()["pending"]
    got = _answer(client, pending["transfer"], "created").json()
    assert got["received"] is True and got["said"].startswith("Set up: Review Robin holds")
    assert "(simulated)" not in got["said"]
    assert rr_store.kept(EX, "g3").state == "set_up" and _events("gate.set_up") == 1
    assert got["setUp"]["code"] == f"{EX}-g3"
    assert got["creating"] == pending["transfer"]  # what a pull's reads name (§10)
    # Recorded once: the same answer again is stale.
    assert _answer(client, pending["transfer"], "created").status_code == 409


def test_the_rosters_go_as_an_update_naming_the_creating_transfer() -> None:
    client = _client()
    created = _post(client, "set_up").json()["pending"]
    _answer(client, created["transfer"], "created")
    got = client.post(
        f"{PAGE}/g3/pairs", json={"op": "approve", "revision": pairs.revision(EX, "g3")}
    )
    assert got.status_code == 200
    update = _post(client, "send").json()["pending"]
    assert update["creates"] is False
    assert update["path"] == f"{created['transfer']}/update"
    body = update["body"]
    assert body["operation"] == "reviewrobin.update_draft_session"
    assert "session_suggestion" not in body
    assert {"reviewers", "reviewees", "settings"} <= set(body["files"])
    # A re-send carries only the rows the profile owns (§6a): the session's
    # owned fields and tags, and the gate's instrument (Codex on #4444).
    fields = _fields(body["files"]["settings"])
    assert fields and all(handoff.owned(f) for f in fields)
    assert "instruments[1].linked_mode" in fields
    # Name and code are written on an update (§6a), so a rename lands
    # (Codex on #4444; the cumulative read).
    rows = {r[0]: r[1] for r in csv.reader(io.StringIO(body["files"]["settings"]))}
    assert rows["session.name"] == "RA interviews" and rows["session.code"] == f"{EX}-g3"
    assert _answer(client, update["transfer"], "updated").json()["received"] is True
    assert rr_store.kept(EX, "g3").state == "sent"


@pytest.mark.parametrize(
    "answer", ["server_error", "network", "unreadable", "transfer_in_progress"]
)
def test_a_retry_keeps_the_transfer_pending(answer: str) -> None:
    client = _client()
    pending = _post(client, "set_up").json()["pending"]
    got = _answer(client, pending["transfer"], answer).json()
    assert "Press the step again" in got["said"]
    assert got["retry"] is True  # the card keeps what was typed
    assert rr_store.kept(EX, "g3").state == ""
    assert _post(client, "set_up").json()["pending"]["transfer"] == pending["transfer"]


def test_a_refusal_closes_the_transfer_and_the_next_press_is_new() -> None:
    client = _client()
    pending = _post(client, "set_up").json()["pending"]
    got = _answer(client, pending["transfer"], "not_authorized").json()
    assert "not an operator there" in got["said"]
    assert "retry" not in got
    assert rr_store.kept(EX, "g3").state == ""
    rows = _transfers()
    assert [r.status for r in rows] == ["not_authorized"]
    assert _events("gate.refused") == 1  # audited (the cumulative read)
    fresh = _post(client, "set_up").json()["pending"]
    assert fresh["transfer"] != pending["transfer"]


def test_another_step_waits_while_one_is_pending() -> None:
    client = _client()
    _post(client, "set_up")
    got = _post(client, "send")
    assert got.status_code == 409 and got.json()["key"] == "pending"


def _age_pending(minutes: int) -> None:
    """The gate's pending transfer made ``minutes`` ago."""
    from datetime import UTC, datetime, timedelta

    from applydesk.models import GateTransfer

    session = db.new_session()
    try:
        row = session.get(GateTransfer, _transfers()[-1].id)
        assert row is not None and row.status == rr_store.PENDING
        row.made_at = datetime.now(UTC) - timedelta(minutes=minutes)
        session.commit()
    finally:
        session.close()


def test_a_transfer_pending_past_fifteen_minutes_expires_on_the_next_press() -> None:
    """Author's ruling, 2026-12-09: an answer that never reads cannot hold
    the gate's other steps for ever."""
    client = _client()
    first = _post(client, "set_up").json()["pending"]
    _age_pending(14)
    assert _post(client, "send").json()["key"] == "pending"  # not yet
    _age_pending(16)
    from applydesk.tests.test_rr_steps import _approve_g3

    _approve_g3(client)
    fresh = _post(client, "send")
    assert fresh.status_code == 200, fresh.json()
    assert fresh.json()["pending"]["transfer"] != first["transfer"]
    assert [t.status for t in _transfers()] == ["expired", rr_store.PENDING]
    assert _events("gate.refused") == 1
    # The expired one's late answer is stale.
    late = _answer(client, first["transfer"], "created")
    assert late.status_code == 409 and late.json()["key"] == "stale"


def test_an_unknown_or_malformed_answer_is_refused() -> None:
    client = _client()
    assert _answer(client, "not-a-transfer", "created").status_code == 409
    got = client.post(f"{PAGE}/g3/rr/answer", json={"transfer": "x" * 40, "answer": "created"})
    assert got.status_code == 400


def test_the_card_knows_where_review_robin_takes_a_handoff() -> None:
    page = _client().get(f"{PAGE}/g3").text
    assert '"live": true' in page
    assert '"rrHandoffs": "/reviewrobin/operator/handoffs/"' in page


def _sent(client: TestClient) -> list[str]:
    """g3 sent to Review Robin and received; its paired evaluators' emails."""
    from applydesk.tests.test_rr_steps import _approve_g3

    _approve_g3(client)
    pending = _post(client, "send").json()["pending"]
    assert _answer(client, pending["transfer"], "created").status_code == 200
    assert rr_store.kept(EX, "g3").state == "sent"
    from applydesk.models import Exercise, Gate, Person

    session = db.new_session()
    try:
        gate = session.scalars(
            select(Gate)
            .join(Exercise, Exercise.id == Gate.exercise_id)
            .where(Exercise.public_id == EX, Gate.key == "g3")
        ).one()
        held = rr_store.held_pairs(session, gate.id)
        emails = session.scalars(select(Person.email).where(Person.id.in_(list(held)))).all()
    finally:
        session.close()
    assert len(emails) >= 2
    return sorted((e or "").casefold() for e in emails)


def _pull(client: TestClient, reported: object) -> Any:
    return _post(client, "pull", reported=reported)


def test_a_real_pull_needs_review_robin_read() -> None:
    client = _client()
    _sent(client)
    got = _pull(client, None)
    assert got.status_code == 409 and got.json()["key"] == "unreadable"
    assert rr_store.kept(EX, "g3").state == "sent" and _events("gate.pulled") == 0


@pytest.mark.parametrize(
    "reported",
    [
        "draft",
        {"state": 3, "reviewers": []},
        {"state": "ready"},
        {"state": "ready", "reviewers": [["a@x.org"]]},
        {"state": "ready", "reviewers": [["a@x.org", -1]]},
        {"state": "ready", "reviewers": [["a@x.org", True]]},
        {"state": "opened", "reviewers": []},  # not one of Review Robin's states
    ],
)
def test_a_reading_it_cannot_place_is_refused(reported: object) -> None:
    client = _client()
    _sent(client)
    got = _pull(client, reported)
    assert got.status_code == 409 and got.json()["key"] == "unreadable"
    assert rr_store.kept(EX, "g3").state == "sent"


def test_an_activated_session_opens_the_gate_with_each_evaluators_progress() -> None:
    client = _client()
    emails = _sent(client)
    first, *rest = emails
    # Review Robin's table, its emails in another case, one reviewer not
    # paired here and one paired evaluator it does not list.
    reviewers = [[first.upper(), 2], ["stranger@example.org", 9]]
    reviewers += [[e, 1] for e in rest[:-1]]
    got = _pull(client, {"state": "ready", "reviewers": reviewers})
    assert got.status_code == 200, got.json()
    assert "(simulated)" not in got.json()["said"]
    kept = rr_store.kept(EX, "g3")
    assert kept.state == "opened" and kept.done is not None
    assert kept.done[first] == min(2, _pairs_of(first))
    assert kept.done[rest[-1]] == 0
    assert "stranger@example.org" not in kept.done
    assert _events("gate.pulled") == 1


def _pairs_of(email: str) -> int:
    from applydesk.models import Exercise, Gate, GateProgress, Person

    session = db.new_session()
    try:
        return session.scalars(
            select(GateProgress.pairs)
            .join(Person, Person.id == GateProgress.person_id)
            .join(Gate, Gate.id == GateProgress.gate_id)
            .join(Exercise, Exercise.id == Gate.exercise_id)
            .where(Exercise.public_id == EX, Gate.key == "g3", func.lower(Person.email) == email)
        ).one()
    finally:
        session.close()


def test_a_session_reverted_to_draft_reads_sent_again() -> None:
    client = _client()
    _sent(client)
    assert _pull(client, {"state": "ready", "reviewers": []}).status_code == 200
    assert rr_store.kept(EX, "g3").state == "opened"
    assert _pull(client, {"state": "draft", "reviewers": []}).status_code == 200
    assert rr_store.kept(EX, "g3").state == "sent"


def test_an_ended_session_closes_the_gate() -> None:
    client = _client()
    _sent(client)
    assert _pull(client, {"state": "expired", "reviewers": []}).status_code == 200
    assert rr_store.kept(EX, "g3").state == "closed"


def test_not_linked_after_it_opens_detaches_keeping_its_progress() -> None:
    client = _client()
    emails = _sent(client)
    opened = _pull(client, {"state": "ready", "reviewers": [[emails[0], 1]]})
    assert opened.status_code == 200
    got = _pull(client, {"notLinked": True})
    assert got.status_code == 200, got.json()
    kept = rr_store.kept(EX, "g3")
    # Detached keeps what was last pulled (the cumulative read).
    assert kept.state == "detached" and kept.done is not None
    assert kept.done[emails[0]] == 1


def test_not_linked_before_it_opens_detaches_too() -> None:
    """Author's ruling, 2026-12-09: a draft unlinked in Review Robin before
    it opened is detached, so the gate can be marked concluded by hand."""
    client = _client()
    _sent(client)
    got = _pull(client, {"notLinked": True})
    assert got.status_code == 200, got.json()
    assert rr_store.kept(EX, "g3").state == "detached"
    concluded = _post(client, "conclude")
    assert concluded.status_code == 200, concluded.json()
    assert rr_store.kept(EX, "g3").state == "results_in"


def test_the_card_knows_the_transfer_its_reads_name() -> None:
    client = _client()
    assert rr_store.creating(EX, "g3") == ""
    pending = _post(client, "set_up").json()["pending"]
    assert rr_store.creating(EX, "g3") == ""  # pending: no draft yet
    _answer(client, pending["transfer"], "created")
    assert rr_store.creating(EX, "g3") == pending["transfer"]
    page = client.get(f"{PAGE}/g3").text
    assert pending["transfer"] in page


def _closed(client: TestClient) -> list[str]:
    """g3 sent, opened and closed in Review Robin; the reviewee keys sent."""
    _sent(client)
    assert _pull(client, {"state": "ready", "reviewers": []}).status_code == 200
    assert _pull(client, {"state": "expired", "reviewers": []}).status_code == 200
    assert rr_store.kept(EX, "g3").state == "closed"
    sent = next(t for t in _transfers() if t.kind == "send")
    return [r["RevieweeEmail"] for r in csv.DictReader(io.StringIO(sent.reviewees_csv))]


def _values() -> dict[tuple[str, str], tuple[float | None, str]]:
    """g3's results as stored: (result key, dossier public ID) → value."""
    from applydesk.models import Dossier, Exercise, Gate, GateResult, GateResultValue

    session = db.new_session()
    try:
        rows = session.execute(
            select(GateResult.key, Dossier.public_id, GateResultValue.number, GateResultValue.text)
            .join(GateResultValue, GateResultValue.gate_result_id == GateResult.id)
            .join(Dossier, Dossier.id == GateResultValue.dossier_id)
            .join(Gate, Gate.id == GateResult.gate_id)
            .join(Exercise, Exercise.id == Gate.exercise_id)
            .where(Exercise.public_id == EX, Gate.key == "g3")
        ).all()
        return {(k, d): (n, t) for k, d, n, t in rows}
    finally:
        session.close()


def _dossier_of(key: str) -> str:
    """The dossier a reviewee key names: its own ID, or its application's."""
    from applydesk.models import Application, Dossier

    session = db.new_session()
    try:
        return session.scalars(
            select(Dossier.public_id)
            .outerjoin(Application, Application.id == Dossier.application_id)
            .where((Application.public_id == key) | (Dossier.public_id == key))
        ).one()
    finally:
        session.close()


def test_the_final_pull_needs_the_results_read() -> None:
    client = _client()
    _closed(client)
    got = _pull(client, {"state": "expired", "reviewers": []})
    assert got.status_code == 409 and got.json()["key"] == "unreadable"
    assert rr_store.kept(EX, "g3").state == "closed"


def test_the_final_pull_derives_each_result_from_the_answers() -> None:
    client = _client()
    first, second, *_ = _closed(client)
    results = [
        [first, "score", "4"],
        [first, "score", "5"],
        [first, "comment", "Strong"],
        [first, "comment", "Clear"],
        [second, "score", "3"],  # one score where two are needed: blank
        ["not-sent", "score", "5"],  # a key Apply Desk never sent: left out, and named
    ]
    got = _pull(client, {"state": "expired", "reviewers": [], "results": results})
    assert got.status_code == 200, got.json()
    assert "No answers came back" not in got.json()["said"]
    # A real final pull says its results are written to Dossiers (AD6's close).
    assert got.json()["said"].startswith(
        "Results in: the gate is done, and its results are written to its column on Dossiers."
    )
    assert "Left out: answers for 1 reviewee with no dossier here (not-sent)." in got.json()["said"]
    assert rr_store.kept(EX, "g3").state == "results_in"
    values = _values()
    one, two = _dossier_of(first), _dossier_of(second)
    assert values[("r1", one)] == (4.5, f"4.5 from 2 of {max(_paired(one), 2)}")
    assert values[("r2", one)] == (None, "Strong · Clear")
    assert ("r1", two) not in values
    # The gate's column on Dossiers reads them (cells.rows_of).
    page = client.get(f"/applydesk/operator/exercises/{EX}/dossiers").text
    assert "4.5 from 2 of 2" in page
    # Pulled once: its results are in.
    again = _pull(client, {"state": "expired", "reviewers": [], "results": results})
    assert again.status_code == 409 and again.json()["key"] == "results_in"


def _switch(**settings: bool) -> None:
    """Blind review or g3's *Confidential* changed after the send."""
    from applydesk.models import Exercise, Gate

    session = db.new_session()
    try:
        exercise = session.scalars(select(Exercise).where(Exercise.public_id == EX)).one()
        gate = session.scalars(
            select(Gate).where(Gate.exercise_id == exercise.id, Gate.key == "g3")
        ).one()
        for name, on in settings.items():
            row = exercise if name == "blind" else gate
            assert getattr(row, name) is not on
            setattr(row, name, on)
        session.commit()
    finally:
        session.close()


@pytest.mark.parametrize("setting", ["blind", "confidential"])
def test_hiding_candidates_after_the_send_loses_no_results(setting: str) -> None:
    client = _client()
    first, *_ = _closed(client)
    assert first != _dossier_of(first), "sent by application ID"
    _switch(**{setting: True})
    results = [[first, "score", "4"], [first, "score", "5"], [first, "comment", "Strong"]]
    got = _pull(client, {"state": "expired", "reviewers": [], "results": results})
    assert got.status_code == 200, got.json()
    assert "Left out" not in got.json()["said"]
    assert _values()[("r1", _dossier_of(first))][0] == 4.5


def test_showing_candidates_after_a_confidential_send_loses_no_results() -> None:
    client = _client()
    _switch(confidential=True)
    key, *_ = _closed(client)
    assert key == _dossier_of(key), "sent by Dossier ID"
    _switch(confidential=False)
    results = [[key, "score", "4"], [key, "score", "5"], [key, "comment", "Strong"]]
    got = _pull(client, {"state": "expired", "reviewers": [], "results": results})
    assert got.status_code == 200, got.json()
    assert _values()[("r1", key)][0] == 4.5


def test_a_final_pull_that_matches_no_dossier_changes_nothing() -> None:
    client = _client()
    _closed(client)
    before = _values()
    results = [["not-sent", "score", "4"], ["nor-this", "score", "5"]]
    got = _pull(client, {"state": "expired", "reviewers": [], "results": results})
    assert got.status_code == 409 and got.json()["key"] == "unmatched"
    assert rr_store.kept(EX, "g3").state == "closed"
    assert _values() == before


def test_a_field_no_answer_carries_is_named_and_left_blank() -> None:
    client = _client()
    first, *_ = _closed(client)
    got = _pull(
        client,
        {"state": "expired", "reviewers": [], "results": [[first, "score", "4"]] * 2},
    )
    assert got.status_code == 200, got.json()
    assert "No answers came back for comment" in got.json()["said"]
    values = _values()
    assert values[("r1", _dossier_of(first))][0] == 4.0
    assert not any(k == "r2" for k, _ in values)


@pytest.mark.parametrize(
    "results",
    ["x", [["a", "b"]], [["a", "b", 3]], [[1, "b", "c"]]],
)
def test_results_it_cannot_read_are_refused(results: object) -> None:
    client = _client()
    _closed(client)
    got = _pull(client, {"state": "expired", "reviewers": [], "results": results})
    assert got.status_code == 409 and got.json()["key"] == "unreadable"
    assert rr_store.kept(EX, "g3").state == "closed"


def _paired(dossier: str) -> int:
    """How many evaluators g3 pairs with a dossier."""
    from applydesk.models import Dossier, Exercise, Gate, Pair

    session = db.new_session()
    try:
        return (
            session.scalar(
                select(func.count(func.distinct(Pair.person_id)))
                .join(Gate, Gate.id == Pair.gate_id)
                .join(Exercise, Exercise.id == Gate.exercise_id)
                .join(Dossier, Dossier.id == Pair.dossier_id)
                .where(Exercise.public_id == EX, Gate.key == "g3", Dossier.public_id == dossier)
            )
            or 0
        )
    finally:
        session.close()


def test_long_answers_come_in_whole() -> None:
    """Codex on #4446: a comment is never cut, and a pull larger than a
    Setup page's body limit is taken."""
    client = _client()
    first, *_ = _closed(client)
    comment = "x" * 5000
    filler = [[first, "comment", "y" * 2000] for _ in range(200)]  # ~400 KB in all
    results = [[first, "score", "4"], [first, "score", "5"], [first, "comment", comment], *filler]
    got = _pull(client, {"state": "expired", "reviewers": [], "results": results})
    assert got.status_code == 200, got.text
    text = _values()[("r2", _dossier_of(first))][1]
    assert text.startswith(comment + " · ") and len(text) > 400_000


def test_not_asked_rows_are_counted_apart_from_the_scores() -> None:
    """Codex on #4446: a row a branch never asked is no score, but the
    headline's note says it."""
    client = _client()
    first, *_ = _closed(client)
    results = [
        [first, "score", "4"],
        [first, "score", "5"],
        [first, "score", "", False],
        [first, "comment", "Fine"],
    ]
    got = _pull(client, {"state": "expired", "reviewers": [], "results": results})
    assert got.status_code == 200, got.json()
    number, text = _values()[("r1", _dossier_of(first))]
    assert number == 4.5 and text.endswith("· 1 not asked")
    bad = _pull(
        client, {"state": "expired", "reviewers": [], "results": [[first, "score", "", "no"]]}
    )
    assert bad.status_code == 409


def test_a_code_conflict_says_to_choose_another() -> None:
    client = _client()
    pending = _post(client, "set_up").json()["pending"]
    got = _answer(client, pending["transfer"], "session_code_conflict").json()
    assert "another of its sessions has that code" in got["said"]


def test_an_answer_for_a_gate_removed_meanwhile_is_refused() -> None:
    """The cumulative read: a set-up answered after Process removed its
    gate records nothing on the retired gate."""
    from datetime import UTC, datetime

    from applydesk.models import Exercise, Gate

    client = _client()
    pending = _post(client, "set_up").json()["pending"]
    session = db.new_session()
    try:
        gate = session.scalars(
            select(Gate)
            .join(Exercise, Exercise.id == Gate.exercise_id)
            .where(Exercise.public_id == EX, Gate.key == "g3")
        ).one()
        gate.retired_at = datetime.now(UTC)
        session.commit()
    finally:
        session.close()
    from applydesk import sample_data

    sample = next(e for e in sample_data.EXERCISES if e.public_id == EX)
    session = db.new_session()
    try:
        with pytest.raises(rr_store.Refused, match="removed on Process"):
            rr_store.receive(session, sample, "g3", pending["transfer"], "created", None)
    finally:
        session.rollback()
        session.close()
    assert _events("gate.set_up") == 0


def test_an_answer_after_the_exercise_closed_is_refused_and_can_be_resent() -> None:
    """Segment AD3: a close between the page's check and the store's leaves
    the transfer pending, to be sent again once the exercise is reopened."""
    from datetime import UTC, datetime

    from applydesk import sample_data
    from applydesk.models import Exercise

    pending = _post(_client(), "set_up").json()["pending"]
    sample = next(e for e in sample_data.EXERCISES if e.public_id == EX)
    session = db.new_session()
    try:
        exercise = session.scalars(select(Exercise).where(Exercise.public_id == EX)).one()
        exercise.closed_at = datetime.now(UTC)
        session.flush()
        with pytest.raises(rr_store.Refused, match="Exercise closed"):
            rr_store.receive(session, sample, "g3", pending["transfer"], "created", None)
        exercise.closed_at = None
        session.flush()
        got = rr_store.receive(session, sample, "g3", pending["transfer"], "created", None)
        assert got == ("created", "set_up")
    finally:
        session.rollback()
        session.close()


def test_too_many_reviewers_are_refused_not_cut() -> None:
    client = _client()
    _sent(client)
    rows = [[f"r{i}@x.org", 0] for i in range(5001)]
    got = _pull(client, {"state": "ready", "reviewers": rows})
    assert got.status_code == 409 and got.json()["key"] == "unreadable"


def test_an_answer_that_loses_a_race_is_refused_not_an_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """AP5: the card's other posts already answer 409."""
    client = _client()
    pending = _post(client, "set_up").json()["pending"]

    def busy(*_: object) -> None:
        raise OperationalError("UPDATE", {}, Exception("database is locked"))

    monkeypatch.setattr(rr_store, "receive", busy)
    got = _answer(client, pending["transfer"], "created")
    assert got.status_code == 409 and "Reload and try again" in got.json()["error"]


@pytest.mark.parametrize("raw", [b"\\ud800", b"\\u0000", b"\\\\\\u0000"])
def test_text_no_database_takes_is_malformed(raw: bytes) -> None:
    """AP4: every JSON post is read through one check, Details' too."""
    client = _client()
    home = PAGE.removesuffix("/evaluations")
    posts = (f"{PAGE}/g3/rr/answer", f"{home}/dossiers/cells", f"{home}/details")
    for where in posts:
        got = client.post(
            where,
            content=b'{"name": "' + raw + b'"}',
            headers={"content-type": "application/json"},
        )
        assert got.status_code == 400, where


def test_a_typed_backslash_u0000_is_only_text() -> None:
    read = routes_operator._json_of
    assert read(b'{"a": "\\\\u0000"}') == {"a": "\\u0000"}
