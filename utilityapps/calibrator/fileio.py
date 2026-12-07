"""The Calibrator's files in and out (segment U6; brief §4). Pure
functions over bytes: no request, nothing kept.

**In** (`.csv` or `.xlsx`, the first worksheet): row 1 holds the weights,
each above its mark column; row 2 the headers; data from row 3. The first
column is the student ID, opaque text kept as given, unique and never
blank. A column with a weight is a mark column; a column without one is
carried through to the export unchanged (the author's Q3). A mark is a
whole number 0-100 or blank; a decimal in range is rounded half away from
zero, and counted. Anything else refuses the whole file, naming the cells.

**Out**: the same two-row shape, so an export loads back in: the ID, every
original column in order, then each mark column's calibrated `<header>-N`,
then `Overall` and `Overall-N`. The `.xlsx` adds a "Calibration" sheet.
"""

from __future__ import annotations

import csv
import io
import math
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta, timezone

from openpyxl import Workbook, load_workbook

MAX_BYTES = 2 * 1024 * 1024
MAX_ROWS = 2000
MAX_MARK_COLUMNS = 12
#: How many bad cells a refusal lists.
MAX_LISTED = 20
#: A cell spreadsheet software may read as a formula; a leading `'` keeps
#: it text (as the Email Address Checker's CSV does).
_FORMULA_START = ("=", "+", "-", "@", "\t", "\r")
_SGT = timezone(timedelta(hours=8), "SGT")

Cell = str | int | float | None


class Refused(ValueError):
    """The file is refused whole; ``reasons`` are lines an admin can act on."""

    def __init__(self, reasons: list[str]) -> None:
        super().__init__("; ".join(reasons))
        self.reasons = reasons


@dataclass(frozen=True)
class Loaded:
    """A parsed file. ``columns`` are every column after the ID, in order;
    ``weights`` gives each one's weight or None (carried); ``marks`` and
    ``carried`` hold the mark and carried columns' values by row."""

    filename: str
    id_header: str
    ids: list[str]
    columns: list[str]
    weights: list[float | None]
    marks: list[list[int | None]]
    carried: list[list[str]]
    rounded: int = 0

    @property
    def mark_headers(self) -> list[str]:
        return [h for h, w in zip(self.columns, self.weights, strict=True) if w is not None]

    @property
    def mark_weights(self) -> list[float]:
        return [w for w in self.weights if w is not None]


def _text(value: Cell) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip() if isinstance(value, str) else str(value)


def _number(value: Cell) -> float | None:
    """A cell as a number, or None when it is not one."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int | float):
        return float(value)
    if isinstance(value, str):
        try:
            number = float(value.strip())
        except ValueError:
            return None
        return number if math.isfinite(number) else None
    return None


def _rows_csv(data: bytes) -> list[list[Cell]]:
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise Refused(["The file is not UTF-8 text; save the CSV as UTF-8."]) from None
    return [list(row) for row in csv.reader(io.StringIO(text))]


def _rows_xlsx(data: bytes) -> list[list[Cell]]:
    try:
        book = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    except Exception:  # openpyxl raises several kinds for a bad file
        raise Refused(["The file could not be read as an Excel workbook (.xlsx)."]) from None
    try:
        sheet = book.worksheets[0]
        rows: list[list[Cell]] = []
        for row in sheet.iter_rows(values_only=True):
            rows.append([v if isinstance(v, str | int | float) else None for v in row])
            if len(rows) > MAX_ROWS + 2:
                break
        return rows
    finally:
        book.close()


def _cell(row: Sequence[Cell], i: int) -> Cell:
    value = row[i] if i < len(row) else None
    return None if isinstance(value, str) and not value.strip() else value


def _name(column: int) -> str:
    """A spreadsheet column letter: 0 → A, 26 → AA."""
    out = ""
    n = column + 1
    while n:
        n, r = divmod(n - 1, 26)
        out = chr(65 + r) + out
    return out


def parse(filename: str, data: bytes) -> Loaded:
    """Read a file in the two-row shape; raise `Refused` with every reason."""
    if len(data) > MAX_BYTES:
        raise Refused([f"The file is over {MAX_BYTES // (1024 * 1024)} MiB."])
    lower = filename.lower()
    if lower.endswith(".xlsx"):
        rows = _rows_xlsx(data)
    elif lower.endswith(".csv"):
        rows = _rows_csv(data)
    else:
        raise Refused(["Choose a .csv or .xlsx file."])
    while rows and all(_cell(rows[-1], i) is None for i in range(len(rows[-1]))):
        rows.pop()
    if len(rows) < 3:
        raise Refused(["Row 1 holds the weights, row 2 the headers, and students start at row 3."])
    width = max(len(r) for r in rows)
    weight_row, header_row, body = rows[0], rows[1], rows[2:]
    if len(body) > MAX_ROWS:
        raise Refused([f"At most {MAX_ROWS} students in one file."])
    reasons: list[str] = []
    weights: list[float | None] = []
    for i in range(1, width):
        raw = _cell(weight_row, i)
        if raw is None:
            weights.append(None)
            continue
        w = _number(raw)
        if w is None or w <= 0:
            reasons.append(f"Cell {_name(i)}1: a weight must be a number above zero.")
            weights.append(None)
        else:
            weights.append(w)
    columns = [_text(_cell(header_row, i)) or _name(i) for i in range(1, width)]
    mark_cols = [i for i, w in enumerate(weights) if w is not None]
    if not mark_cols and not reasons:
        reasons.append("No mark columns: put a weight in row 1 above each mark column.")
    if len(mark_cols) > MAX_MARK_COLUMNS:
        reasons.append(f"At most {MAX_MARK_COLUMNS} mark columns.")
    ids: list[str] = []
    seen: dict[str, int] = {}
    marks: list[list[int | None]] = []
    carried: list[list[str]] = []
    bad: list[str] = []
    rounded = 0
    for r, row in enumerate(body, start=3):
        student = _text(_cell(row, 0))
        if not student:
            reasons.append(f"Row {r}: the student ID is blank.")
        elif student in seen:
            reasons.append(f"Row {r}: the ID {student} is also in row {seen[student]}.")
        else:
            seen[student] = r
        ids.append(student)
        line: list[int | None] = []
        for c in mark_cols:
            raw = _cell(row, c + 1)
            if raw is None:
                line.append(None)
                continue
            value = _number(raw)
            if value is None or not 0 <= value <= 100:
                bad.append(f"{_name(c + 1)}{r}")
                line.append(None)
                continue
            whole = math.floor(value + 0.5)
            if whole != value:
                rounded += 1
            line.append(whole)
        marks.append(line)
        carried.append([_text(_cell(row, c + 1)) for c, w in enumerate(weights) if w is None])
    if bad:
        more = f" and {len(bad) - MAX_LISTED} more" if len(bad) > MAX_LISTED else ""
        reasons.append(
            "Marks must be whole numbers from 0 to 100, or blank: "
            + ", ".join(bad[:MAX_LISTED])
            + more
            + "."
        )
    if reasons:
        raise Refused(reasons)
    return Loaded(
        filename=filename,
        id_header=_text(_cell(header_row, 0)) or "ID",
        ids=ids,
        columns=columns,
        weights=weights,
        marks=marks,
        carried=carried,
        rounded=rounded,
    )


@dataclass(frozen=True)
class Export:
    """What an export holds: the loaded file, the weights used, each
    student's calibrated marks (tweaks applied), their overalls before and
    after, and for the .xlsx, the Calibration sheet's lines."""

    loaded: Loaded
    weights: list[float]
    calibrated: list[list[int | None]]
    overall: list[float]
    overall_new: list[float]
    summary: list[tuple[str, Cell]] = field(default_factory=lambda: [])
    tweaks: list[tuple[str, str, int | None, int]] = field(default_factory=lambda: [])


