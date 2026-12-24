"""The Calibrator's files in and out (segment U6 rung 3; brief §4).
Synthetic data only."""

from __future__ import annotations

import csv
import io
import zipfile
from datetime import UTC, datetime

import pytest
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font

from utilityapps.calibrator import fileio
from utilityapps.calibrator.fileio import Export, Refused, parse

CSV = ",10,20,,30\r\nStudent,Quiz,Essay,Tutor,Exam\r\n0042,70,65,Tan,80\r\nA2,,0,Lim,59.5\r\n"


def _xlsx(rows: list[list[object]]) -> bytes:
    book = Workbook()
    sheet = book.active
    assert sheet is not None
    for row in rows:
        sheet.append(row)
    buffer = io.BytesIO()
    book.save(buffer)
    return buffer.getvalue()


def test_a_csv_in_the_two_row_shape() -> None:
    loaded = parse("cohort.csv", CSV.encode())
    assert loaded.id_header == "Student"
    assert loaded.ids == ["0042", "A2"]  # kept as given, leading zeros and all
    assert loaded.columns == ["Quiz", "Essay", "Tutor", "Exam"]
    assert loaded.weights == [10, 20, None, 30]
    assert loaded.mark_headers == ["Quiz", "Essay", "Exam"]
    assert loaded.marks == [[70, 65, 80], [None, 0, 60]]  # blank, zero, 59.5 rounded up
    assert loaded.carried == [["Tan"], ["Lim"]]  # unweighted: carried (Q3)
    assert loaded.rounded == 1


def test_a_byte_order_mark_is_read() -> None:
    assert parse("c.csv", ("\ufeff" + CSV).encode()).id_header == "Student"


def test_an_xlsx_reads_the_first_sheet() -> None:
    data = _xlsx([[None, 1, 1], ["ID", "A", "B"], [1001, 70, 80.4], ["x2", None, 100]])
    loaded = parse("c.xlsx", data)
    assert loaded.ids == ["1001", "x2"]
    assert loaded.marks == [[70, 80], [None, 100]]
    assert loaded.rounded == 1


MARKS = "Marks must be whole numbers from 0 to 100, or blank: "
SHAPE = "Row 1 holds the weights, row 2 the headers, and students start at row 3."
NO_MARKS = "No mark columns: put a weight in row 1 above each mark column."


@pytest.mark.parametrize(
    ("text", "reason"),
    [
        (",1\r\nID,A\r\n,70\r\n", "Row 3: the student ID is blank."),
        (",1\r\nID,A\r\ns1,70\r\ns1,71\r\n", "Row 4: the ID s1 is also in row 3."),
        (",1\r\nID,A\r\ns1,absent\r\n", MARKS + "B3."),
        (
            ",1\r\nID,A\r\ns1,-1\r\ns2,101\r\n",
            MARKS + "B3, B4.",
        ),
        (",x\r\nID,A\r\ns1,70\r\n", "Cell B1: a weight must be a number above zero."),
        (",0\r\nID,A\r\ns1,70\r\n", "Cell B1: a weight must be a number above zero."),
        (
            ",,\r\nID,A\r\ns1,70\r\n",
            NO_MARKS,
        ),
        (
            "ID,A\r\ns1,70\r\n",
            SHAPE,
        ),
    ],
)
def test_each_refusal_names_what_to_fix(text: str, reason: str) -> None:
    with pytest.raises(Refused) as caught:
        parse("c.csv", text.encode())
    assert reason in caught.value.reasons


def test_bad_cells_are_listed_up_to_twenty() -> None:
    body = "".join(f"s{i},bad\r\n" for i in range(25))
    with pytest.raises(Refused) as caught:
        parse("c.csv", (",1\r\nID,A\r\n" + body).encode())
    (reason,) = caught.value.reasons
    assert reason.endswith(" and 5 more.")
    assert reason.count("B") == 20


