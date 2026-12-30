"""The Review Robin card's steps saved (segment AD2T rung 4): *Set up*,
*Send rosters* and *Re-send* as server POSTs, each a transfer row keeping
what it sent, guarded by the card's revision and refused as Review Robin
would refuse them (`spec/handoffs.md` §5, §6a)."""

from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from applydesk import db, pairs, rr_store, stages, workflow
from applydesk.models import (
    Application,
    ApplicationVersion,
    AuditEvent,
    Exercise,
    Gate,
    GateTransfer,
    Stage,
)
from applydesk.tests._host import host_with

pytestmark = pytest.mark.usefixtures("applydesk_db")

EX = "wa9juxbc2t"
PAGE = f"/applydesk/operator/exercises/{EX}/evaluations"


def _client() -> TestClient:
    return TestClient(host_with(("applydesk",))[0], follow_redirects=False)


def _post(client: TestClient, step: str, name: str = "RA interviews", code: str = "", **more: Any):
    sent = {
        "step": step,
        "revision": rr_store.card(EX, more.pop("key", "g3")).revision,
        "name": name,
        "code": code or f"{EX}-g3",
    }
    sent.update(more)
    return client.post(f"{PAGE}/g3/rr", json=sent)


def _approve_g3(client: TestClient) -> None:
    got = client.post(
        f"{PAGE}/g3/pairs", json={"op": "approve", "revision": pairs.revision(EX, "g3")}
    )
    assert got.status_code == 200


def _transfers() -> list[GateTransfer]:
    session = db.new_session()
    try:
        ex = session.scalars(select(Exercise).where(Exercise.public_id == EX)).one()
        gate = session.scalars(
            select(Gate).where(Gate.exercise_id == ex.id, Gate.key == "g3")
        ).one()
        rows = list(
            session.scalars(
                select(GateTransfer)
                .where(GateTransfer.gate_id == gate.id)
                .order_by(GateTransfer.id)
            )
        )
        session.expunge_all()
        return rows
    finally:
        session.close()


def test_set_up_then_send_then_re_send_are_kept() -> None:
    client = _client()
    got = _post(client, "set_up")
    assert got.status_code == 200, got.json()
    assert got.json()["said"].startswith("Set up (simulated)")
    assert got.json()["setUp"]["code"] == f"{EX}-g3" and got.json()["sent"] is None
    assert workflow.gate_sent(EX, "g3") == ("Not sent", "")  # set up only
    again = _post(client, "set_up")
    assert again.status_code == 409 and again.json()["key"] == "made"
    # Its rosters wait for its approvals (rulings 34, 80).
    owed = _post(client, "send")
    assert owed.json() == {
        "error": "Not sent (invalid_setup): 40 dossiers to approve.",
        "key": "invalid_setup",
    }
    _approve_g3(client)
    sent = _post(client, "send")
    assert sent.status_code == 200, sent.json()
    assert sent.json()["said"].startswith("Rosters sent (simulated)")
    assert workflow.gate_sent(EX, "g3") == ("Sent", "")
    assert not workflow.gate_opened(*workflow.gate_sent(EX, "g3"))
    unchanged = _post(client, "resend")
    assert unchanged.json()["key"] == "unchanged"
    renamed = _post(client, "resend", name="RA interviews 2026")
    assert renamed.status_code == 200 and renamed.json()["sent"]["name"] == "RA interviews 2026"
    kinds = [(t.kind, t.status) for t in _transfers()]
    assert kinds == [("set_up", "created"), ("send", "updated"), ("resend", "updated")]
    first, send, resend = _transfers()
    # A set-up sends no rosters; a send keeps every file it sent (Q2).
    assert first.reviewers_csv == "" and first.settings_csv
    assert send.reviewers_csv and send.reviewees_csv and send.relationships_csv
    assert len({first.transfer_id, send.transfer_id, resend.transfer_id}) == 3
    session = db.new_session()
    try:
        types = [
            e.event_type
            for e in session.scalars(
                select(AuditEvent)
                .where(AuditEvent.event_type.in_(("gate.set_up", "gate.sent")))
                .order_by(AuditEvent.id)
            )
        ]
        assert types == ["gate.set_up", "gate.sent", "gate.sent"]
    finally:
        session.close()


