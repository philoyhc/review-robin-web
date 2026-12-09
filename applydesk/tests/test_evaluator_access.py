"""Segment AD5: an evaluator opens the dossiers they are paired with at a
gate from the gate's send until its results are in (rulings 9, 27, 79;
author, 2026-12-09); its exercise's operators open every dossier; each
evaluator view is audited. The samples' gates are seeded in each state:
`k7mfr3pq8z` (blind) holds its g1 opened, g2 closed, g3 detached;
`wa9juxbc2t`'s g1 and g2 have their results in, its g3 is not sent."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from applydesk import db, evaluators, gate, routes_me, sample_data
from applydesk.models import AuditEvent
from applydesk.tests._host import host_with
from cordware.identity import Identity

pytestmark = pytest.mark.usefixtures("applydesk_db")

BLIND = "k7mfr3pq8z"
PRIYA = "priya.rao@example.edu"
HERS = "t8nv4hzm2c"
OPEN = "wa9juxbc2t"


def _as(monkeypatch: pytest.MonkeyPatch, email: str, *, operator: bool = False) -> TestClient:
    """A client signed in as ``email``, who operates no exercise unless
    ``operator``."""
    who = Identity(principal_id=f"o-{email}", email=email, name=email, tenant_id="t")
    monkeypatch.setattr(gate, "current_identity", lambda request: who)
    monkeypatch.setattr(routes_me, "current_identity", lambda request: who)
    if not operator:
        monkeypatch.setattr(routes_me, "operates", lambda request, public_id: False)
    return TestClient(host_with(("applydesk",))[0], follow_redirects=False)


def _page(client: TestClient, exercise: str, dossier: str) -> int:
    return client.get(f"/applydesk/me/exercises/{exercise}/dossiers/{dossier}").status_code


def _viewed() -> list[dict[str, object]]:
    session = db.new_session()
    try:
        return [
            dict(e.detail)
            for e in session.scalars(
                select(AuditEvent).where(AuditEvent.event_type == "dossier.viewed")
            )
        ]
    finally:
        session.close()


def _exercise(public_id: str) -> sample_data.Exercise:
    return next(e for e in sample_data.EXERCISES if e.public_id == public_id)


def test_a_paired_evaluator_opens_their_dossier_and_it_is_audited(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = _as(monkeypatch, PRIYA.upper())  # any case
    got = client.get(f"/applydesk/me/exercises/{BLIND}/dossiers/{HERS}")
    assert got.status_code == 200
    assert "Redacted" in got.text  # blind, as before
    [event] = _viewed()
    assert event["context"] == {"dossier": HERS, "gates": "g1, g2, g3", "by": PRIYA}
    refs = event["refs"]
    assert isinstance(refs, dict) and "dossier_id" in refs


def test_a_dossier_not_paired_with_them_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    """An evaluator paired at a gate, asking for another dossier of it.
    `wa9juxbc2t`'s g3 is paired but not sent: counted as open here."""
    from applydesk import stages

    monkeypatch.setattr(evaluators, "OPEN_STATES", evaluators.OPEN_STATES | {""})
    g3 = next(
        c for c in stages.plan_of(OPEN).columns if isinstance(c, stages.Gate) and c.key == "g3"
    )
    rows, _ = stages.assignments(OPEN, g3)
    pairs = [p for p in stages.pairs_of(rows) if p.email]
    email = pairs[0].email
    mine = {p.of.dossier.public_id for p in pairs if p.email == email}
    other = next(p.of.dossier.public_id for p in pairs if p.of.dossier.public_id not in mine)
    client = _as(monkeypatch, email)
    assert _page(client, OPEN, sorted(mine)[0]) == 200
    assert _page(client, OPEN, other) == 404


def test_someone_paired_nowhere_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    client = _as(monkeypatch, "stranger@example.edu")
    assert _page(client, BLIND, HERS) == 404


def _identity(email: str) -> Identity:
    return Identity(principal_id=f"o-{email}", email=email, name=email, tenant_id="t")


def test_outside_the_window_it_is_refused() -> None:
    """Results in (`wa9juxbc2t` g1, g2) or not yet sent (its g3): no gate
    of that exercise admits its evaluators."""
    exercise = _exercise(OPEN)
    assert evaluators.reviewing(exercise, _identity("divya.petrova@example.edu")) == ()
    assert evaluators.reviewing(exercise, _identity("hana.ito@example.edu")) == ()