@pytest.mark.parametrize(
    ("name", "data", "reason"),
    [
        ("c.txt", b",1\r\nID,A\r\ns,1\r\n", "Choose a .csv or .xlsx file."),
        ("c.csv", b"\xff\xfe\x00", "The file is not UTF-8 text; save the CSV as UTF-8."),
        ("c.xlsx", b"not a workbook", "The file could not be read as an Excel workbook (.xlsx)."),
        ("c.csv", b"x" * (fileio.MAX_BYTES + 1), "The file is over 1 MiB."),
    ],
)
def test_the_file_itself_can_be_refused(name: str, data: bytes, reason: str) -> None:
    with pytest.raises(Refused) as caught:
        parse(name, data)
    assert caught.value.reasons == [reason]


def test_the_row_and_column_caps() -> None:
    rows = "".join(f"s{i},70\r\n" for i in range(fileio.MAX_ROWS + 1))
    with pytest.raises(Refused) as caught:
        parse("c.csv", (",1\r\nID,A\r\n" + rows).encode())
    assert caught.value.reasons == ["At most 2000 students in one file."]
    k = fileio.MAX_MARK_COLUMNS + 1
    text = "," + ",".join(["1"] * k) + "\r\nID," + ",".join(f"M{i}" for i in range(k)) + "\r\n"
    with pytest.raises(Refused) as caught:
        parse("c.csv", (text + "s1," + ",".join(["70"] * k) + "\r\n").encode())
    assert "At most 12 mark columns." in caught.value.reasons


def _export(loaded: fileio.Loaded) -> Export:
    return Export(
        loaded=loaded,
        weights=[10, 20, 30],
        calibrated=[[74, 69, 84], [None, 0, 64]],
        overall=[74.2, 30.0],
        overall_new=[78.2, 32.0],
        summary=[("Target mean", 75), ("Scale factor", 1.25)],
        tweaks=[("0042", "Exam", 83, 84)],
    )


def test_the_csv_export_and_its_round_trip() -> None:
    loaded = parse("cohort.csv", CSV.encode())
    data = fileio.to_csv(_export(loaded))
    assert data.startswith("\ufeff".encode())
    rows = list(csv.reader(io.StringIO(data.decode("utf-8-sig"))))
    assert rows[0] == ["", "10", "20", "", "30", "10", "20", "30", "", ""]
    assert rows[1] == [
        "Student",
        "Quiz",
        "Essay",
        "Tutor",
        "Exam",
        "Quiz-N",
        "Essay-N",
        "Exam-N",
        "Overall",
        "Overall-N",
    ]
    assert rows[2] == ["0042", "70", "65", "Tan", "80", "74", "69", "84", "74.2", "78.2"]
    assert rows[3] == ["A2", "", "0", "Lim", "60", "", "0", "64", "30", "32"]
    again = parse("again.csv", data)  # an export loads back in
    assert again.ids == loaded.ids
    assert again.marks[0][:3] == loaded.marks[0]


def test_the_xlsx_export_has_the_calibration_sheet() -> None:
    loaded = parse("cohort.csv", CSV.encode())
    when = datetime(2026, 12, 7, 2, 30, tzinfo=UTC)
    book = load_workbook(io.BytesIO(fileio.to_xlsx(_export(loaded), now=when)))
    assert book.sheetnames == ["Calibrated", "Calibration"]
    data = [list(r) for r in book["Calibrated"].iter_rows(values_only=True)]
    assert data[1][-2:] == ["Overall", "Overall-N"]
    assert data[2][:2] == ["0042", 70]
    sheet = [
        [v for v in r if v is not None] for r in book["Calibration"].iter_rows(values_only=True)
    ]
    assert ["Source file", "cohort.csv"] in sheet
    assert ["Exported (UTC)", "2026-12-07 02:30"] in sheet
    assert ["Exported (SGT)", "2026-12-07 10:30"] in sheet
    assert ["Scale factor", 1.25] in sheet
    assert ["0042", "Exam", 83, 84] in sheet
    again = parse("again.xlsx", fileio.to_xlsx(_export(loaded), now=when))
    assert again.ids == ["0042", "A2"]


