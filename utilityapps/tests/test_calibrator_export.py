"""The Calibrator's export and sample downloads (segment U6 rung 6): the
server recalculates from what the page sends and answers the .xlsx or .csv
(brief §4.2), tweaks applied and listed; the sample comes in the input's
shape. Synthetic data only."""

from __future__ import annotations

import csv
import io
import json
from typing import Any

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from utilityapps.calibrator import fileio
from utilityapps.tests._host import host_with

EXPORT = "/utilities/calibrator/export"
H = {"X-Calibrator": "1"}


@pytest.fixture
def client(utility_db: None) -> TestClient:
    return TestClient(host_with(("utilities",))[0])


def _body(**over: Any) -> dict[str, Any]:
    body: dict[str, Any] = {
        "marks": [[70, 65], [60, None], [85, 80]],
        "weights": [40, 60],
        "settings": {"mean": 75, "sd": 8, "lower": 50, "upper": 95, "cutoff": 50, "smoothing": 0.5},
        "tweaks": [{"row": 0, "column": 1, "value": 90, "seen": 70}],
        "format": "csv",
        "file": {
            "filename": "Cohort A.csv",
            "idHeader": "Student",
            "ids": ["A1", "A2", "A3"],
            "columns": ["Quiz", "Tutor", "Exam"],
            "weights": [40, None, 60],
            "carried": [["Tan"], ["=Lim"], ["Ong"]],
        },
    }
    body.update(over)
    return body


def test_the_csv_export_applies_the_tweak_and_carries_columns(client: TestClient) -> None:
    response = client.post(EXPORT, json=_body(), headers=H)
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["content-type"].startswith("text/csv")
    disposition = response.headers["content-disposition"]
    assert 'filename="Cohort_A_calibrated.csv"' in disposition
    assert "filename*=UTF-8''Cohort%20A_calibrated.csv" in disposition
    rows = list(csv.reader(io.StringIO(response.content.decode("utf-8-sig"))))
    assert rows[0][:4] == ["", "40", "", "60"]
    assert rows[1] == [
        "Student",
        "Quiz",
        "Tutor",
        "Exam",
        "Quiz-N",
        "Exam-N",
        "Overall",
        "Overall-N",
    ]
    assert rows[2][:4] == ["A1", "70", "Tan", "65"] and rows[2][5] == "90"  # the tweak
    assert rows[3][2] == "'=Lim" and rows[3][3] == "" and rows[3][5] == ""  # guarded; blank stays
    again = fileio.parse("again.csv", response.content)
    assert again.marks == [[70, 65], [60, None], [85, 80]]


def test_the_xlsx_export_has_its_calibration_sheet(client: TestClient) -> None:
    response = client.post(EXPORT, json=_body(format="xlsx"), headers=H)
    assert response.status_code == 200
    assert 'filename="Cohort_A_calibrated.xlsx"' in response.headers["content-disposition"]
    book = load_workbook(io.BytesIO(response.content))
    sheet = [
        [v for v in r if v is not None] for r in book["Calibration"].iter_rows(values_only=True)
    ]
    assert ["Source file", "Cohort A.csv"] in sheet
    assert ["Target mean", 75] in sheet and ["Smoothing", 0.5] in sheet
    assert ["Marks tweaked by hand", 1] in sheet
    assert any(r[:2] == ["Status", "OK"] for r in sheet)
    tweak = [r for r in sheet if r and r[0] == "A1" and len(r) == 4]
    assert tweak and tweak[0][1] == "Exam" and tweak[0][3] == 90


@pytest.mark.parametrize(
    "over",
    [
        {"format": "pdf"},
        {"format": ["csv"]},
        {"file": None},
        {"file": {**_body()["file"], "ids": ["A1"]}},
        {"file": {**_body()["file"], "weights": [40, 10, 60]}},
        {"file": {**_body()["file"], "carried": [["Tan"], [], ["Ong"]]}},
        {"file": {**_body()["file"], "carried": [["Tan"], [3], ["Ong"]]}},
        {"file": {**_body()["file"], "carried": [["Tan"], ["\x0b"], ["Ong"]]}},
        {"file": {**_body()["file"], "filename": "\ud800.csv"}},
    ],
)
def test_a_malformed_export_is_refused(client: TestClient, over: dict[str, Any]) -> None:
    raw = json.dumps(_body(**over))  # escapes the lone surrogate, as a page would
    response = client.post(EXPORT, content=raw, headers={**H, "Content-Type": "application/json"})
    assert response.status_code == 400


def test_the_export_needs_the_page_s_header(client: TestClient) -> None:
    assert client.post(EXPORT, json=_body()).status_code == 403


def test_invalid_settings_are_not_exported(client: TestClient) -> None:
    bad = {"mean": 75, "sd": 8, "lower": 90, "upper": 60, "cutoff": 50, "smoothing": 0.5}
    response = client.post(EXPORT, json=_body(settings=bad), headers=H)
    assert response.status_code == 422


@pytest.mark.parametrize("kind", ["csv", "xlsx"])
def test_the_sample_downloads_in_the_input_s_shape(client: TestClient, kind: str) -> None:
    response = client.get(f"/utilities/calibrator/sample.{kind}")
    assert response.status_code == 200
    assert f'filename="sample_cohort.{kind}"' in response.headers["content-disposition"]
    loaded = fileio.parse(f"sample.{kind}", response.content)
    assert len(loaded.ids) == 60 and loaded.mark_headers == ["Quiz", "Essay", "Exam"]


def test_no_other_sample_kind(client: TestClient) -> None:
    assert client.get("/utilities/calibrator/sample.pdf").status_code == 404


def test_a_long_carried_value_is_exported_as_loaded(client: TestClient) -> None:
    note = "n" * 5000
    body = _body()
    body["file"]["carried"] = [[note], ["=Lim"], ["Ong"]]
    response = client.post(EXPORT, json=body, headers=H)
    assert response.status_code == 200
    assert note.encode() in response.content


def test_every_file_the_loader_takes_fits_the_export_s_cap() -> None:
    from utilityapps.calibrator import routes

    marks = 2 * fileio.MAX_ROWS * fileio.MAX_MARK_COLUMNS * len("100,")
    assert 4 * fileio.MAX_TEXT + 2 * fileio.MAX_TEXT + marks < routes._JSON_LIMIT  # pyright: ignore[reportPrivateUsage]  -- the cap under test