def test_a_re_send_meets_the_ready_check() -> None:
    """FB1: a sent gate that is no longer ready re-sends nothing, whatever
    changed since."""
    client = _client()
    _approve_g3(client)
    assert _post(client, "send").status_code == 200
    session = db.new_session()
    try:
        ex = session.scalars(select(Exercise).where(Exercise.public_id == EX)).one()
        gate = session.scalars(
            select(Gate).where(Gate.exercise_id == ex.id, Gate.key == "g3")
        ).one()
        stage = session.get(Stage, gate.stage_id)
        assert stage is not None
        stage.status = "draft"
        session.commit()
    finally:
        session.close()
    refused = _post(client, "resend", name="RA interviews 2026")
    assert refused.json() == {
        "error": "Not re-sent (invalid_setup): Its stage is not published.",
        "key": "invalid_setup",
    }
    assert [t.kind for t in _transfers()] == ["send"]


def test_a_send_without_a_set_up_creates_its_session() -> None:
    client = _client()
    _approve_g3(client)
    got = _post(client, "send")
    assert got.status_code == 200 and got.json()["said"].startswith("Sent (simulated)")
    assert [(t.kind, t.status) for t in _transfers()] == [("send", "created")]
    assert _post(client, "send").json()["key"] == "sent"
    assert _post(client, "set_up").json()["key"] == "made"


def test_a_stale_card_and_a_bad_post_are_refused() -> None:
    client = _client()
    stale = _post(client, "set_up", revision=99)
    assert stale.status_code == 409 and stale.json()["key"] == "stale"
    assert client.post(f"{PAGE}/g3/rr", json={"step": "set_up"}).status_code == 400
    assert _post(client, "invite").json()["key"] == "bad_step"
    assert _post(client, "resend").json()["key"] == "not_sent"
    assert _transfers() == []


@pytest.mark.parametrize(
    ("name", "code", "said"),
    [
        ("", "", "the session name must be 1 to 255 characters"),
        ("x" * 256, "", "the session name must be 1 to 255 characters"),
        ("RA", "c" * 65, "the session code must be 1 to 64 characters"),
        ("RA", f"{EX.upper()}-G1", f"{EX.upper()}-G1 is Gate 1's session code"),
    ],
)
def test_a_name_or_code_review_robin_would_refuse_is_refused(
    name: str, code: str, said: str
) -> None:
    got = _post(_client(), "set_up", name=name, code=code or (" " if not name else ""))
    assert got.status_code == 409 and said in got.json()["error"], got.json()
    assert got.json()["error"].startswith("Not set up (")


def test_a_send_notes_the_version_each_dossier_entered_with() -> None:
    """Segment AD3 rung 2 (R3): by Dossier ID, one with no version kept
    left out; a set-up, which sends no dossiers, has no note."""
    from datetime import UTC, datetime

    gate = next(c for c in stages.plan_of(EX).columns if c.key == "g3")
    assert isinstance(gate, stages.Gate)
    entered = [a.dossier for a in stages.assignments(EX, gate)[0]]
    one = entered[0].answered
    assert one is not None and len(entered) > 1
    session = db.new_session()
    try:
        row = session.scalars(
            select(Application).where(Application.public_id == one.public_id)
        ).one()
        for number in (1, 2):
            session.add(
                ApplicationVersion(
                    application_id=row.id,
                    number=number,
                    answers={},
                    pictures={},
                    submitted_at=datetime.now(UTC),
                )
            )
        session.commit()
    finally:
        session.close()
    client = _client()
    _post(client, "set_up")
    _approve_g3(client)
    assert _post(client, "send").status_code == 200
    set_up, sent = _transfers()
    assert set_up.versions is None
    assert sent.versions == {entered[0].public_id: {"application": one.public_id, "version": 2}}


