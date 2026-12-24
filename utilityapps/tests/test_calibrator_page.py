"""The Calibrator's page and routes (segment U6 rungs 4 and 5): gated by
its grant, the empty state, loading a file (or refusing it), and the JSON
recalculation. Synthetic data only."""

from __future__ import annotations

import asyncio
import json
import re
from typing import Any

import pytest
from fastapi.testclient import TestClient

from cordware.settings import identity_settings
from utilityapps.calibrator import fileio, routes
from utilityapps.tests._host import host_with

PAGE = "/utilities/calibrator/"
CALC = "/utilities/calibrator/calculate"
H = {"X-Calibrator": "1"}
CSV = b",10,30,60\r\nStudent,Quiz,Essay,Exam\r\nA1,70,65,80\r\nA2,60,62,58\r\nA3,85,80,88\r\n"


@pytest.fixture
def client(utility_db: None) -> TestClient:
    return TestClient(host_with(("utilities",))[0])


def _data(text: str) -> dict[str, Any]:
    match = re.search(r'<script type="application/json" id="cal-data">(.*?)</script>', text, re.S)
    assert match
    return json.loads(match.group(1))


def _body(**over: Any) -> dict[str, Any]:
    body: dict[str, Any] = {
        "marks": [[70, 65, 80], [60, 62, 58], [85, 80, 88]],
        "weights": [10, 30, 60],
        "settings": {"mean": 75, "sd": 8, "lower": 50, "upper": 95, "cutoff": 50, "smoothing": 0.5},
        "tweaks": [],
    }
    body.update(over)
    return body


def test_the_empty_state_takes_a_file(client: TestClient) -> None:
    page = client.get(PAGE)
    assert page.status_code == 200
    assert page.headers["cache-control"] == "no-store"
    text = page.text
    assert '<form method="post" action="/utilities/calibrator/load"' in text
    assert 'name="file" id="cal-file" accept=".xlsx,.csv"' in text
    assert "Row 1 holds the <strong>weights</strong>" in text
    assert 'href="/utilities/calibrator/?sample=1"' in text


def _on_the_loop() -> bool:
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return False
    return True


