"""The Calibrator's pages (segment U6; brief §6 and §8), gated by its
grant (`require_tool("calibrator")`). Every response `no-store`; nothing
is kept on the server (brief §7): the loaded page holds the file's data
and sends it back with each recalculation.

- ``GET /calibrator/`` — the empty state; ``?sample=1`` loads a synthetic
  cohort, for a first look.
- ``POST /calibrator/load`` — takes the file; refuses it with the reasons,
  or answers the loaded page.
- ``POST /calibrator/calculate`` — JSON in (marks, weights, settings,
  tweaks), JSON out (`view.compute`). Takes the page's write header.
"""

from __future__ import annotations

import json
import logging
import random
from typing import Any, cast

from fastapi import APIRouter, Depends
from starlette.datastructures import UploadFile
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from utilityapps.access import require_tool
from utilityapps.calibrator import fileio
from utilityapps.calibrator.engine import Settings
from utilityapps.calibrator.view import Tweak, compute
from utilityapps.web import templates

router = APIRouter(prefix="/calibrator", dependencies=[Depends(require_tool("calibrator"))])
log = logging.getLogger(__name__)

_NO_STORE = {"Cache-Control": "no-store", "Pragma": "no-cache"}
#: The header the page's recalculations carry: a cross-site form cannot.
WRITE_HEADER = "X-Calibrator"
_SETTINGS = ("mean", "sd", "lower", "upper", "cutoff", "smoothing")


def _sample() -> fileio.Loaded:
    """A synthetic cohort for a first look: never real data."""
    rnd = random.Random(2026)
    ids = [f"S{1000 + i}" for i in range(60)]
    marks: list[list[int | None]] = []
    for _ in ids:
        ability = rnd.gauss(68, 6)
        marks.append([max(0, min(100, round(ability + rnd.gauss(0, 5)))) for _ in range(3)])
    marks[3][1] = None
    marks[7][0] = 0
    marks[11] = [38, 42, 40]
    marks[19][2] = 97
    return fileio.Loaded(
        filename="sample_cohort.xlsx",
        id_header="Student",
        ids=ids,
        columns=["Quiz", "Essay", "Exam"],
        weights=[10.0, 30.0, 60.0],
        marks=marks,
        carried=[[] for _ in ids],
    )


def _page(
    request: Request,
    loaded: fileio.Loaded | None = None,
    refused: list[str] | None = None,
    status: int = 200,
) -> Response:
    context: dict[str, Any] = {
        "write_header": WRITE_HEADER,
        "refused": refused or [],
        "loaded": loaded,
        "max_mb": fileio.MAX_BYTES // (1024 * 1024),
        "max_rows": fileio.MAX_ROWS,
    }
    if loaded is not None:
        settings = Settings()
        context["data"] = {
            "filename": loaded.filename,
            "idHeader": loaded.id_header,
            "ids": loaded.ids,
            "headers": loaded.mark_headers,
            "weights": loaded.mark_weights,
            "marks": loaded.marks,
            "settings": {k: getattr(settings, k) for k in _SETTINGS},
            "result": compute(loaded.marks, loaded.mark_weights, settings),
        }
    return templates.TemplateResponse(
        request, "calibrator/page.html", context, status_code=status, headers=_NO_STORE
    )


@router.get("/", name="utilities_calibrator")
def page(request: Request, sample: int = 0) -> Response:
    return _page(request, _sample() if sample else None)


@router.post("/load", name="utilities_calibrator_load")
async def load(request: Request) -> Response:
    form = await request.form(max_files=1, max_fields=4)
    upload = form.get("file")
    if not isinstance(upload, UploadFile) or not upload.filename:
        return _page(request, refused=["Choose a .csv or .xlsx file."], status=400)
    data = await upload.read(fileio.MAX_BYTES + 1)
    try:
        loaded = fileio.parse(upload.filename, data)
    except fileio.Refused as exc:
        log.info(
            "calibrator.refused", extra={"event": "calibrator.refused", "reasons": len(exc.reasons)}
        )
        return _page(request, refused=exc.reasons, status=400)
    log.info(
        "calibrator.loaded",
        extra={
            "event": "calibrator.loaded",
            "rows": len(loaded.ids),
            "columns": len(loaded.mark_headers),
        },
    )
    return _page(request, loaded)


def _refused(status: int, message: str, **extra: Any) -> JSONResponse:
    return JSONResponse({"error": message, **extra}, status_code=status, headers=_NO_STORE)


def _mark(value: object) -> int | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 100:
        raise ValueError
    return value


def _number(value: object) -> float:
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise ValueError
    return float(value)


def parse_request(
    body: object,
) -> tuple[list[list[int | None]], list[float], Settings, list[Tweak]]:
    """The page's recalculation, checked; ValueError on anything malformed."""
    if not isinstance(body, dict):
        raise ValueError
    b = cast(dict[str, Any], body)
    raw_marks, raw_weights = b.get("marks"), b.get("weights")
    raw_settings, raw_tweaks = b.get("settings"), b.get("tweaks", [])
    if not isinstance(raw_marks, list) or not isinstance(raw_weights, list):
        raise ValueError
    if not isinstance(raw_settings, dict) or not isinstance(raw_tweaks, list):
        raise ValueError
    weights = [_number(w) for w in cast(list[object], raw_weights)]
    if not 1 <= len(weights) <= fileio.MAX_MARK_COLUMNS or any(w <= 0 for w in weights):
        raise ValueError
    rows = cast(list[object], raw_marks)
    if not 1 <= len(rows) <= fileio.MAX_ROWS:
        raise ValueError
    marks: list[list[int | None]] = []
    for row in rows:
        if not isinstance(row, list) or len(cast(list[object], row)) != len(weights):
            raise ValueError
        marks.append([_mark(v) for v in cast(list[object], row)])
    s = cast(dict[str, object], raw_settings)
    settings = Settings(**{k: _number(s.get(k)) for k in _SETTINGS})
    tweaks: list[Tweak] = []
    for item in cast(list[object], raw_tweaks):
        if not isinstance(item, dict):
            raise ValueError
        t = cast(dict[str, object], item)
        row, column, value, seen = t.get("row"), t.get("column"), t.get("value"), t.get("seen")
        if not isinstance(row, int) or not isinstance(column, int) or value is None:
            raise ValueError
        tweaks.append(Tweak(row, column, cast(int, _mark(value)), _mark(seen)))
    return marks, weights, settings, tweaks


@router.post("/calculate", name="utilities_calibrator_calculate")
async def calculate(request: Request) -> Response:
    if request.headers.get(WRITE_HEADER) != "1":
        return _refused(403, "Refused: the request did not come from this page.")
    try:
        body = await request.json()
        marks, weights, settings, tweaks = parse_request(body)
    except (ValueError, json.JSONDecodeError):
        return _refused(400, "The request was not understood.")
    problems = settings.problems()
    if problems:
        return _refused(422, "Check the settings.", problems=problems)
    return JSONResponse(compute(marks, weights, settings, tweaks), headers=_NO_STORE)
