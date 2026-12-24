"""The Calibrator's pages (segment U6; brief §6 and §8), gated by its
grant (`require_tool("calibrator")`). Every response `no-store`; nothing
is kept on the server (brief §7): the loaded page holds the file's data
and sends it back with each recalculation.

- ``GET /calibrator/`` — the empty state; ``?sample=1`` loads a synthetic
  cohort, for a first look.
- ``POST /calibrator/load`` — takes the file; refuses it with the reasons,
  or answers the loaded page.
- ``POST /calibrator/calculate`` — JSON in (marks, weights, settings,
  tweaks, and the mark headers that name a tweak's column), JSON out
  (`view.compute`). Takes the page's write header.
- ``POST /calibrator/export`` — the same JSON plus the file's IDs, columns
  and carried values and a format; recalculates and answers the `.xlsx` or
  `.csv` (brief §4.2). Takes the write header.

The three posts read the request on the event loop and do the rest in the
threadpool: a file at the limits takes seconds to read or write, and the
loop serves every application on the host.

- ``GET /calibrator/sample.xlsx`` / ``sample.csv`` — the synthetic sample
  as a file in the input's shape.
"""

from __future__ import annotations

import json
import logging
import math
import random
import re
from typing import Any, cast
from urllib.parse import quote

from fastapi import APIRouter, Depends
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from utilityapps.access import require_tool
from utilityapps.calibrator import fileio
from utilityapps.calibrator.engine import Settings
from utilityapps.calibrator.view import Tweak, applied, compute, summary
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
            "columns": loaded.columns,
            "fileWeights": loaded.weights,
            "carried": loaded.carried,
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
    # Bounded before the form is read, so nothing past the cap is spooled
    # (Starlette writes a part over 1 MiB to disk; brief §7), as the Email
    # Address Checker's upload is. The length counts the form's own lines,
    # so a file just under the cap may be refused: said plainly.
    length = request.headers.get("content-length", "")
    if not length.isdecimal() or len(length) > 18 or int(length) > fileio.MAX_BYTES:
        mib = fileio.MAX_BYTES // (1024 * 1024)
        return _page(request, refused=[f"Choose a file under {mib} MiB."], status=400)
    try:
        form = await request.form(max_files=1, max_fields=4)
    except StarletteHTTPException:
        return _page(
            request, refused=["The upload could not be read. Load the file again."], status=400
        )
    upload = form.get("file")
    if not isinstance(upload, UploadFile) or not upload.filename:
        return _page(request, refused=["Choose a .csv or .xlsx file."], status=400)
    data = await upload.read(fileio.MAX_BYTES + 1)
    return await run_in_threadpool(_load, request, upload.filename, data)


def _load(request: Request, filename: str, data: bytes) -> Response:
    """The loaded page, or the refusal, for a file read whole."""
    try:
        loaded = fileio.parse(filename, data)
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
    """A finite JSON number (Python's JSON reader takes NaN and Infinity)."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise ValueError
    try:
        number = float(value)
    except OverflowError:  # a whole number past a float's range
        raise ValueError from None
    if not math.isfinite(number):
        raise ValueError
    return number


def _index(value: object) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError
    return value


#: What the page may send back: a loaded file's text (`fileio.MAX_TEXT`
#: characters, up to 4 UTF-8 bytes each, plus JSON's quoting) and its marks
#: (12 columns × 2,000 rows, twice), with room to spare.
_JSON_LIMIT = 6 * fileio.MAX_TEXT + 1024 * 1024


async def _body(request: Request) -> bytes:
    """The page's JSON body as sent, its size checked before it is read."""
    length = request.headers.get("content-length", "")
    if not length.isdecimal() or len(length) > 18 or int(length) > _JSON_LIMIT:
        raise ValueError
    return await request.body()


def parse_headers(body: object, width: int) -> list[str] | None:
    """The mark columns' headers the page sends for tweak notes, if any."""
    raw = cast(dict[str, Any], body).get("headers") if isinstance(body, dict) else None
    if raw is None:
        return None
    if not isinstance(raw, list) or len(cast(list[object], raw)) != width:
        raise ValueError
    return [_text(h) for h in cast(list[object], raw)]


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
        if value is None:
            raise ValueError
        tweaks.append(Tweak(_index(row), _index(column), cast(int, _mark(value)), _mark(seen)))
    return marks, weights, settings, tweaks


@router.post("/calculate", name="utilities_calibrator_calculate")
async def calculate(request: Request) -> Response:
    if request.headers.get(WRITE_HEADER) != "1":
        return _refused(403, "Refused: the request did not come from this page.")
    try:
        sent = await _body(request)
    except ValueError:
        return _refused(400, "The request was not understood.")
    return await run_in_threadpool(_calculate, sent)


def _calculate(sent: bytes) -> Response:
    try:
        body: object = json.loads(sent)
        marks, weights, settings, tweaks = parse_request(body)
        headers = parse_headers(body, len(weights))
    except (ValueError, RecursionError):  # too deep a body reads as malformed
        return _refused(400, "The request was not understood.")
    problems = settings.problems()
    if problems:
        return _refused(422, "Check the settings.", problems=problems)
    return JSONResponse(compute(marks, weights, settings, tweaks, headers), headers=_NO_STORE)