def test_the_work_runs_off_the_event_loop(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Reading, calculating and writing take seconds at the limits, and the
    loop serves every application on the host."""
    seen: dict[str, bool] = {}

    def watch(module: Any, name: str) -> None:
        real = getattr(module, name)

        def watched(*args: Any, **kwargs: Any) -> Any:
            seen[name] = _on_the_loop()
            return real(*args, **kwargs)

        monkeypatch.setattr(module, name, watched)

    watch(fileio, "parse")
    watch(fileio, "to_xlsx")
    watch(routes, "parse_request")
    watch(routes, "compute")

    page = client.post("/utilities/calibrator/load", files={"file": ("cohort.csv", CSV)})
    data = _data(page.text)
    assert seen == {"parse": False, "compute": False}
    seen.clear()
    assert client.post(CALC, json=_body(), headers=H).status_code == 200
    assert seen == {"parse_request": False, "compute": False}
    seen.clear()
    file = {
        "filename": data["filename"],
        "idHeader": data["idHeader"],
        "ids": data["ids"],
        "columns": data["columns"],
        "weights": data["fileWeights"],
        "carried": data["carried"],
    }
    sent = _body(file=file, format="xlsx")
    export = client.post("/utilities/calibrator/export", json=sent, headers=H)
    assert export.status_code == 200
    assert seen == {"parse_request": False, "compute": False, "to_xlsx": False}


def test_loading_a_csv_answers_the_loaded_page(client: TestClient) -> None:
    page = client.post("/utilities/calibrator/load", files={"file": ("cohort.csv", CSV)})
    assert page.status_code == 200
    data = _data(page.text)
    assert data["ids"] == ["A1", "A2", "A3"]
    assert data["headers"] == ["Quiz", "Essay", "Exam"]
    assert data["weights"] == [10, 30, 60]
    assert data["settings"] == {
        "mean": 75,
        "sd": 8,
        "lower": 50,
        "upper": 95,
        "cutoff": 50,
        "smoothing": 0.5,
    }  # the author's defaults (Q2)
    assert len(data["result"]["rows"]) == 3
    assert "cohort.csv" in page.text and "3 students" in page.text


def test_a_refused_file_lists_its_reasons(client: TestClient) -> None:
    bad = b",1\r\nID,A\r\ns1,absent\r\ns1,70\r\n"
    page = client.post("/utilities/calibrator/load", files={"file": ("c.csv", bad)})
    assert page.status_code == 400
    assert "The file was not loaded." in page.text
    assert "Row 4: the ID s1 is also in row 3." in page.text
    assert "B3" in page.text


def test_no_file_is_refused(client: TestClient) -> None:
    page = client.post("/utilities/calibrator/load", data={"x": "1"})
    assert page.status_code == 400
    assert "Choose a .csv or .xlsx file." in page.text


def test_the_sample_loads(client: TestClient) -> None:
    data = _data(client.get(PAGE, params={"sample": 1}).text)
    assert len(data["ids"]) == 60
    assert data["filename"] == "sample_cohort.xlsx"


def test_the_recalculation(client: TestClient) -> None:
    reply = client.post(CALC, json=_body(), headers=H)
    assert reply.status_code == 200
    assert reply.headers["cache-control"] == "no-store"
    out = reply.json()
    assert set(out) >= {"rows", "figures", "scale", "status", "scale_note", "chart", "diagnostics"}
    assert out["figures"]["mean"][1] == 75
    assert len(out["chart"]["bins"]) == 13


def test_the_recalculation_needs_the_page_s_header(client: TestClient) -> None:
    assert client.post(CALC, json=_body()).status_code == 403


@pytest.mark.parametrize(
    "body",
    [
        {},
        _body(marks="x"),
        _body(marks=[[70, 65]]),  # a row short of the weights
        _body(marks=[[70, 65, 101]]),
        _body(marks=[[70, 65, 7.5]]),
        _body(weights=[10, 0, 60]),
        _body(settings={"mean": 75}),
        _body(tweaks=[{"row": 0, "column": 0, "value": 120}]),
    ],
)
def test_a_malformed_recalculation_is_refused(client: TestClient, body: Any) -> None:
    assert client.post(CALC, json=body, headers=H).status_code == 400


def test_invalid_settings_name_their_fields(client: TestClient) -> None:
    body = _body(
        settings={"mean": 75, "sd": 0, "lower": 80, "upper": 60, "cutoff": 50, "smoothing": 2}
    )
    reply = client.post(CALC, json=body, headers=H)
    assert reply.status_code == 422
    assert set(reply.json()["problems"]) == {"sd", "lower", "smoothing"}


def test_someone_not_granted_gets_a_403(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(identity_settings, "fake_auth_super_admin", False)
    assert client.get(PAGE).status_code == 403
    assert client.post(CALC, json=_body(), headers=H).status_code == 403


def test_an_upload_over_the_cap_is_refused_before_it_is_read(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    from starlette.requests import Request

    def never(*_: object, **__: object) -> None:
        raise AssertionError("the form was read")

    monkeypatch.setattr(Request, "form", never)
    big = b"x" * (fileio.MAX_BYTES + 1)
    page = client.post("/utilities/calibrator/load", files={"file": ("big.csv", big)})
    assert page.status_code == 400
    assert "Choose a file under 1 MiB." in page.text


@pytest.mark.parametrize("text", ['"sd": NaN', '"sd": Infinity', '"sd": 1e999'])
def test_a_number_that_is_not_finite_is_refused(client: TestClient, text: str) -> None:
    raw = json.dumps(_body()).replace('"sd": 8', text)
    response = client.post(CALC, content=raw, headers={**H, "Content-Type": "application/json"})
    assert response.status_code == 400


@pytest.mark.parametrize("path", [CALC, "/utilities/calibrator/export"])
@pytest.mark.parametrize(
    "raw",
    [json.dumps({**_body(), "weights": [10**400, 1, 1]}), "[" * 200_000],
    ids=["huge", "deep"],
)
def test_a_body_no_page_sends_is_refused(client: TestClient, path: str, raw: str) -> None:
    """A whole number past a float's range, and nesting too deep to read."""
    response = client.post(path, content=raw, headers={**H, "Content-Type": "application/json"})
    assert response.status_code == 400


def test_a_true_row_is_not_an_index(client: TestClient) -> None:
    body = _body(tweaks=[{"row": True, "column": 0, "value": 70, "seen": None}])
    assert client.post(CALC, json=body, headers=H).status_code == 400


def test_a_body_over_the_limit_is_refused(client: TestClient) -> None:
    raw = b'{"marks": [' + b" " * (4 * fileio.MAX_BYTES) + b"]}"
    response = client.post(CALC, content=raw, headers={**H, "Content-Type": "application/json"})
    assert response.status_code == 400


@pytest.mark.parametrize("headers", ["Quiz", ["Quiz", "Essay"], ["Quiz", "Essay", 3]])
def test_malformed_headers_are_refused(client: TestClient, headers: object) -> None:
    assert client.post(CALC, json=_body(headers=headers), headers=H).status_code == 400


def test_a_tweak_note_names_its_column(client: TestClient) -> None:
    tweak = [{"row": 0, "column": 2, "value": 99, "seen": None}]
    named = client.post(
        CALC, json=_body(tweaks=tweak, headers=["Quiz", "Essay", "Exam"]), headers=H
    )
    assert any(n.startswith("Tweaked Exam;") for n in named.json()["rows"][0]["notes"])
    plain = client.post(CALC, json=_body(tweaks=tweak), headers=H)
    assert any(n.startswith("Tweaked column 3;") for n in plain.json()["rows"][0]["notes"])