def test_a_cell_that_reads_as_a_formula_is_kept_as_text() -> None:
    text = ",1,\r\nID,A,Note\r\n=1+1,70,@sum\r\n"
    loaded = parse("c.csv", text.encode())
    export = Export(loaded, [1], [[70]], [70.0], [70.0])
    rows = list(csv.reader(io.StringIO(fileio.to_csv(export).decode("utf-8-sig"))))
    assert rows[2][0] == "'=1+1" and rows[2][2] == "'@sum"


def test_headers_and_the_calibration_sheet_are_guarded_too() -> None:
    text = ",1,\r\n=ID,=A,+Note\r\ns1,70,x\r\n"
    loaded = parse("=c.csv", text.encode())
    export = Export(loaded, [1], [[70]], [70.0], [70.0], tweaks=[("s1", "=A", 69, 70)])
    rows = list(csv.reader(io.StringIO(fileio.to_csv(export).decode("utf-8-sig"))))
    assert rows[1] == ["'=ID", "'=A", "'+Note", "'=A-N", "Overall", "Overall-N"]
    # The .xlsx writes text as text, so it needs no prefix and keeps each value.
    book = load_workbook(io.BytesIO(fileio.to_xlsx(export)))
    assert [c.value for c in book["Calibrated"][2]][:3] == ["=ID", "=A", "+Note"]
    sheet = [
        [v for v in r if v is not None] for r in book["Calibration"].iter_rows(values_only=True)
    ]
    assert ["Source file", "=c.csv"] in sheet
    assert ["=A", 1] in sheet and ["s1", "=A", 69, 70] in sheet
    for ws in book.worksheets:
        assert not any(c.data_type == "f" for row in ws.iter_rows() for c in row)


def test_ids_and_carried_values_keep_their_spaces() -> None:
    loaded = parse("c.csv", b",1,\r\nID,A,Note\r\n s1 ,70, a note \r\ns1,60,x\r\n")
    assert loaded.ids == [" s1 ", "s1"]  # distinct, not duplicates
    assert loaded.carried == [[" a note "], ["x"]]


def test_an_xlsx_date_is_kept_when_carried_and_refused_as_a_mark() -> None:
    day = datetime(2026, 3, 4)
    loaded = parse("c.xlsx", _xlsx([[None, 1, None], ["ID", "A", "Due"], ["s1", 70, day]]))
    assert loaded.carried == [["2026-03-04"]]
    with pytest.raises(Refused) as caught:
        parse("c.xlsx", _xlsx([[None, 1], ["ID", "A"], ["s1", day]]))
    assert caught.value.reasons == [MARKS + "B3."]


def test_an_xlsx_past_the_row_limit_is_refused_after_a_blank_row() -> None:
    students = [[f"s{i}", 70] for i in range(fileio.MAX_ROWS)]
    rows: list[list[object]] = [[None, 1], ["ID", "A"], *students, [None, None], ["late", 70]]
    with pytest.raises(Refused) as caught:
        parse("c.xlsx", _xlsx(rows))
    assert caught.value.reasons == ["At most 2000 students in one file."]
    # Blank rows alone past the limit are trimmed: the cohort is whole.
    assert len(parse("c.xlsx", _xlsx(rows[:-1])).ids) == fileio.MAX_ROWS