def test_each_open_state_admits() -> None:
    """Opened, closed and detached are all in the window."""
    found = evaluators.reviewing(_exercise(BLIND), _identity(PRIYA))
    assert [r.gate.key for r in found] == ["g1", "g2", "g3"]
    assert evaluators.gates_for(_exercise(BLIND), _identity(PRIYA), HERS) == ("g1", "g2", "g3")


def test_an_identity_with_no_address_is_paired_with_nothing() -> None:
    nobody = Identity(principal_id="x", email=None, name="X", tenant_id="t")
    assert evaluators.reviewing(_exercise(BLIND), nobody) == ()
    assert evaluators.reviewing(_exercise(BLIND), None) == ()


def test_an_operator_opens_every_dossier_unaudited(monkeypatch: pytest.MonkeyPatch) -> None:
    client = _as(monkeypatch, "operator@example.edu", operator=True)
    monkeypatch.setattr(routes_me, "operates", lambda request, public_id: True)
    assert _page(client, OPEN, "p3bd7kq2wx") == 200
    assert _viewed() == []


def test_a_upn_or_mail_matches_as_the_email_does() -> None:
    """Review Robin matches by address; so does the pairing, by any of the
    identity's UPN, mail and email."""
    other = "other@example.edu"
    by_upn = Identity(principal_id="o-p", email=other, name="P", tenant_id="t", upn=PRIYA)
    by_mail = Identity(principal_id="o-p", email=other, name="P", tenant_id="t", mail=PRIYA.upper())
    for who in (by_upn, by_mail):
        assert evaluators.gates_for(_exercise(BLIND), who, HERS) == ("g1", "g2", "g3")


def test_audit_rows_count_one_per_view(monkeypatch: pytest.MonkeyPatch) -> None:
    client = _as(monkeypatch, PRIYA)
    for _ in range(2):
        assert _page(client, BLIND, HERS) == 200
    session = db.new_session()
    try:
        n = session.scalar(
            select(func.count())
            .select_from(AuditEvent)
            .where(AuditEvent.event_type == "dossier.viewed")
        )
    finally:
        session.close()
    assert n == 2


def test_a_paired_evaluator_s_page_lists_their_dossiers(monkeypatch: pytest.MonkeyPatch) -> None:
    """Rung 4: the Dossiers to review card, each gate in its window and its
    dossiers linked; a blind exercise names nobody."""
    client = _as(monkeypatch, PRIYA)
    page = client.get(f"/applydesk/me/exercises/{BLIND}")
    assert page.status_code == 200
    assert "data-me-review" in page.text
    assert f'/applydesk/me/exercises/{BLIND}/dossiers/{HERS}"' in page.text
    assert page.text.count('class="me-review-gate"') == 3
    for r in evaluators.reviewing(_exercise(BLIND), _identity(PRIYA)):
        for d in r.dossiers:
            assert d.name not in page.text  # blind


def test_no_card_for_one_who_reviews_nothing_here(monkeypatch: pytest.MonkeyPatch) -> None:
    client = TestClient(host_with(("applydesk",))[0], follow_redirects=False)
    page = client.get(f"/applydesk/me/exercises/{OPEN}")
    assert page.status_code == 200 and "data-me-review" not in page.text


def test_a_stranger_does_not_reach_an_exercise_by_reviewing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The card admits only an evaluator; who else reaches the page is
    AD4A's rule, unchanged."""
    from applydesk import participant

    client = _as(monkeypatch, "stranger@example.edu")
    monkeypatch.setattr(participant, "may_see", lambda person_id, e: False)
    assert client.get(f"/applydesk/me/exercises/{BLIND}").status_code == 404
    client = _as(monkeypatch, PRIYA)
    assert client.get(f"/applydesk/me/exercises/{BLIND}").status_code == 200


def test_the_lobby_lists_an_exercise_an_evaluator_reviews(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = _as(monkeypatch, PRIYA)
    lobby = client.get("/applydesk/me").text
    pill = f'href="/applydesk/me/exercises/{BLIND}" data-me-pill>Dossiers to review'
    assert pill in lobby
    # Distinct dossiers: hers are paired at three gates, counted once each.
    n = len(
        {
            d.public_id
            for r in evaluators.reviewing(_exercise(BLIND), _identity(PRIYA))
            for d in r.dossiers
        }
    )
    assert f'{pill} <span class="mp-st">· {n}</span>' in lobby
    assert evaluators.counts(sample_data.EXERCISES, _identity(PRIYA))[BLIND] == n
