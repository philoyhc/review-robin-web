"""Segment AD3 rung 8: a draft exercise's gates read on Evaluations once
saved (ruling 60), and each downloaded file audited (`downloads`)."""

from __future__ import annotations

import csv
import io
import json
import zipfile
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from applydesk import db, downloads, handoff, stages
from applydesk.models import AuditEvent
from applydesk.tests._host import host_with

pytestmark = pytest.mark.usefixtures("applydesk_db")

LOBBY = "/applydesk/operator/exercises"
EX = "wa9juxbc2t"
DRAFT = "c4xh2ndv6s"  # a draft exercise with one gate


def _client() -> TestClient:
    return TestClient(host_with(("applydesk",))[0], follow_redirects=False)


def _gate() -> stages.Gate:
    return next(c for c in stages.plan_of(DRAFT).columns if isinstance(c, stages.Gate))


def _downloads() -> list[AuditEvent]:
    session = db.new_session()
    try:
        return list(
            session.scalars(
                select(AuditEvent)
                .where(AuditEvent.event_type == "exercise.file_downloaded")
                .order_by(AuditEvent.id)
            )
        )
    finally:
        session.close()


def _last() -> dict[str, Any]:
    event = _downloads()[-1]
    assert event.actor_id is not None
    return dict(event.detail or {})


# --- A draft's gates ---------------------------------------------------------


def test_a_draft_s_gates_show_on_evaluations_to_read() -> None:
    client, gate = _client(), _gate()
    page = client.get(f"{LOBBY}/{DRAFT}/evaluations").text
    assert f'data-gate="{gate.key}"' in page and "data-ev-draft" in page
    assert f"/evaluations/{gate.key}" in client.get(f"{LOBBY}/{DRAFT}/process").text
    of_it = client.get(f"{LOBBY}/{DRAFT}/evaluations/{gate.key}").text
    assert "The exercise is a draft: this page is to read until it is published." in of_it
    setup = of_it.partition('data-rr-act="setup"')[2].partition(">")[0]
    assert "disabled" in setup and "Once the exercise is published" in setup
    # No script turns its controls on, and no file is offered.
    assert 'id="rr-data"' not in of_it and 'id="ev-data"' not in of_it
    assert "data-rr-file=" not in of_it


def test_a_draft_s_gate_refuses_every_change_and_file() -> None:
    client, at = _client(), f"{LOBBY}/{DRAFT}/evaluations/{_gate().key}"
    pairs = client.post(f"{at}/pairs", json={"op": "add", "revision": 0})
    assert pairs.status_code == 409 and pairs.json()["key"] == "draft"
    step = {"step": "set_up", "revision": 0, "name": "N", "code": "C"}
    assert client.post(f"{at}/rr", json=step).status_code == 404
    assert client.get(f"{at}/reviewers.csv").status_code == 404
    assert _downloads() == []


# --- Downloads ------------------------------------------------------------------


def test_each_extract_is_audited_with_its_rows() -> None:
    client = _client()
    for file, query, named in (
        ("applications.csv", "", True),
        ("outcomes.csv", "?applicants=ids", False),
        ("outcomes.csv", "?applicants=names", True),
        ("alias_key.csv", "", True),
        ("gate_g1.csv", "", False),
        ("gates.zip", "", False),
        ("setup.zip", "?carries=form,panels", False),
        ("all.zip", "?carries=gates&applicants=ids", False),
        ("all.zip", "?carries=setup&applicants=names", False),
        ("all.zip", "?carries=applications,gates&applicants=ids", True),
    ):
        reply = client.get(f"{LOBBY}/{EX}/extract/{file}{query}")
        assert reply.status_code == 200, file
        said = _last()
        assert said["exercise_public_id"] == EX
        assert (said["context"]["file"], said["context"]["named"]) == (file, named), query
        if file.endswith(".csv"):
            rows = len(list(csv.reader(io.StringIO(reply.content.decode("utf-8-sig"))))) - 1
        else:
            with zipfile.ZipFile(io.BytesIO(reply.content)) as z:
                rows = sum(
                    len(list(csv.reader(io.StringIO(z.read(n).decode("utf-8-sig"))))) - 1
                    for n in z.namelist()
                    if n != "manifest.csv"
                )
        assert said["counts"] == {"rows": rows} and rows > 0, file
    assert _last()["context"]["carries"] == "applications, gates"
    assert len(_downloads()) == 10


def test_a_gate_s_files_are_audited_and_nothing_they_hold_is() -> None:
    client = _client()
    for kind in handoff.KINDS:
        assert client.get(f"{LOBBY}/{EX}/evaluations/g1/{kind}.csv").status_code == 200
        said = _last()
        assert said["context"]["gate"] == "g1" and said["context"]["file"] == f"{kind}.csv"
        assert "@" not in json.dumps(said)
    assert len(_downloads()) == len(handoff.KINDS)


def test_a_file_that_is_not_there_is_not_audited() -> None:
    client = _client()
    assert client.get(f"{LOBBY}/{EX}/extract/nothing.csv").status_code == 404
    assert client.get(f"{LOBBY}/{EX}/extract/gate_g99.csv").status_code == 404
    assert _downloads() == []


def test_rows_leave_the_header_out() -> None:
    assert downloads.rows_in(b'\xef\xbb\xbfa,b\r\n1,"x\r\ny"\r\n') == 1
    assert downloads.rows_in(b'a\r\n"say ""x""\r\n' + b"y" * 200_000 + b'"\r\n2\r\n') == 2
    assert downloads.rows_in(b"a,b\r\n") == 0 == downloads.rows_in(b"")