def test_a_code_another_gate_holds_is_refused() -> None:
    """Ruling 56: a code another gate's session was sent with is taken,
    whatever its case, not only the one it would be sent with."""
    from datetime import UTC, datetime

    session = db.new_session()
    try:
        ex = session.scalars(select(Exercise).where(Exercise.public_id == EX)).one()
        g1 = session.scalars(select(Gate).where(Gate.exercise_id == ex.id, Gate.key == "g1")).one()
        session.add(
            GateTransfer(
                gate_id=g1.id,
                transfer_id="00000000-0000-4000-8000-000000000001",
                kind="send",
                session_name="Peer review",
                session_code="RA-PEER",
                digest="d",
                settings_csv="",
                status="created",
                made_at=datetime.now(UTC),
            )
        )
        session.commit()
    finally:
        session.close()
    got = _post(_client(), "set_up", code="ra-peer")
    assert got.json() == {
        "error": "Not set up (session_code_conflict): ra-peer is Gate 1's session code."
        " Choose another.",
        "key": "session_code_conflict",
    }
    # Its own default code is free once it holds another.
    assert _post(_client(), "set_up", code=f"{EX}-g1").status_code == 200


def test_an_opened_gate_is_review_robin_s() -> None:
    client = _client()
    got = client.post(
        "/applydesk/operator/exercises/k7mfr3pq8z/evaluations/g1/rr",
        json={"step": "resend", "revision": 0, "name": "x", "code": "y"},
    )
    assert got.status_code == 409 and got.json()["key"] == "opened"


def test_the_bundle_is_built_once_the_locks_are_held() -> None:
    """Codex on #4362: the files are read after the step holds the
    exercise's lock, which a pairs or Process save takes too, so a save
    between the page and the send cannot leave the send holding stale
    files. A step refused before then builds nothing."""
    from applydesk import handoff, sample_data

    sample = sample_data.exercise(EX)
    assert sample is not None
    built: list[str] = []

    def make() -> handoff.Bundle:
        built.append("now")
        return handoff.Bundle("n", "c", {k: f"{k} as it now stands" for k in handoff.KINDS})

    session = db.new_session()
    try:
        with pytest.raises(rr_store.Refused):
            rr_store.step(session, sample, "g3", 99, "set_up", "RA", "RA-1", make, None)
        assert built == []
        session.rollback()
        row = rr_store.step(session, sample, "g3", 0, "set_up", "RA", "RA-1", make, None)
        assert built == ["now"] and row.settings_csv == "settings as it now stands"
        session.rollback()
    finally:
        session.close()


def test_each_update_names_the_transfer_that_created_the_draft(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """§6a: an update's path names the transfer that created the draft,
    its set-up, never the send that last updated it (the cumulative read).
    A set-up sends the gate's settings alone (§4)."""
    from applydesk import review_robin

    seen: list[tuple[str, str, tuple[str, ...]]] = []
    real = review_robin.transfer

    def spy(
        kind: str, transfer_id: str, creating: str, name: str, code: str, files: dict[str, str]
    ) -> review_robin.Receipt:
        seen.append((kind, creating, tuple(sorted(files))))
        return real(kind, transfer_id, creating, name, code, files)

    monkeypatch.setattr(review_robin, "transfer", spy)
    client = _client()
    assert _post(client, "set_up").status_code == 200
    _approve_g3(client)
    assert _post(client, "send").status_code == 200
    assert _post(client, "resend", name="RA interviews, renamed").status_code == 200
    set_up = _transfers()[0]
    assert seen == [
        ("set_up", "", ("settings",)),
        ("send", set_up.transfer_id, ("relationships", "reviewees", "reviewers", "settings")),
        ("resend", set_up.transfer_id, ("relationships", "reviewees", "reviewers", "settings")),
    ]


def test_a_draft_exercise_s_gate_takes_no_step() -> None:
    """A draft exercise has no gate pages, so its card's route is not
    found (`_gate_or_404`): nothing is set up before it is published."""
    got = _client().post(
        "/applydesk/operator/exercises/c4xh2ndv6s/evaluations/g1/rr",
        json={"step": "set_up", "revision": 0, "name": "A draft", "code": "SIS-g1"},
    )
    assert got.status_code == 404
