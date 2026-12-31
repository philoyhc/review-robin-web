"""Changing results people can already read (segment AD7A, R4 to R6): a
correction and a withdrawal each need a reason and keep what was shown, the
applicant is told, and Process cannot change a released outcome's values."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update

from applydesk import cells, clock, db, locks, process_store, results, sample_data, stages
from applydesk.models import Exercise, Outcome, OutcomeRelease
from applydesk.tests._host import host_with
from applydesk.tests.test_pages import (
    _sign_in_as_the_applicant,  # pyright: ignore[reportPrivateUsage]  -- the sample's applicant
)

pytestmark = pytest.mark.usefixtures("applydesk_db")

MODEL = "wa9juxbc2t"
APP, DOSSIER = "m3qx8vkt2n", "p3bd7kq2wx"  # Re-appointment at o1, released 6 Nov
URL = f"/applydesk/operator/exercises/{MODEL}/dossiers/cells"
ME = f"/applydesk/me/exercises/{MODEL}"


@pytest.fixture(autouse=True)
def _emails_written(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(locks, "release_lock", lambda e, o: locks.OPEN)


@pytest.fixture
def client() -> TestClient:
    return TestClient(host_with(("applydesk",))[0])


def _at(monkeypatch: pytest.MonkeyPatch, day: int, hour: int = 1) -> None:
    """A day in December 2026, ``hour`` in UTC: eight behind Singapore."""
    now = datetime(2026, 12, day, hour, tzinfo=UTC)
    monkeypatch.setattr(clock, "moment", lambda zone, sample=False: now)


def _set(value: str) -> list[dict[str, str]]:
    row = stages.row_of(stages.plan_of(MODEL), APP)
    assert row is not None
    return [{"row": row.dossier.key, "key": "o1", "value": value, "how": "hand"}]


def _lock(
    changed: list[dict[str, str]] | None = None,
    releases: list[dict[str, Any]] | None = None,
    reason: str = "",
    texts: list[dict[str, str]] | None = None,
) -> Any:
    return TestClient(host_with(("applydesk",))[0]).post(
        URL,
        json={
            "revision": cells.revision(MODEL),
            "cells": changed or [],
            "releases": releases or [],
            "reason": reason,
            "texts": texts or [],
        },
    )


def _o1(**over: str) -> results.Result:
    found = {r.label: r for r in results.mine(MODEL, APP)}["Shortlisting"]
    assert found == results.Result("Shortlisting", **over)
    return found


def _as_the_applicant(client: TestClient) -> list[str]:
    """The applicant's exercise page and application page."""
    with pytest.MonkeyPatch.context() as patch:
        _sign_in_as_the_applicant(client, patch)
        return [client.get(path).text for path in (ME, f"{ME}/applications/{APP}")]


def _kept() -> list[tuple[str, str, str, str]]:
    return [(b.value, b.kind, b.shown_until, b.reason) for b in results.before(MODEL, DOSSIER)]


