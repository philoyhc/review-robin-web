"""The Calibrator's files in and out (segment U6; brief §4). Pure
functions over bytes: no request, nothing kept.

**In** (`.csv` or `.xlsx`, the first worksheet): row 1 holds the weights,
each above its mark column; row 2 the headers; data from row 3. The first
column is the student ID, opaque text kept as given, unique and never
blank. A column with a weight is a mark column; a column without one is
carried through to the export unchanged (the author's Q3). An earlier
export is known by its signature, unweighted `Overall` and `Overall-N` as
its last two columns. There, a `<H>-N` column with the same weight as
`<H>` is that export's calibrated column and is carried too, so an export
loads back in with its originals as the marks, under the same column cap.
A mark is a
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
import re
import zipfile
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta, timezone
from decimal import Decimal

from openpyxl import Workbook, load_workbook
from openpyxl.worksheet.worksheet import Worksheet

#: The Email Address Checker's cap (brief §4.1): a 1,200-row, 12-column
#: workbook is well under it.
MAX_BYTES = 1024 * 1024
MAX_ROWS = 2000
MAX_MARK_COLUMNS = 12
#: Columns of any kind, the ID included. A sheet's last column is 16,384,
#: and a blank cell there makes its whole row that wide to read.
MAX_COLUMNS = 500
#: What an export adds to its file's columns, so one loads back in: a
#: calibrated column per mark column, and the two overalls.
_EXPORT_ADDS = MAX_MARK_COLUMNS + 2
MAX_READ = MAX_COLUMNS + _EXPORT_ADDS
#: An .xlsx unpacked: XML elements, which its parser reads one at a time,
#: blank cells too, and bytes. Both fit the largest export there can be: a
#: text cell is three elements (``c``, ``is``, ``t``) and about 60 bytes.
MAX_ELEMENTS = 3 * (MAX_ROWS + 2) * MAX_READ + 100_000
MAX_UNPACKED = 80 * 1024 * 1024
#: The text a loaded file may hold (IDs, headers, carried values): an .xlsx
#: compresses, so its byte cap does not bound what the page holds and
#: sends back. The routes size their JSON cap from this.
MAX_TEXT = 2_000_000
#: How many bad cells a refusal lists.
MAX_LISTED = 20
#: How far past the row limit an .xlsx is scanned for more students: a
#: sheet whose blank rows run on past this is refused rather than read on.
_SCAN_CEILING = 10_000
#: A CSV cell spreadsheet software may read as a formula; a leading `'`
#: keeps it text (as the Email Address Checker's CSV does). So the guard
#: can be undone, a cell already starting with `'` gets one too, and only
#: an export's CSV (known by its signature) has one `'` taken off each
#: such cell on reading: an export loads back as it was, and a source
#: file's own apostrophes are never touched. An .xlsx needs none of this:
#: its text cells are written as text.
_FORMULA_START = ("=", "+", "-", "@", "\t", "\r")
_SGT = timezone(timedelta(hours=8), "SGT")

#: Characters XML has no place for, so an .xlsx cannot hold them; a tab and
#: a line break are fine.
_UNWRITABLE = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]")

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


def writable(text: str) -> bool:
    """Whether both exports can hold ``text``."""
    return _UNWRITABLE.search(text) is None


def _text(value: Cell) -> str:
    """A cell as text, kept as given: IDs and carried values are opaque, so
    their whitespace stays (a blank-only cell is already None, `_cell`)."""
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


_DECIMAL = re.compile(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)")


def _number(value: Cell) -> float | None:
    """A cell as a number, or None when it is not one: plain decimal text
    only, not Python's other forms (``5_0``, ``1e2``, ``inf``)."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int | float):
        return float(value) if math.isfinite(value) else None
    if isinstance(value, str) and _DECIMAL.fullmatch(value.strip()):
        number = float(value.strip())  # a long enough decimal overflows
        return number if math.isfinite(number) else None
    return None


def _rows_csv(data: bytes) -> list[list[Cell]]:
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise Refused(["The file is not UTF-8 text; save the CSV as UTF-8."]) from None
    try:
        rows: list[list[Cell]] = [list(row) for row in csv.reader(io.StringIO(text))]
    except csv.Error as exc:  # an over-long field, a stray quote
        raise Refused([f"The CSV could not be read: {exc}."]) from None
    if len(rows) > 1 and _is_export(rows[0], rows[1]):
        rows = [[_unguard(v) if isinstance(v, str) else v for v in row] for row in rows]
    return rows