_TYPES = {
    "csv": "text/csv; charset=utf-8",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}


def _download(data: bytes, name: str, kind: str) -> Response:
    """A file download; the name ASCII-safe, with the original in
    ``filename*`` (RFC 6266)."""
    plain = re.sub(r"[^A-Za-z0-9._-]+", "_", name) or f"calibrated.{kind}"
    disposition = f"attachment; filename=\"{plain}\"; filename*=UTF-8''{quote(name, safe='')}"
    return Response(
        data,
        media_type=_TYPES[kind],
        headers={**_NO_STORE, "Content-Disposition": disposition},
    )


def _text(value: object) -> str:
    """Text the page sends back as it loaded it: any length the loaded file
    had (the body's own cap bounds the whole), and no character a loaded
    file is refused for."""
    if not isinstance(value, str) or not fileio.writable(value):
        raise ValueError
    return value


def parse_file(body: dict[str, Any], marks: list[list[int | None]]) -> fileio.Loaded:
    """The export's file description, checked against the marks sent."""
    raw = body.get("file")
    if not isinstance(raw, dict):
        raise ValueError
    f = cast(dict[str, object], raw)
    ids, columns, weights, carried = (
        f.get("ids"),
        f.get("columns"),
        f.get("weights"),
        f.get("carried"),
    )
    if not isinstance(ids, list) or not isinstance(columns, list):
        raise ValueError
    if not isinstance(weights, list) or not isinstance(carried, list):
        raise ValueError
    file_weights = [None if w is None else _number(w) for w in cast(list[object], weights)]
    names = [_text(c) for c in cast(list[object], columns)]
    width = len(file_weights) - sum(1 for w in file_weights if w is not None)
    rows = cast(list[object], carried)
    if len(names) >= fileio.MAX_READ:  # the ID is one more
        raise ValueError
    if len(names) != len(file_weights) or len(rows) != len(marks):
        raise ValueError
    if sum(1 for w in file_weights if w is not None) != len(marks[0]):
        raise ValueError
    carried_rows: list[list[str]] = []
    for row in rows:
        if not isinstance(row, list) or len(cast(list[object], row)) != width:
            raise ValueError
        carried_rows.append([_text(v) for v in cast(list[object], row)])
    student_ids = [_text(i) for i in cast(list[object], ids)]
    if len(student_ids) != len(marks):
        raise ValueError
    return fileio.Loaded(
        filename=_text(f.get("filename")),
        id_header=_text(f.get("idHeader")),
        ids=student_ids,
        columns=names,
        weights=file_weights,
        marks=marks,
        carried=carried_rows,
    )


@router.post("/export", name="utilities_calibrator_export")
async def export(request: Request) -> Response:
    if request.headers.get(WRITE_HEADER) != "1":
        return _refused(403, "Refused: the request did not come from this page.")
    try:
        sent = await _body(request)
    except ValueError:
        return _refused(400, "The request was not understood.")
    return await run_in_threadpool(_export, sent)


def _export(sent: bytes) -> Response:
    try:
        body: object = json.loads(sent)
        marks, weights, settings, tweaks = parse_request(body)
        loaded = parse_file(cast(dict[str, Any], body), marks)
        kind = cast(dict[str, Any], body).get("format")
        if not isinstance(kind, str) or kind not in _TYPES:
            raise ValueError
    except (ValueError, RecursionError):  # too deep a body reads as malformed
        return _refused(400, "The request was not understood.")
    problems = settings.problems()
    if problems:
        return _refused(422, "Check the settings.", problems=problems)
    result = compute(marks, weights, settings, tweaks, loaded.mark_headers)
    rows = result["rows"]
    headers = loaded.mark_headers
    out = fileio.Export(
        loaded=loaded,
        weights=weights,
        calibrated=[r["final"] for r in rows],
        overall=[r["overall"] for r in rows],
        overall_new=[r["overall_new"] for r in rows],
        summary=summary(result, settings),
        tweaks=[
            (loaded.ids[t.row], headers[t.column], rows[t.row]["engine"][t.column], t.value)
            for t in applied(marks, len(weights), tweaks).values()
        ],
    )
    data = fileio.to_xlsx(out) if kind == "xlsx" else fileio.to_csv(out)
    stem = re.sub(r"\.(xlsx|csv)$", "", loaded.filename, flags=re.IGNORECASE) or "cohort"
    log.info(
        "calibrator.exported",
        extra={
            "event": "calibrator.exported",
            "rows": len(marks),
            "format": kind,
            "tweaks": len(out.tweaks),
        },
    )
    return _download(data, f"{stem}_calibrated.{kind}", kind)


@router.get("/sample.{kind}", name="utilities_calibrator_sample")
def sample_file(kind: str) -> Response:
    if kind not in _TYPES:
        return Response(status_code=404, headers=_NO_STORE)
    return _download(fileio.to_input(_sample(), kind), f"sample_cohort.{kind}", kind)