def _safe(value: str) -> str:
    return "'" + value if value.startswith(_FORMULA_START) else value


def _table(e: Export) -> list[list[Cell]]:
    loaded = e.loaded
    headers = loaded.mark_headers
    # The weights used (perhaps edited on the page), by position: above
    # each original mark column, then above each -N column.
    used = iter(e.weights)
    row1: list[Cell] = [None]
    row1 += [next(used) if w is not None else None for w in loaded.weights]
    row1 += [*e.weights, None, None]
    row2: list[Cell] = [loaded.id_header, *loaded.columns]
    row2 += [f"{h}-N" for h in headers] + ["Overall", "Overall-N"]
    out = [row1, row2]
    for i, student in enumerate(loaded.ids):
        marks = iter(loaded.marks[i])
        carry = iter(loaded.carried[i])
        originals: list[Cell] = [
            next(marks) if w is not None else _safe(next(carry)) for w in loaded.weights
        ]
        out.append([_safe(student), *originals, *e.calibrated[i], e.overall[i], e.overall_new[i]])
    return out


def to_csv(e: Export) -> bytes:
    """The export as CSV (data only; brief §4.2), UTF-8 with a byte-order
    mark so spreadsheet software reads it as UTF-8."""
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\r\n")
    for row in _table(e):
        writer.writerow(["" if v is None else _number_text(v) for v in row])
    return ("﻿" + buffer.getvalue()).encode("utf-8")


def _number_text(value: str | int | float) -> str:
    if isinstance(value, float):
        return str(int(value)) if value.is_integer() else f"{value:g}"
    return str(value)


def to_xlsx(e: Export, now: datetime | None = None) -> bytes:
    """The export as .xlsx: the data sheet, and a "Calibration" sheet with
    the settings, the panel's figures, the weights, the source file, the
    time and every tweak."""
    when = now or datetime.now(UTC)
    book = Workbook()
    data = book.active
    assert data is not None
    data.title = "Calibrated"
    for row in _table(e):
        data.append(row)
    sheet = book.create_sheet("Calibration")
    sheet.append(["Source file", e.loaded.filename])
    sheet.append(["Exported (UTC)", when.astimezone(UTC).strftime("%Y-%m-%d %H:%M")])
    sheet.append(["Exported (SGT)", when.astimezone(_SGT).strftime("%Y-%m-%d %H:%M")])
    sheet.append([])
    for label, value in e.summary:
        sheet.append([label, value])
    sheet.append([])
    sheet.append(["Weights"])
    for header, weight in zip(e.loaded.mark_headers, e.weights, strict=True):
        sheet.append([header, weight])
    sheet.append([])
    sheet.append(["Tweaked marks", "Column", "Engine's mark", "Tweak"])
    for student, column, engine, tweak in e.tweaks:
        sheet.append([_safe(student), column, engine, tweak])
    buffer = io.BytesIO()
    book.save(buffer)
    return buffer.getvalue()