def test_blank_cells_far_to_the_right_are_cut_and_never_a_value() -> None:
    """A formatted blank cell in the last column makes its row 16,384 wide:
    cut before it is read. A value or a formula there is refused, not lost."""
    book = Workbook()
    sheet = book.active
    assert sheet is not None
    for row in ([None, 100], ["ID", "A"], ["s1", 70]):
        sheet.append(row)
    for n in range(1, 20):
        sheet.cell(n, 16_384).font = Font(bold=True)
    buffer = io.BytesIO()
    book.save(buffer)
    loaded = parse("c.xlsx", buffer.getvalue())
    assert loaded.ids == ["s1"] and loaded.columns == ["A"]
    for held in ("x", "=1+1"):
        sheet.cell(3, 16_384, held)
        buffer = io.BytesIO()
        book.save(buffer)
        with pytest.raises(Refused) as caught:
            parse("c.xlsx", buffer.getvalue())
        assert caught.value.reasons == ["At most 500 columns in one file."]


def test_the_column_cap_counts_the_id_and_carried_columns() -> None:
    carried = fileio.MAX_COLUMNS - 2
    rows: list[list[object]] = [
        [None, 100],
        ["ID", "A", *(f"C{i}" for i in range(carried))],
        ["s1", 70, *("x" for _ in range(carried))],
    ]
    text = "\n".join(",".join("" if v is None else str(v) for v in row) for row in rows)
    for name, data in (("c.xlsx", _xlsx(rows)), ("c.csv", text.encode())):
        assert len(parse(name, data).columns) == fileio.MAX_COLUMNS - 1
    # Blank cells past the cap are trimmed; one that holds something is not.
    assert len(parse("c.csv", (text + ",,,").encode()).columns) == fileio.MAX_COLUMNS - 1
    rows[2].append("over")
    for name, data in (("c.xlsx", _xlsx(rows)), ("c.csv", (text + ",over").encode())):
        with pytest.raises(Refused) as caught:
            parse(name, data)
        assert caught.value.reasons == ["At most 500 columns in one file."]


def test_an_export_of_the_widest_file_loads_back_in() -> None:
    k = fileio.MAX_MARK_COLUMNS
    carried = fileio.MAX_COLUMNS - 1 - k
    text = "\n".join(
        (
            "," + ",".join(["1"] * k) + "," * carried,
            "ID," + ",".join([f"M{i}" for i in range(k)] + [f"C{i}" for i in range(carried)]),
            "s1," + ",".join(["70"] * k + ["x"] * carried),
        )
    )
    loaded = parse("c.csv", text.encode())
    assert len(loaded.columns) == fileio.MAX_COLUMNS - 1
    export = Export(loaded, [1.0] * k, [[72] * k], [70.0], [72.0])
    for again in (
        parse("again.csv", fileio.to_csv(export)),
        parse("again.xlsx", fileio.to_xlsx(export)),
    ):
        assert again.marks == loaded.marks
        assert len(again.columns) == len(loaded.columns) + k + 2


def test_a_space_past_the_column_cap_is_blank() -> None:
    row: list[object] = ["s1", 70, *([None] * 600), " "]
    loaded = parse("c.xlsx", _xlsx([[None, 1], ["ID", "A"], row]))
    assert loaded.columns == ["A"]


def test_a_workbook_too_large_unpacked_is_refused_unread(monkeypatch: pytest.MonkeyPatch) -> None:
    data = _xlsx([[None, 1], ["ID", "A"], ["s1", 70]])
    for limit in ("MAX_UNPACKED", "MAX_ELEMENTS"):
        with monkeypatch.context() as patch:
            patch.setattr(fileio, limit, 50)
            with pytest.raises(Refused) as caught:
                parse("c.xlsx", data)
            assert "too many cells" in caught.value.reasons[0]


def test_the_largest_export_is_within_the_unpacked_limits() -> None:
    """Per text cell, measured on a small export and scaled to the largest."""
    n, k = 100, 100
    loaded = fileio.Loaded(
        "c.csv",
        "ID",
        [f"s{i}" for i in range(n)],
        ["A", *(f"C{i}" for i in range(k))],
        [1.0, *([None] * k)],
        [[70]] * n,
        [["x"] * k] * n,
    )
    data = fileio.to_xlsx(Export(loaded, [1.0], [[72]] * n, [70.0] * n, [72.0] * n))
    with zipfile.ZipFile(io.BytesIO(data)) as packed:
        sheet = packed.read("xl/worksheets/sheet1.xml")
    cells = sheet.count(b"<c ")
    largest = (fileio.MAX_ROWS + 2) * fileio.MAX_READ
    elements = sheet.count(b"<") - sheet.count(b"</")
    assert elements / cells * largest < fileio.MAX_ELEMENTS
    assert len(sheet) / cells * largest < fileio.MAX_UNPACKED


