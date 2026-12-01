"""Dossiers' *Lock* saves (segment AD2H rung 4): the cells changed since
*Unlock* are kept in one transaction behind the grid's revision
(`cells.save`, `POST …/dossiers/cells`); a stale page, a fixed gate, an
unreached cell and an unknown value are refused with nothing written."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from applydesk import cells, db, locks, stages
from applydesk.models import AuditEvent, GateEntry, OutcomeDecision
from applydesk.tests._host import host_with

pytestmark = pytest.mark.usefixtures("applydesk_db")

MODEL = "wa9juxbc2t"
URL = f"/applydesk/operator/exercises/{MODEL}/dossiers/cells"


def _client() -> TestClient:
    return TestClient(host_with(("applydesk",))[0], follow_redirects=False)


def _row(o1: str) -> stages.Row:
    """The model's first submitted row whose Shortlisting is ``o1``."""
    return next(
        r for r in stages.plan_of(MODEL).rows if r.cells.get("o1", stages.Cell("")).value == o1
    )


def _count(model: type) -> int:
    session = db.new_session()
    try:
        return len(session.scalars(select(model)).all())
    finally:
        session.close()


def test_a_lock_saves_its_cells_and_moves_the_revision() -> None:
    client = _client()
    row = _row("Interview")
    before = cells.revision(MODEL)
    reply = client.post(
        URL,
        json={
            "revision": before,
            "cells": [{"row": row.dossier.key, "key": "o2", "value": "Selected", "how": "hand"}],
        },
    )
    assert reply.status_code == 200, reply.text
    assert reply.json() == {"revision": before + 1} and cells.revision(MODEL) == before + 1
    after = next(r for r in stages.plan_of(MODEL).rows if r.dossier.key == row.dossier.key)
    assert after.cells["o2"].value == "Selected" and after.cells["o2"].by_hand
    assert after.cells["o2"].note == "Set by hand"
    session = db.new_session()
    try:
        event = session.scalars(
            select(AuditEvent).where(AuditEvent.event_type == "cell.saved")
        ).one()
        assert event.detail["counts"] == {"gates": 0, "outcomes": 1}
    finally:
        session.close()
    # Pending clears it again, by a rule this time.
    cleared = client.post(
        URL,
        json={
            "revision": before + 1,
            "cells": [{"row": row.dossier.key, "key": "o2", "value": "Pending", "how": "rule"}],
        },
    )
    assert cleared.status_code == 200
    again = next(r for r in stages.plan_of(MODEL).rows if r.dossier.key == row.dossier.key)
    assert again.cells["o2"].value == "Pending" and not again.cells["o2"].by_hand


def test_a_stale_page_is_refused_and_nothing_is_written() -> None:
    client = _client()
    row = _row("Interview")
    decisions = _count(OutcomeDecision)
    change = {"row": row.dossier.key, "key": "o2", "value": "Selected", "how": "hand"}
    reply = client.post(URL, json={"revision": cells.revision(MODEL) + 5, "cells": [change]})
    assert reply.status_code == 409
    assert "saved since this page opened" in reply.json()["error"]
    assert _count(OutcomeDecision) == decisions


@pytest.mark.parametrize(
    ("o1", "key", "value", "said"),
    [
        ("Interview", "g1", "Not entered", "is fixed"),  # its session has opened
        ("Not shortlisted", "o2", "Selected", "does not reach"),
        ("Interview", "o2", "Hired", "is not a value of"),
        ("Interview", "g3", "Maybe", "is not a value of"),
        ("Interview", "zz", "Entered", "has moved on"),
    ],
)
def test_a_cell_the_grid_cannot_take_is_refused(o1: str, key: str, value: str, said: str) -> None:
    client = _client()
    row = _row(o1)
    entries, decisions = _count(GateEntry), _count(OutcomeDecision)
    before = cells.revision(MODEL)
    good = {"row": _row("Interview").dossier.key, "key": "o2", "value": "Selected", "how": "hand"}
    bad = {"row": row.dossier.key, "key": key, "value": value, "how": "hand"}
    reply = client.post(URL, json={"revision": before, "cells": [good, bad]})
    assert reply.status_code == 409, reply.text
    assert said in reply.json()["error"]
    # One refused, none kept.
    assert (_count(GateEntry), _count(OutcomeDecision), cells.revision(MODEL)) == (
        entries,
        decisions,
        before,
    )


def test_a_change_that_reaches_a_cell_lets_it_be_set(monkeypatch: pytest.MonkeyPatch) -> None:
    """Shortlisted and selected in one Lock: the second cell is reached by
    the first change, as the grid would draw it."""
    monkeypatch.setattr(locks, "cells_lock", lambda e, g: locks.OPEN)
    client = _client()
    row = _row("Not shortlisted")
    key = row.dossier.key
    reply = client.post(
        URL,
        json={
            "revision": cells.revision(MODEL),
            "cells": [
                {"row": key, "key": "o1", "value": "Re-appointment", "how": "csv"},
                {"row": key, "key": "o2", "value": "Selected", "how": "rule"},
                {"row": key, "key": "g1", "value": "—", "how": "hand"},
            ],
        },
    )
    assert reply.status_code == 200, reply.text
    after = next(r for r in stages.plan_of(MODEL).rows if r.dossier.key == key)
    assert after.cells["o1"].value == "Re-appointment" and after.cells["o1"].by_hand  # a CSV's
    assert after.cells["o2"].value == "Selected" and not after.cells["o2"].by_hand
    assert after.cells["g1"].value == stages.NO_STATUS  # cleared


def test_a_malformed_lock_is_refused() -> None:
    client = _client()
    for bad in (
        {"revision": 0, "cells": {}},
        {"revision": "0", "cells": []},
        {"revision": True, "cells": []},
        {"revision": 0, "cells": [{"row": "a", "key": "o1", "value": "x"}]},
        {"revision": 0, "cells": [["a", "o1", "x", "hand"]]},
    ):
        assert client.post(URL, json=bad).status_code == 400, bad
    reply = client.post(URL, content=b"{}", headers={"content-type": "text/plain"})
    assert reply.status_code == 415


def test_the_page_carries_its_revision_and_no_placeholder() -> None:
    page = _client().get(f"/applydesk/operator/exercises/{MODEL}/dossiers")
    assert page.status_code == 200
    assert f'data-ap-rev="{cells.revision(MODEL)}"' in page.text
    assert "data-ap-cells-url=" in page.text
    assert "are not saved, and a reload restores the sample" not in page.text


def test_an_outcome_s_blank_clears_it_as_pending_does() -> None:
    """The page's *—* on an outcome sends no value: it clears the cell
    rather than refusing the Lock (Codex on #4345)."""
    client = _client()
    row = _row("Interview")
    reply = client.post(
        URL,
        json={
            "revision": cells.revision(MODEL),
            "cells": [{"row": row.dossier.key, "key": "o1", "value": "", "how": "hand"}],
        },
    )
    assert reply.status_code == 200, reply.text
    after = next(r for r in stages.plan_of(MODEL).rows if r.dossier.key == row.dossier.key)
    assert after.cells["o1"].value == "Pending"