def _is_export(weight_row: Sequence[Cell], header_row: Sequence[Cell]) -> bool:
    """An export's signature: unweighted `Overall` and `Overall-N` last."""
    filled = [i for i in range(len(header_row)) if _cell(header_row, i) is not None]
    if len(filled) < 2:
        return False
    a, b = filled[-2:]
    return (
        [_cell(header_row, a), _cell(header_row, b)] == ["Overall", "Overall-N"]
        and _cell(weight_row, a) is None
        and _cell(weight_row, b) is None
    )


def _xlsx_value(value: object) -> Cell:
    """An openpyxl value as a cell. A date or time becomes its ISO text, so
    a carried date column is kept and a date under a weight is refused as a
    mark rather than read as a blank; any other kind becomes its text."""
    if value is None or isinstance(value, str | int | float):
        return value  # a bool is an int here, and `_number` refuses it as a mark
    if isinstance(value, datetime) and value.time() == time(0):
        return value.date().isoformat()
    if isinstance(value, date | time):
        return value.isoformat()
    return str(value)


def _unguard(value: str) -> str:
    """An export's CSV cell with `_safe`'s guard taken off (its inverse)."""
    if value.startswith("'") and value[1:].startswith((*_FORMULA_START, "'")):
        return value[1:]
    return value


def _blank(row: Sequence[Cell]) -> bool:
    return all(_cell(row, i) is None for i in range(len(row)))


def _too_wide() -> Refused:
    return Refused([f"At most {MAX_COLUMNS} columns in one file."])


def _within(row: Sequence[object]) -> Sequence[object]:
    """An .xlsx row cut to the widest a file may be; refused if a cell past
    that holds anything, so a cut never loses data. Counted before it is
    looped over: a row may be 16,384 cells wide."""
    past = row[MAX_READ:]
    if past.count(None) != len(past) and any(
        v is not None and not (isinstance(v, str) and not v.strip()) for v in past
    ):
        raise _too_wide()
    return row[:MAX_READ]


def _too_large_unpacked(data: bytes) -> bool:
    """Counted without parsing: a sheet of blank cells packs to almost
    nothing and takes minutes to parse."""
    with zipfile.ZipFile(io.BytesIO(data)) as packed:
        parts = packed.infolist()
        if sum(part.file_size for part in parts) > MAX_UNPACKED:
            return True
        elements = 0
        for part in parts:
            with packed.open(part) as xml:
                while chunk := xml.read(1024 * 1024):
                    elements += chunk.count(b"<") - chunk.count(b"</")
                    if elements > MAX_ELEMENTS:
                        return True
    return False