def test_an_export_of_twelve_columns_loads_back_in() -> None:
    k = fileio.MAX_MARK_COLUMNS
    heads = [f"M{i}" for i in range(k)]
    text = "," + ",".join(["1"] * k) + "\r\nID," + ",".join(heads) + "\r\n"
    loaded = parse("c.csv", (text + "s1," + ",".join(["70"] * k) + "\r\n").encode())
    export = Export(loaded, [1.0] * k, [[72] * k], [70.0], [72.0])
    for again in (
        parse("again.csv", fileio.to_csv(export)),
        parse("again.xlsx", fileio.to_xlsx(export)),
    ):
        assert again.mark_headers == heads  # the -N columns are carried
        assert again.marks == loaded.marks
        assert again.carried == [["72"] * k + ["70", "72"]]


def test_a_csv_it_cannot_read_is_refused() -> None:
    long = "x" * 140_000
    with pytest.raises(Refused) as caught:
        parse("c.csv", f",1,\r\nID,A,Note\r\ns1,70,{long}\r\n".encode())
    assert caught.value.reasons[0].startswith("The CSV could not be read: field larger")


def test_an_original_dash_n_column_is_still_a_mark_column() -> None:
    loaded = parse("c.csv", b",1,3\r\nID,Exam,Exam-N\r\ns1,80,20\r\n")
    assert loaded.mark_headers == ["Exam", "Exam-N"]
    # Even with an export's tail, a differently weighted -N column is a mark.
    text = b",1,3,,\r\nID,Exam,Exam-N,Overall,Overall-N\r\ns1,80,20,35,35\r\n"
    assert parse("c.csv", text).mark_headers == ["Exam", "Exam-N"]


def test_a_csv_export_keeps_each_weight_exactly() -> None:
    loaded = parse("c.csv", b",1.002003,1\r\nID,A,B\r\ns1,100,0\r\n")
    export = Export(loaded, [1.002003, 1.0], [[100, 0]], [50.1], [50.1])
    again = parse("again.csv", fileio.to_csv(export))
    assert again.mark_weights == [1.002003, 1.0]


def test_an_export_loads_back_with_every_value_as_it_was() -> None:
    """IDs and carried text a spreadsheet could read as a formula: guarded
    in the CSV and unguarded on reading it back; written as text in the
    .xlsx, so nothing is added (brief §10: the originals match)."""
    text = ",1,\r\nID,A,Penalty\r\n-007,70,-5\r\n+65,60,=x\r\n@a,50,'quoted\r\n"
    loaded = parse("c.csv", text.encode())
    export = Export(loaded, [1], [[70], [60], [50]], [70.0, 60.0, 50.0], [70.0, 60.0, 50.0])
    for again in (
        parse("again.csv", fileio.to_csv(export)),
        parse("again.xlsx", fileio.to_xlsx(export)),
    ):
        assert again.ids == ["-007", "+65", "@a"]
        assert [row[0] for row in again.carried] == ["-5", "=x", "'quoted"]


def test_a_formula_with_no_saved_value_is_refused() -> None:
    book = Workbook()
    sheet = book.active
    assert sheet is not None
    for row in ([None, 1], ["ID", "A"], ["s1", "=60+10"], ["s2", 70]):
        sheet.append(row)
    buffer = io.BytesIO()
    book.save(buffer)  # openpyxl saves no cached value: never calculated
    with pytest.raises(Refused) as caught:
        parse("c.xlsx", buffer.getvalue())
    assert caught.value.reasons == [
        "Formulas with no saved value (open and save the file in Excel): B3."
    ]


