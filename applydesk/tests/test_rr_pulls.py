"""The Review Robin card's pulls and conclusion saved (segment AD2T rung
5): *Pull results*, *Pull final results* (ruling 57) and *Mark concluded*
(ruling 58) as server POSTs, each moving the gate's stored state and
audited, guarded by the card's revision."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from applydesk import db, review_robin, rr_store, workflow
from applydesk.models import AuditEvent
from applydesk.tests import _rr
from applydesk.tests._host import host_with

pytestmark = pytest.mark.usefixtures("applydesk_db")

K7 = "k7mfr3pq8z"  # Gate 1 opened, Gate 2 closed, Gate 3 detached
WA = "wa9juxbc2t"  # Gate 3 never sent


def _client() -> TestClient:
    return TestClient(host_with(("applydesk",))[0], follow_redirects=False)


def _post(client: TestClient, ex: str, key: str, step: str, revision: int | None = None):
    return client.post(
        f"/applydesk/operator/exercises/{ex}/evaluations/{key}/rr",
        json={
            "step": step,
            "revision": rr_store.card(ex, key).revision if revision is None else revision,
            "name": "",
            "code": "",
        },
    )


def _events(event_type: str) -> list[AuditEvent]:
    session = db.new_session()
    try:
        rows = list(
            session.scalars(
                select(AuditEvent)
                .where(AuditEvent.event_type == event_type)
                .order_by(AuditEvent.id)
            )
        )
        session.expunge_all()
        return rows
    finally:
        session.close()


def test_a_closed_gate_s_final_pull_brings_its_results_in() -> None:
    client = _client()
    assert workflow.gate_sent(K7, "g2")[0] == "Closed"
    got = _post(client, K7, "g2", "pull")
    assert got.status_code == 200, got.json()
    assert got.json()["said"].startswith("Results in (simulated)")
    assert got.json()["reload"] is True
    assert workflow.gate_sent(K7, "g2")[0] == "Results in"
    assert rr_store.kept(K7, "g2").state == "results_in"
    (event,) = _events("gate.pulled")
    assert event.detail["context"] == {"gate": "g2", "from": "closed", "to": "results_in"}
    again = _post(client, K7, "g2", "pull")
    assert again.status_code == 409 and again.json()["key"] == "results_in"


def test_an_open_gate_s_pull_reads_its_progress() -> None:
    got = _post(_client(), K7, "g1", "pull")
    assert got.status_code == 200, got.json()
    assert got.json()["said"] == (
        f"Pulled (simulated): {workflow.gate_sent(K7, 'g1')[1]}; its session is still open."
    )
    assert rr_store.kept(K7, "g1").state == "opened"


def test_a_detached_gate_is_concluded_by_hand_not_pulled() -> None:
    client = _client()
    before = rr_store.kept(K7, "g3")
    assert before.state == "detached"
    pulled = _post(client, K7, "g3", "pull")
    assert pulled.status_code == 409 and pulled.json()["key"] == "detached"
    got = _post(client, K7, "g3", "conclude")
    assert got.status_code == 200, got.json()
    assert got.json()["said"].startswith("Concluded:")
    after = rr_store.kept(K7, "g3")
    # Its results are what was last pulled (ruling 58).
    assert (after.state, after.done) == ("results_in", before.done)
    assert workflow.gate_sent(K7, "g3")[0] == "Results in"
    (event,) = _events("gate.concluded")
    assert event.detail["changes"] == {"rr_state": ["detached", "results_in"]}
    again = _post(client, K7, "g3", "conclude")
    assert again.status_code == 409 and again.json()["key"] == "not_detached"


def test_only_a_detached_gate_is_concluded() -> None:
    got = _post(_client(), K7, "g1", "conclude")
    assert got.status_code == 409 and got.json()["key"] == "not_detached"
    assert rr_store.kept(K7, "g1").state == "opened"


def test_a_gate_never_sent_is_not_pulled_and_a_sent_one_waits_to_open() -> None:
    client = _client()
    got = _post(client, WA, "g3", "pull")
    assert got.status_code == 409 and got.json()["key"] == "not_sent"
    _rr.put(WA, "g3", "sent", share=0.0)
    got = _post(client, WA, "g3", "pull")
    assert got.status_code == 200, got.json()
    # A session the simulated Review Robin never seeded stays unopened.
    assert got.json()["said"] == "Pulled (simulated): its session has not opened yet."
    kept = rr_store.kept(WA, "g3")
    assert kept.state == "sent" and kept.done and not any(kept.done.values())


def test_a_session_reverted_to_draft_is_sent_again(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(review_robin, "pull", lambda *_: review_robin.Report(state="sent", done={}))
    got = _post(_client(), K7, "g1", "pull")
    assert got.status_code == 200, got.json()
    assert got.json()["said"].startswith("Pulled (simulated): its session was reverted")
    assert rr_store.kept(K7, "g1").state == "sent"  # ruling 48


def test_a_stale_card_is_refused() -> None:
    stale = rr_store.card(K7, "g2").revision - 1
    got = _post(_client(), K7, "g2", "pull", revision=stale)
    assert got.status_code == 409 and got.json()["key"] == "stale"
    assert rr_store.kept(K7, "g2").state == "closed"


def test_a_closed_session_reverted_to_draft_is_not_concluded(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A final pull concludes only a session Review Robin still reports
    closed (Codex on #4364): one reverted to draft is sent again."""
    monkeypatch.setattr(review_robin, "pull", lambda *_: review_robin.Report(state="sent", done={}))
    got = _post(_client(), K7, "g2", "pull")
    assert got.status_code == 200, got.json()
    assert got.json()["said"].startswith("Pulled (simulated): its session was reverted")
    assert rr_store.kept(K7, "g2").state == "sent"