def _rows_xlsx(data: bytes) -> list[list[Cell]]:
    try:
        too_large = _too_large_unpacked(data)
    except Exception:  # as below: damaged, encrypted, or no zip at all
        raise Refused(["The file could not be read as an Excel workbook (.xlsx)."]) from None
    if too_large:
        raise Refused(
            [
                "The workbook holds too many cells, often from formatting on blank ones."
                " Copy the marks into a new workbook."
            ]
        )
    try:
        book = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        formulas = load_workbook(io.BytesIO(data), read_only=True, data_only=False)
    except Exception:  # openpyxl raises several kinds for a bad file
        raise Refused(["The file could not be read as an Excel workbook (.xlsx)."]) from None
    too_many = Refused([f"At most {MAX_ROWS} students in one file."])
    unsaved: list[str] = []
    try:
        values = book.worksheets[0].iter_rows(values_only=True)
        written = formulas.worksheets[0].iter_rows(values_only=True)
        rows: list[list[Cell]] = []
        for n, (wide, wide_source) in enumerate(zip(values, written, strict=False), start=1):
            row, source = _within(wide), _within(wide_source)
            line = [_xlsx_value(v) for v in row]
            # A formula's value is the one Excel saved (brief §4.1); one never
            # calculated has none, and must not pass as a blank mark.
            unsaved += [
                f"{_name(c)}{n}"
                for c, (v, f) in enumerate(zip(row, source, strict=False))
                if v is None and isinstance(f, str) and f.startswith("=")
            ]
            if n <= MAX_ROWS + 2:
                rows.append(line)
            elif not _blank(line) or n > MAX_ROWS + 2 + _SCAN_CEILING:
                # Past the limit only blank rows may follow; trimming must
                # never turn a cut-off sheet into a complete-looking cohort.
                raise too_many
    finally:
        book.close()
        formulas.close()
    if unsaved:
        more = f" and {len(unsaved) - MAX_LISTED} more" if len(unsaved) > MAX_LISTED else ""
        raise Refused(
            [
                "Formulas with no saved value (open and save the file in Excel): "
                + ", ".join(unsaved[:MAX_LISTED])
                + more
                + "."
            ]
        )
    return rows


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
    while rows and _blank(rows[-1]):
        rows.pop()
    # Before the width is worked out, which reads every row once a column.
    if len(rows) > MAX_ROWS + 2:
        raise Refused([f"At most {MAX_ROWS} students in one file."])
    export = len(rows) > 1 and _is_export(rows[0], rows[1])
    most = MAX_READ if export else MAX_COLUMNS
    if any(len(r) > most and not _blank(r[most:]) for r in rows):
        raise _too_wide()
    rows = [r[:most] for r in rows]
    if len(rows) < 3:
        raise Refused(["Row 1 holds the weights, row 2 the headers, and students start at row 3."])
    width = max(len(r) for r in rows)
    # Trailing columns with nothing in them, not even a header or a weight
    # (a CSV's trailing commas), are not columns.
    while width > 1 and all(_cell(r, width - 1) is None for r in rows):
        width -= 1
    weight_row, header_row, body = rows[0], rows[1], rows[2:]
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
    columns = [_text(_cell(header_row, i)).strip() or _name(i) for i in range(1, width)]
    if columns[-2:] == ["Overall", "Overall-N"] and weights[-2:] == [None, None]:
        weight_of = {h: w for h, w in zip(columns, weights, strict=True) if w is not None}
        weights = [
            None if w is not None and h.endswith("-N") and weight_of.get(h[:-2]) == w else w
            for h, w in zip(columns, weights, strict=True)
        ]
    id_header = _text(_cell(header_row, 0)).strip() or "ID"
    unwritable = [f"{_name(i)}2" for i, h in enumerate([id_header, *columns]) if not writable(h)]
    mark_cols = [i for i, w in enumerate(weights) if w is not None]
    carried_cols = [i for i, w in enumerate(weights) if w is None]
    if not mark_cols and not reasons:
        reasons.append("No mark columns: put a weight in row 1 above each mark column.")
    if len(mark_cols) > MAX_MARK_COLUMNS:
        reasons.append(f"At most {MAX_MARK_COLUMNS} mark columns.")
    ids: list[str] = []
    seen: dict[str, int] = {}
    marks: list[list[int | None]] = []
    carried: list[list[str]] = []
    bad: list[str] = []
    id_reasons: list[str] = []
    rounded = 0
    for r, row in enumerate(body, start=3):
        student = _text(_cell(row, 0))
        if not student:
            id_reasons.append(f"Row {r}: the student ID is blank.")
        elif student in seen:
            id_reasons.append(f"Row {r}: the ID {student} is also in row {seen[student]}.")
        else:
            seen[student] = r
        ids.append(student)
        if not writable(student):
            unwritable.append(f"A{r}")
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
        carry = [_text(_cell(row, c + 1)) for c in carried_cols]
        unwritable += [
            f"{_name(c + 1)}{r}"
            for c, v in zip(carried_cols, carry, strict=True)
            if not writable(v)
        ]
        carried.append(carry)
    reasons += id_reasons[:MAX_LISTED]
    if len(id_reasons) > MAX_LISTED:
        reasons.append(f"And {len(id_reasons) - MAX_LISTED} more rows with a blank or repeated ID.")
    text = sum(len(v) for v in ids) + sum(len(v) for row in carried for v in row)
    text += sum(len(c) for c in columns) + len(filename)
    if text > MAX_TEXT:
        reasons.append(
            f"The file holds more text than the Calibrator takes ({MAX_TEXT:,} characters)."
        )
    if bad:
        more = f" and {len(bad) - MAX_LISTED} more" if len(bad) > MAX_LISTED else ""
        reasons.append(
            "Marks must be whole numbers from 0 to 100, or blank: "
            + ", ".join(bad[:MAX_LISTED])
            + more
            + "."
        )
    if unwritable:
        more = f" and {len(unwritable) - MAX_LISTED} more" if len(unwritable) > MAX_LISTED else ""
        reasons.append(
            "Cells holding a hidden character Excel cannot store (retype them): "
            + ", ".join(unwritable[:MAX_LISTED])
            + more
            + "."
        )
    if reasons:
        raise Refused(reasons)
    return Loaded(
        filename=_UNWRITABLE.sub("", filename),
        id_header=id_header,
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


def _safe(value: Cell) -> Cell:
    """CSV text a spreadsheet would read as a formula, kept as text; text
    already starting with `'` gets one too, so `_unguard` undoes exactly."""
    if isinstance(value, str) and value.startswith((*_FORMULA_START, "'")):
        return "'" + value
    return value


def _guarded(row: Sequence[Cell]) -> list[Cell]:
    return [_safe(v) for v in row]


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
            next(marks) if w is not None else next(carry) for w in loaded.weights
        ]
        out.append([student, *originals, *e.calibrated[i], e.overall[i], e.overall_new[i]])
    return out