def test_trailing_empty_columns_are_not_columns() -> None:
    loaded = parse("c.csv", b",1,,\r\nID,A,,\r\ns1,70,,\r\n")
    assert loaded.columns == ["A"] and loaded.carried == [[]]


@pytest.mark.parametrize("mark", ["5_0", "1e2", "inf", "0x10"])
def test_only_plain_decimals_are_marks(mark: str) -> None:
    with pytest.raises(Refused) as caught:
        parse("c.csv", f",1\r\nID,A\r\ns1,{mark}\r\n".encode())
    assert caught.value.reasons == [MARKS + "B3."]


def test_id_refusals_are_listed_up_to_twenty() -> None:
    rows = "".join(f",{70}\r\n" for _ in range(25))
    with pytest.raises(Refused) as caught:
        parse("c.csv", (",1\r\nID,A\r\n" + rows).encode())
    assert len(caught.value.reasons) == 21
    assert caught.value.reasons[-1] == "And 5 more rows with a blank or repeated ID."


def test_a_source_file_s_own_apostrophes_are_kept_and_round_trip() -> None:
    text = ",1\r\nID,A\r\n'@alice,70\r\n@alice,60\r\n''x,50\r\n"
    loaded = parse("c.csv", text.encode())  # not an export: nothing taken off
    assert loaded.ids == ["'@alice", "@alice", "''x"]
    export = Export(loaded, [1], [[70], [60], [50]], [70.0, 60.0, 50.0], [70.0, 60.0, 50.0])
    for again in (
        parse("again.csv", fileio.to_csv(export)),
        parse("again.xlsx", fileio.to_xlsx(export)),
    ):
        assert again.ids == loaded.ids


def test_a_small_weight_is_written_as_a_plain_decimal() -> None:
    loaded = parse("c.csv", b",0.000001,1\r\nID,A,B\r\ns1,100,0\r\n")
    export = Export(loaded, [0.000001, 1.0], [[100, 0]], [0.0], [0.0])
    data = fileio.to_csv(export)
    assert b"e-" not in data
    assert parse("again.csv", data).mark_weights == [0.000001, 1.0]


def test_a_weight_too_large_for_a_number_is_refused() -> None:
    huge = "9" * 309
    with pytest.raises(Refused) as caught:
        parse("c.csv", f",{huge}\r\nID,A\r\ns1,70\r\n".encode())
    assert caught.value.reasons == ["Cell B1: a weight must be a number above zero."]


def test_a_file_with_more_text_than_the_page_takes_is_refused(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(fileio, "MAX_TEXT", 100)
    with pytest.raises(Refused) as caught:
        parse("c.xlsx", _xlsx([[None, 1, None], ["ID", "A", "Note"], ["s1", 70, "x" * 200]]))
    assert caught.value.reasons == [
        "The file holds more text than the Calibrator takes (100 characters)."
    ]


def test_a_character_excel_cannot_store_is_refused_naming_its_cells() -> None:
    text = ",1,\r\nID,A,B\x01\r\ns\x0b1,70,x\r\ns2,71,\x1fy\r\n"
    with pytest.raises(Refused) as refused:
        parse("c.csv", text.encode())
    assert refused.value.reasons == [
        "Cells holding a hidden character Excel cannot store (retype them): C2, A3, C4."
    ]


def test_a_tab_or_a_line_break_in_a_cell_still_exports() -> None:
    loaded = parse("c\x0b.csv", b',1,\r\nID,A,B\r\ns1,70,"x\ty\nz"\r\n')
    assert loaded.filename == "c.csv"
    assert loaded.carried == [["x\ty\nz"]]
    data = fileio.to_xlsx(Export(loaded, [1.0], [[70]], [70.0], [70.0]))
    assert parse("c.xlsx", data).carried[0][0] == "x\ty\nz"