def test_a_correction_needs_a_reason_and_keeps_the_earlier_result(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    _o1(value="Re-appointment", released="6 Nov")
    _at(monkeypatch, 1)
    for blank in ("", "  "):
        reply = _lock(_set("Interview"), reason=blank)
        assert reply.status_code == 409 and "changes 1 released result," in reply.json()["error"]
    assert _kept() == []
    assert _lock(_set("Interview"), reason=" Typed in the wrong row ").status_code == 200
    _o1(value="Interview", corrected="1 Dec 2026, 09:00")
    assert _kept() == [
        ("Re-appointment", "Corrected", "1 Dec 2026, 09:00", "Typed in the wrong row")
    ]
    # Operators read what it said, who changed it and why; the applicant
    # reads that it was corrected, and neither the earlier result nor why.
    page = client.get(f"/applydesk/operator/exercises/{MODEL}/dossiers/{DOSSIER}").text
    assert "Earlier results" in page and "Typed in the wrong row" in page
    for text in _as_the_applicant(client):
        assert "Corrected 1 Dec 2026, 09:00" in text and "<strong>Interview</strong>" in text
        assert "<strong>Re-appointment</strong>" not in text and "wrong row" not in text
    # Changed back later, it is a second correction.
    _at(monkeypatch, 2)
    assert _lock(_set("Re-appointment"), reason="Right the first time").status_code == 200
    _o1(value="Re-appointment", corrected="2 Dec 2026, 09:00")
    assert [k[0] for k in _kept()] == ["Interview", "Re-appointment"]
    assert results.before(MODEL, DOSSIER)[0].shown_from == "1 Dec 2026, 09:00"


def test_a_value_put_back_before_lock_is_no_correction(monkeypatch: pytest.MonkeyPatch) -> None:
    """Its cell is sent, dated today; what the applicant reads stands."""
    _at(monkeypatch, 1)
    assert _lock(_set("Re-appointment")).status_code == 200
    _o1(value="Re-appointment", released="6 Nov")
    assert _kept() == []


def test_one_cleared_reads_as_withdrawn_until_it_is_set_again(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    _at(monkeypatch, 1)
    assert _lock(_set("Pending")).status_code == 409
    assert _lock(_set("Pending"), reason="Decided too early").status_code == 200
    _o1(withdrawn="1 Dec 2026")
    assert _kept() == [("Re-appointment", "Withdrawn", "1 Dec 2026, 09:00", "Decided too early")]
    for text in _as_the_applicant(client):
        assert "This result was withdrawn on 1 Dec 2026." in text
        assert "ra-recruitment@example.edu" in text and "too early" not in text
    # Nothing shows, so setting it needs no reason. The same result reads as
    # released on the new day; another, as corrected.
    _at(monkeypatch, 2)
    assert _lock(_set("Re-appointment")).status_code == 200
    _o1(value="Re-appointment", released="2 Dec")
    assert _lock(_set("Pending"), reason="Again").status_code == 200
    _at(monkeypatch, 3)
    assert _lock(_set("Interview")).status_code == 200
    _o1(value="Interview", corrected="3 Dec 2026, 09:00")


def test_a_release_withdrawn_says_so_until_it_is_made_again(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _at(monkeypatch, 1)
    off = {"key": "o1", "on": False}
    reply = _lock(releases=[off])
    assert reply.status_code == 409 and "a reason for withdrawing" in reply.json()["error"]
    assert _lock(releases=[off | {"reason": "Wrong list"}]).status_code == 200
    _o1(withdrawn="1 Dec 2026")
    assert _kept() == [("Re-appointment", "Withdrawn", "1 Dec 2026, 09:00", "Wrong list")]
    # Every applicant whose result was showing, and nobody else.
    plan = stages.plan_of(MODEL)
    o1 = next(c for c in plan.columns if c.key == "o1")
    assert isinstance(o1, stages.Outcome)
    for row in plan.rows:
        shown = [r for r in results.mine(MODEL, row.dossier.key) if r.label == o1.label]
        assert bool(shown) == (row.cells["o1"].value in o1.values), row.dossier.key
    # Set to a time, it stays withdrawn until then.
    again = {"key": "o1", "on": True, "opens": "2026-12-05T09:00"}
    assert _lock(releases=[again]).status_code == 200
    _o1(withdrawn="1 Dec 2026")
    _at(monkeypatch, 5)
    _o1(value="Re-appointment", released="5 Dec")


def test_an_outcome_removed_once_withdrawn_still_says_so(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Its applicant read a result there (Codex on #4572)."""
    _at(monkeypatch, 1)
    off = {"key": "o1", "on": False, "reason": "Too early"}
    assert _lock(releases=[off]).status_code == 200
    session = db.new_session()
    try:
        exercise = select(Exercise.id).where(Exercise.public_id == MODEL).scalar_subquery()
        session.execute(
            update(Outcome)
            .where(Outcome.exercise_id == exercise, Outcome.key == "o1")
            .values(retired_at=datetime(2026, 12, 1, 2, tzinfo=UTC))
        )
        session.commit()
    finally:
        session.close()
    assert "o1" not in {c.key for c in stages.plan_of(MODEL).columns}
    _o1(withdrawn="1 Dec 2026")
    for text in _as_the_applicant(client):
        assert "This result was withdrawn on 1 Dec 2026." in text


def test_one_changed_while_withdrawn_reads_corrected_when_released_again(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _at(monkeypatch, 1)
    off = {"key": "o1", "on": False, "reason": "Wrong list"}
    # Withdrawn and changed in one Lock: the withdrawal's reason covers it.
    assert _lock(_set("Interview"), [off]).status_code == 200
    assert _kept() == [("Re-appointment", "Withdrawn", "1 Dec 2026, 09:00", "Wrong list")]
    _at(monkeypatch, 4)
    assert _lock(releases=[{"key": "o1", "on": True}]).status_code == 200
    _o1(value="Interview", corrected="4 Dec 2026, 09:00")


def test_a_release_taken_off_before_it_opened_was_never_shown(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    timed = {"key": "o2", "on": True, "opens": "2026-12-05T09:00"}
    assert _lock(releases=[timed]).status_code == 200
    assert _lock(releases=[{"key": "o2", "on": False}]).status_code == 200
    _at(monkeypatch, 6)
    assert [r.label for r in results.mine(MODEL, APP)] == ["Shortlisting"]
    assert _kept() == []


def test_one_first_set_after_the_release_shows_from_then(monkeypatch: pytest.MonkeyPatch) -> None:
    _at(monkeypatch, 1)
    assert _lock(releases=[{"key": "o2", "on": True}]).status_code == 200
    _at(monkeypatch, 3)
    cell = _set("Selected")[0] | {"key": "o2"}
    assert _lock([cell]).status_code == 200
    found = {r.label: r for r in results.mine(MODEL, APP)}["Selection"]
    assert found == results.Result("Selection", "Selected", released="3 Dec")


def _process(change: Any, status: str = "Draft") -> None:
    """Process saved with ``change`` made to o1, its stage reverted first."""
    session = db.new_session()
    try:
        built = tuple(
            replace(
                st,
                status=status,
                columns=tuple(change(c) if c.key == "o1" else c for c in st.columns),
            )
            if any(c.key == "o1" for c in st.columns)
            else st
            for st in stages.plan_of(MODEL).stages
        )
        process_store.save(session, MODEL, built, process_store.revision(MODEL), None)
        session.commit()
    finally:
        session.close()


def _values(o: stages.Outcome, *pairs: tuple[str, str]) -> stages.Outcome:
    return replace(o, values=tuple(v for v, _ in pairs), value_keys=tuple(k for _, k in pairs))


def test_a_released_outcome_keeps_its_values_on_process(monkeypatch: pytest.MonkeyPatch) -> None:
    """R6. Before it, a value retyped on a reverted stage took the result
    off every applicant's page with nothing said."""
    o1 = next(c for c in stages.plan_of(MODEL).columns if c.key == "o1")
    assert isinstance(o1, stages.Outcome)
    held = list(zip(o1.values, o1.value_keys, strict=True))
    rest, last = held[:-1], held[-1]
    reader = next(r for r in stages.plan_of(MODEL).rows if r.cells["o1"].value == last[0])
    shown = results.mine(MODEL, reader.dossier.key)
    assert shown
    for pairs in (
        [*rest, ("Unsuccessful", "")],  # retyped, as a value of its own
        [*rest, ("Unsuccessful", last[1])],  # renamed
        rest,  # removed
        [last, *rest],  # reordered
        [("New", ""), *held],  # one put before them
    ):
        with pytest.raises(process_store.Refused) as why:
            _process(lambda c, pairs=pairs: _values(c, *pairs))
        assert why.value.key == "released"
    _process(lambda c: _values(c, *held, ("Reserve", "")))
    assert results.mine(MODEL, reader.dossier.key) == shown
    # Withdrawn, they are Process's again.
    _at(monkeypatch, 1)
    off = {"key": "o1", "on": False, "reason": "Renaming"}
    assert _lock(releases=[off]).status_code == 200
    _process(lambda c: _values(c, *rest, ("Unsuccessful", last[1])))


def test_a_result_only_evaluators_read_tells_the_applicant_nothing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Withdrawn or corrected, it was never theirs to read."""
    _at(monkeypatch, 1)
    session = db.new_session()
    try:
        for release in session.scalars(
            select(OutcomeRelease).where(OutcomeRelease.audience == "applicants")
        ):
            release.audience = "reviewers"
        session.commit()
    finally:
        session.close()
    assert _lock(_set("Interview")).status_code == 409
    assert _lock(_set("Interview"), reason="Wrong row").status_code == 200
    # A note is applicants' to read, so one set here corrects nothing.
    before = _kept()
    assert _lock(texts=_said("For later")).status_code == 200
    assert _kept() == before
    assert cells.texts_of(MODEL) == {(DOSSIER, "o1"): cells.Texts("For later")}
    assert _lock(_set("Pending"), reason="Again").status_code == 200
    assert [k[1] for k in _kept()] == ["Withdrawn", "Corrected"]
    assert "Shortlisting" not in {r.label for r in results.mine(MODEL, APP)}


def test_the_default_help_contact_is_named_too(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    _at(monkeypatch, 1)
    assert _lock(_set("Pending"), reason="Too early").status_code == 200
    session = db.new_session()
    try:
        session.execute(
            update(Exercise).where(Exercise.public_id == MODEL).values(help_contact=None)
        )
        session.commit()
    finally:
        session.close()
    for text in _as_the_applicant(client):
        assert f"mailto:{sample_data.DEFAULT_HELP_CONTACT}" in text


def _said(note: str = "", next_steps: str = "", key: str = "o1") -> list[dict[str, str]]:
    return [{"row": APP, "key": key, "note": note, "next": next_steps}]


def test_a_note_and_next_steps_are_read_under_the_result(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R7: on a released result they are a correction; the applicant and
    operators read them, evaluators never do."""
    _at(monkeypatch, 1)
    texts = _said("Well done.\r\n<b>Two</b> rooms left.  ", "Reply by Friday.")
    reply = _lock(texts=texts)
    assert reply.status_code == 409 and "changes 1 released result," in reply.json()["error"]
    assert cells.texts_of(MODEL) == {}
    assert _lock(texts=texts, reason="To help them").status_code == 200
    note = "Well done.\n<b>Two</b> rooms left."
    _o1(
        value="Re-appointment",
        corrected="1 Dec 2026, 09:00",
        note=note,
        next_steps="Reply by Friday.",
    )
    for text in _as_the_applicant(client):
        assert "Well done.\n&lt;b&gt;Two&lt;/b&gt; rooms left." in text
        assert "Reply by Friday." in text and "To help them" not in text
    operators = f"/applydesk/operator/exercises/{MODEL}/dossiers"
    for path in (operators, f"{operators}/{DOSSIER}"):
        assert "Reply by Friday." in client.get(path).text
    seen = client.get(f"/applydesk/me/exercises/{MODEL}/dossiers/{DOSSIER}")
    assert seen.status_code == 200 and "Aisha Bello" in seen.text
    assert "Reply by Friday." not in seen.text and "Well done." not in seen.text
    # Changed again: what it said is kept, for operators.
    _at(monkeypatch, 2)
    assert _lock(texts=_said("", "Reply by Monday."), reason="Later").status_code == 200
    _o1(value="Re-appointment", corrected="2 Dec 2026, 09:00", next_steps="Reply by Monday.")
    kept = results.before(MODEL, DOSSIER)
    assert [(b.value, b.note, b.next_steps, b.kind) for b in kept] == [
        ("Re-appointment", note, "Reply by Friday.", "Corrected"),
        ("Re-appointment", "", "", "Corrected"),
    ]
    assert "Reply by Friday." in client.get(f"{operators}/{DOSSIER}").text
    # A text sent as it stands changes nothing, so it needs no reason.
    assert _lock(texts=_said("", " Reply by Monday. ")).status_code == 200
    assert len(results.before(MODEL, DOSSIER)) == 2


def test_a_text_on_a_result_not_shown_is_kept_and_shown_to_nobody(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """One on *Pending*, which has no decision to hang on; a value cleared
    keeps its texts, and both blank clears them."""
    _at(monkeypatch, 1)
    assert _lock(texts=_said("Soon", key="o2")).status_code == 200
    assert cells.texts_of(MODEL) == {(DOSSIER, "o2"): cells.Texts("Soon")}
    assert "Selection" not in {r.label for r in results.mine(MODEL, APP)}
    assert _lock(_set("Pending"), reason="Too early").status_code == 200
    assert _lock(texts=_said("Ready now")).status_code == 200  # nothing shows: no reason
    _o1(withdrawn="1 Dec 2026")
    _at(monkeypatch, 2)
    # The same value with another text differs from what they last read.
    assert _lock(_set("Re-appointment")).status_code == 200
    _o1(value="Re-appointment", corrected="2 Dec 2026, 09:00", note="Ready now")
    assert _lock(texts=_said(key="o2")).status_code == 200
    assert (DOSSIER, "o2") not in cells.texts_of(MODEL)


def test_a_text_too_long_or_out_of_place_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    _at(monkeypatch, 1)
    assert _lock(texts=_said("x" * 2000, key="o2")).status_code == 200
    reply = _lock(texts=_said("x" * 2001, key="o2"))
    assert reply.status_code == 409 and "longer than 2,000 characters" in reply.json()["error"]
    assert _lock(texts=_said("x", key="g1")).status_code == 409  # a gate has none
    assert _lock(texts=[{"row": "nobody", "key": "o1", "note": "", "next": ""}]).status_code == 409
    assert _lock(texts=[{"row": APP, "key": "o1", "note": "x"}]).status_code == 400