def _csv(rows: list[list[Cell]]) -> bytes:
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\r\n")
    # Every text cell is guarded, headers included: all of it came from the file.
    for row in rows:
        writer.writerow(["" if v is None else _number_text(v) for v in _guarded(row)])
    return ("\ufeff" + buffer.getvalue()).encode("utf-8")


def to_csv(e: Export) -> bytes:
    """The export as CSV (data only; brief §4.2), UTF-8 with a byte-order
    mark so spreadsheet software reads it as UTF-8."""
    return _csv(_table(e))


def _input_rows(loaded: Loaded) -> list[list[Cell]]:
    rows: list[list[Cell]] = [[None, *loaded.weights], [loaded.id_header, *loaded.columns]]
    for i, student in enumerate(loaded.ids):
        marks, carry = iter(loaded.marks[i]), iter(loaded.carried[i])
        rows.append(
            [student, *(next(marks) if w is not None else next(carry) for w in loaded.weights)]
        )
    return rows


def to_input(loaded: Loaded, kind: str) -> bytes:
    """A file in the input's own shape (the sample's download): ``kind`` is
    ``"csv"`` or ``"xlsx"``."""
    rows = _input_rows(loaded)
    if kind == "csv":
        return _csv(rows)
    book = Workbook()
    sheet = book.active
    assert sheet is not None
    _write(sheet, rows)
    buffer = io.BytesIO()
    book.save(buffer)
    return buffer.getvalue()


def _number_text(value: str | int | float) -> str:
    if isinstance(value, float):
        # The shortest exact form, as plain decimals: the reader takes no
        # exponents (`repr` would write 0.000001 as 1e-06).
        return str(int(value)) if value.is_integer() else format(Decimal(repr(value)), "f")
    return str(value)


def _write(sheet: Worksheet, rows: Sequence[Sequence[Cell]]) -> None:
    """Rows whose text cells are text: openpyxl would otherwise write one
    starting with ``=`` as a formula (file data, so never one). Each cell is
    placed by number: finding the sheet's last row reads every cell in it."""
    for n, row in enumerate(rows, start=1):
        for c, value in enumerate(row, start=1):
            if value is None:
                continue
            cell = sheet.cell(n, c, value)
            if isinstance(value, str):
                cell.data_type = "s"


def to_xlsx(e: Export, now: datetime | None = None) -> bytes:
    """The export as .xlsx: the data sheet, and a "Calibration" sheet with
    the settings, the panel's figures, the weights, the source file, the
    time and every tweak."""
    when = now or datetime.now(UTC)
    book = Workbook()
    data = book.active
    assert data is not None
    data.title = "Calibrated"
    _write(data, _table(e))
    lines: list[list[Cell]] = [
        ["Source file", e.loaded.filename],
        ["Exported (UTC)", when.astimezone(UTC).strftime("%Y-%m-%d %H:%M")],
        ["Exported (SGT)", when.astimezone(_SGT).strftime("%Y-%m-%d %H:%M")],
        [],
        *([label, value] for label, value in e.summary),
        [],
        ["Weights"],
        *([h, w] for h, w in zip(e.loaded.mark_headers, e.weights, strict=True)),
        [],
        ["Tweaked marks", "Column", "Engine's mark", "Tweak"],
        *([student, column, engine, tweak] for student, column, engine, tweak in e.tweaks),
    ]
    sheet = book.create_sheet("Calibration")
    _write(sheet, lines)
    buffer = io.BytesIO()
    book.save(buffer)
    return buffer.getvalue()
