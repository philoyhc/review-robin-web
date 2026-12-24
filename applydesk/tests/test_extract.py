"""Extract data's downloads (segment AD1J, rung 3): each card's CSV and the
ZIPs, built from the sample and shaped by the cards' chips, as the routes
serve them."""

from __future__ import annotations

import csv
import io
import re
import zipfile

import pytest
from fastapi.testclient import TestClient

from applydesk import extract, sample_data
from applydesk.tests._host import host_with

EX = "wa9juxbc2t"  # the RA recruitment: gates 1 and 2 in, gate 3 not sent
BASE = f"/applydesk/operator/exercises/{EX}/extract"


@pytest.fixture
def client() -> TestClient:
    return TestClient(host_with(("applydesk",))[0])


def _rows(body: bytes) -> list[list[str]]:
    assert body.startswith(b"\xef\xbb\xbf")  # UTF-8 with a BOM (Review Robin's envelope)
    return list(csv.reader(io.StringIO(body.decode("utf-8-sig"))))


def test_applications_csv_a_row_per_application(client: TestClient) -> None:
    r = client.get(f"{BASE}/applications.csv")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    assert 'filename="applications.csv"' in r.headers["content-disposition"]
    rows = _rows(r.content)
    e = sample_data.exercise(EX)
    assert e is not None
    assert tuple(rows[0]) == extract.of(e).application_columns
    first = dict(zip(rows[0], rows[1], strict=True))
    # A seeded answer, read by its question's key (segment AD2D).
    year = next(k for k, q in sample_data.list_questions(EX).items() if q.label == "Year of study")
    app = next(a for a in sample_data.applications_of(EX) if a.public_id == first["application_id"])
    assert first["applicant"] == "Aisha Bello"
    assert first["Year of study"] == sample_data.answers(EX, app)[year]
    assert len(rows) - 1 == 100  # last applications: each applicant's latest submitted
    drafts = _rows(client.get(f"{BASE}/applications.csv?rows=all&drafts=1").content)
    # Drafts, never a withdrawn application (cold read).
    assert {r[4] for r in drafts[1:]} == {"Submitted", "Draft"} and len(drafts) - 1 == 103


def test_last_applications_with_drafts_adds_every_draft() -> None:
    """FB4: a draft is added though its applicant has submitted another."""
    from applydesk import extract, stages
    from applydesk.tests.test_dossiers import _timed

    held = (
        _timed("aa", "2026-09-03T08:00+00:00", "2026-09-03T09:00+00:00"),
        _timed("bb", "2026-09-04T08:00+00:00", "2026-09-04T09:00+00:00"),
        _timed("cc", "2026-09-05T08:00+00:00", None),
    )
    plan = stages.Plan((), tuple(stages.Row(stages.dossier_of(a), {}) for a in held))

    def keys(rows: str, drafts: bool) -> list[str]:
        return [r.dossier.key for r in extract._shown(plan, rows, drafts)]

    assert keys("last", False) == ["bb"]
    assert keys("last", True) == ["bb", "cc"]
    assert keys("all", False) == ["aa", "bb"]
    assert keys("all", True) == ["aa", "bb", "cc"]


def test_a_gate_csv_by_pair_or_by_application(client: TestClient) -> None:
    pairs = _rows(client.get(f"{BASE}/gate_g1.csv").content)
    assert pairs[0] == ["dossier_id", "evaluator", "evaluator_email", "Score", "Comment"]
    assert len(pairs) - 1 == 2980
    assert all(0 <= int(r[3]) <= 5 for r in pairs[1:])  # within the field's bounds
    # The same pair answers the same every time (seeded sample answers).
    assert pairs == _rows(client.get(f"{BASE}/gate_g1.csv").content)
    named = _rows(client.get(f"{BASE}/gate_g2.csv?applicants=names").content)
    assert named[0][:3] == ["dossier_id", "applicant", "email"]
    assert {r[5] for r in named[1:]} <= {"No concerns", "Minor concerns", "Major concerns"}
    by_app = _rows(client.get(f"{BASE}/gate_g1.csv?shape=application").content)
    assert by_app[0] == ["dossier_id", "Mean score", "Comments"]
    assert by_app[1][:2] == ["p3bd7kq2wx", "3.81"]  # Dossiers' collated result
    r = client.get(f"{BASE}/gate_g1.csv")
    assert 'filename="g1_peer_review.csv"' in r.headers["content-disposition"]


def test_a_gate_not_sent_or_missing_has_no_file(client: TestClient) -> None:
    assert client.get(f"{BASE}/gate_g3.csv").status_code == 404
    assert client.get(f"{BASE}/gate_g9.csv").status_code == 404
    assert client.get(f"{BASE}/nothing.csv").status_code == 404


def test_a_number_past_any_gate_or_page_is_not_a_500(client: TestClient) -> None:
    """Past Python's 4,300-digit integer-string limit, ``int`` raises: a
    gate number that long is a 404, and an offset clamps as any other
    (findings 2026-11-20 S8)."""
    huge = "9" * 5000
    evaluations = f"/applydesk/operator/exercises/{EX}/evaluations"
    assert client.get(f"{BASE}/gate_{huge}.csv").status_code == 404
    assert client.get(f"{evaluations}/gate_{huge}").status_code == 404
    assert client.get(f"{evaluations}/gate_{huge}/reviewers.csv").status_code == 404
    # Past the last, an offset clamps to the last page, however long;
    # a negative one is the first (spec/applications.md, the pager).
    last = client.get(f"{evaluations}/g1?offset={huge}")
    assert last.status_code == 200 and "2,801–2,980 of 2,980" in last.text
    first = client.get(f"{evaluations}/g1?offset=-{huge}")
    assert first.status_code == 200 and "1–200 of 2,980" in first.text


def test_outcomes_csv(client: TestClient) -> None:
    rows = _rows(client.get(f"{BASE}/outcomes.csv").content)
    head = dict(zip(rows[0], rows[1], strict=True))
    assert head["Shortlisting"] == "Re-appointment" and head["Shortlisting released"] == "6 Nov"
    assert head["Selection"] == "Pending" and head["Selection released"] == ""
    ids = _rows(client.get(f"{BASE}/outcomes.csv?applicants=ids").content)
    assert "applicant" not in ids[0]


def test_the_zips_carry_a_manifest_and_what_the_chips_say(client: TestClient) -> None:
    r = client.get(f"{BASE}/all.zip")
    assert r.headers["content-type"] == "application/zip"
    assert re.search(
        r'filename="ra_2027_extract_2026-11-17\.zip"', r.headers["content-disposition"]
    )
    z = zipfile.ZipFile(io.BytesIO(r.content))
    assert z.namelist() == [
        "manifest.csv",
        "applications.csv",
        "g1_peer_review.csv",
        "g2_office_checks.csv",
        "outcomes.csv",
    ]
    manifest = _rows(z.read("manifest.csv"))
    assert ["g3_interviews.csv", "", "Not sent"] in manifest
    assert ["g1_peer_review.csv", "2980", ""] in manifest
    # Applicants as Dossier IDs: no file names them but the applications'.
    z = zipfile.ZipFile(
        io.BytesIO(client.get(f"{BASE}/all.zip?applicants=ids&carries=gates,outcomes").content)
    )
    assert z.namelist() == [
        "manifest.csv",
        "g1_peer_review.csv",
        "g2_office_checks.csv",
        "outcomes.csv",
    ]
    assert "applicant" not in _rows(z.read("outcomes.csv"))[0]
    # The other cards' settings ride along (Codex): drafts, the shape, Outcomes' rows.
    z = zipfile.ZipFile(
        io.BytesIO(
            client.get(f"{BASE}/all.zip?rows=all&drafts=1&shape=application&orows=last").content
        )
    )
    assert len(_rows(z.read("applications.csv"))) - 1 == 103
    assert _rows(z.read("g1_peer_review.csv"))[0][-2:] == ["Mean score", "Comments"]
    assert len(_rows(z.read("outcomes.csv"))) - 1 == 100
    gates = zipfile.ZipFile(io.BytesIO(client.get(f"{BASE}/gates.zip").content))
    assert gates.namelist()[0] == "manifest.csv" and len(gates.namelist()) == 3


def test_the_page_links_each_download(client: TestClient) -> None:
    text = client.get(f"/applydesk/operator/exercises/{EX}/extract").text
    for f in ("all.zip", "applications.csv", "gate_g1.csv", "gate_g2.csv", "gates.zip"):
        assert f'data-xd-dl="{f}" href="{BASE}/{f}"' in text
    assert 'data-xd-dl="gate_g3.csv"' not in text  # not sent
    blank = client.get("/applydesk/operator/exercises/n5wg8tjr3e/extract").text
    # Nothing submitted: only the setup can be extracted (Semantics).
    assert re.findall(r'data-xd-dl="([^"]+)"', blank) == ["setup.zip"]


def test_a_select_people_answer_is_exported(client: TestClient) -> None:
    """Codex: a Select people question's choices are the nominees."""
    tea = "k7mfr3pq8z"
    rows = _rows(
        client.get(f"/applydesk/operator/exercises/{tea}/extract/applications.csv").content
    )
    col = rows[0].index("Preferred evaluator")
    margaret = next(r for r in rows[1:] if r[2] == "Margaret Liu")
    app = next(a for a in sample_data.applications_of(tea) if a.applicant == "Margaret Liu")
    assert margaret[col] == "; ".join(sample_data.nominees(tea, app, "Preferred evaluator")) != ""


def test_the_alias_key_joins_dossier_to_applicant(client: TestClient) -> None:
    r = client.get(f"{BASE}/alias_key.csv")
    assert 'filename="alias_key.csv"' in r.headers["content-disposition"]
    rows = _rows(r.content)
    assert rows[0] == ["dossier_id", "application_id", "applicant", "email"]
    assert rows[1] == ["p3bd7kq2wx", "m3qx8vkt2n", "Aisha Bello", "aisha.bello@example.edu"]
    assert len(rows) - 1 == 104  # every application, drafts included
    # Never inside Extract all data, whatever it carries (kept apart).
    z = zipfile.ZipFile(
        io.BytesIO(client.get(f"{BASE}/all.zip?carries=applications,gates,outcomes,setup").content)
    )
    assert "alias_key.csv" not in z.namelist()


def test_extract_setup_one_csv_per_setup_page(client: TestClient) -> None:
    r = client.get(f"{BASE}/setup.zip")
    assert re.search(
        r'filename="ra_2027_setup_\d{4}-\d\d-\d\d\.zip"', r.headers["content-disposition"]
    )
    z = zipfile.ZipFile(io.BytesIO(r.content))
    assert z.namelist() == ["manifest.csv", "form.csv", "process.csv", "panels.csv", "emails.csv"]
    form = _rows(z.read("form.csv"))
    assert form[0][:4] == ["order", "kind", "type", "label"]
    assert ["1", "section", "", "About you"] == form[1][:4]
    process = _rows(z.read("process.csv"))
    gate1 = next(r for r in process if r[3] == "gate" and r[4] == "1")
    assert gate1[5] == "Peer review" and gate1[7] == "Automatic"
    assert gate1[11] == "Status is Submitted → Entered, else Not entered"
    shortlisting = next(r for r in process if r[5] == "Shortlisting")
    assert shortlisting[9] == "Re-appointment; Interview; Not shortlisted"
    assert ["Current RAs", "Aisha Bello", "aisha.bello@example.edu", "Cendana House"] in _rows(
        z.read("panels.csv")
    )
    assert _rows(z.read("emails.csv"))[1][-1] == "yes"
    # The chips choose the pages; all.zip carries them under setup/.
    z = zipfile.ZipFile(io.BytesIO(client.get(f"{BASE}/setup.zip?carries=form,emails").content))
    assert z.namelist() == ["manifest.csv", "form.csv", "emails.csv"]
    z = zipfile.ZipFile(io.BytesIO(client.get(f"{BASE}/all.zip?carries=setup").content))
    assert z.namelist() == [
        "manifest.csv",
        "setup/form.csv",
        "setup/process.csv",
        "setup/panels.csv",
        "setup/emails.csv",
    ]
    # A draft's setup extracts too.
    draft = client.get("/applydesk/operator/exercises/n5wg8tjr3e/extract/setup.zip")
    assert draft.status_code == 200


def test_every_form_question_has_an_answer(client: TestClient) -> None:
    """Cold read: text, number and photo questions are filled (seeded
    sample answers), not left blank; a photo is its file name."""
    rows = _rows(client.get(f"{BASE}/applications.csv").content)
    first = dict(zip(rows[0], rows[1], strict=True))
    assert first["Photo"] == "p3bd7kq2wx.jpg"
    assert first["Preferred name"] == "Aisha"
    assert re.fullmatch(r"A\d{7}[A-Z]", first["Matriculation number"])
    numbers = rows[0].index("Year of study")
    assert all(r[numbers] for r in rows[1:])
    tea = _rows(
        client.get("/applydesk/operator/exercises/k7mfr3pq8z/extract/applications.csv").content
    )
    months = tea[0].index("Months the project will run")
    assert all(r[months].isdigit() for r in tea[1:])
    gpa = tea[0].index("Cumulative GPA")
    assert all(r[gpa] != "" for r in tea[1:])


def test_zip_all_names_no_one_by_default_on_a_sensitive_exercise(client: TestClient) -> None:
    """Semantics: a confidential gate's file defaults to Dossier IDs; the RA
    exercise's Office checks is confidential, so Zip all starts on IDs."""
    z = zipfile.ZipFile(io.BytesIO(client.get(f"{BASE}/all.zip").content))
    assert "applicant" not in _rows(z.read("g2_office_checks.csv"))[0]
    assert "applicant" not in _rows(z.read("outcomes.csv"))[0]
    named = zipfile.ZipFile(io.BytesIO(client.get(f"{BASE}/all.zip?applicants=names").content))
    assert "applicant" in _rows(named.read("g2_office_checks.csv"))[0]


def test_a_cell_never_runs_as_a_formula() -> None:
    assert extract.safe("=HYPERLINK(1)") == "'=HYPERLINK(1)"
    assert extract.safe("@SUM(A1)") == "'@SUM(A1)" and extract.safe("+44 20") == "'+44 20"
    assert extract.safe("-.5") == "-.5" and extract.safe("+5") == "'+5"
    assert extract.safe("-1") == "-1" and extract.safe("3.81") == "3.81"
    assert extract.safe("- a list") == "'- a list"
    body = extract.csv_bytes((("a",), [["=1+1"]])).decode("utf-8-sig")
    assert body.splitlines()[1] == "'=1+1"


def test_process_csv_keeps_each_gate_s_fields_and_results(client: TestClient) -> None:
    """Codex: enough to rebuild a gate, its response fields and how each
    result is derived, not only the results' names."""
    z = zipfile.ZipFile(io.BytesIO(client.get(f"{BASE}/setup.zip").content))
    rows = _rows(z.read("process.csv"))
    assert rows[0][-1] == "detail"
    # Every row as wide as the header (Codex): settings under ``detail``.
    for name in z.namelist():
        table = _rows(z.read(name))
        assert {len(r) for r in table} == {len(table[0])}, name
    detail = {
        (r["kind"], r["label"]): r["detail"]
        for r in csv.DictReader(io.StringIO(z.read("process.csv").decode("utf-8-sig")))
    }
    assert "derive=mean" in detail[("result", "Mean score")]
    score = next(r for r in rows if r[3] == "field" and r[4] == "1" and r[5] == "Score")
    assert "type=integer; min=0; max=5" in score[-1] and "required=yes" in score[-1]
    mean = next(r for r in rows if r[3] == "result" and r[5] == "Mean score")
    assert "derive=mean; source=score" in mean[-1] and "ignore_zero=yes" in mean[-1]
    interview = next(r for r in rows if r[3] == "result" and r[5] == "Interview score")
    assert "at_least=2" in interview[-1]
    selection = next(r for r in rows if r[3] == "outcome" and r[5] == "Selection")
    assert selection[-1] == "weights=g3.r1 1"


def test_zip_all_takes_extract_setup_s_pages(client: TestClient) -> None:
    """Codex: Setup in Zip all carries the pages Extract setup's chips keep."""
    body = client.get(f"{BASE}/all.zip?carries=setup&sparts=form,process").content
    assert zipfile.ZipFile(io.BytesIO(body)).namelist() == [
        "manifest.csv",
        "setup/form.csv",
        "setup/process.csv",
    ]


def test_each_download_reads_as_a_download(client: TestClient) -> None:
    """U13, AD-73: a Download verb on every button, the ZIPs saying so;
    the files' names unchanged."""
    text = client.get(f"/applydesk/operator/exercises/{EX}/extract").text
    labels = re.findall(r'data-xd-dl="([^"]+)"[^>]*>([^<]+)</a>', text)
    assert dict(labels) == {
        "all.zip": "Download all (ZIP)",
        "applications.csv": "Download CSV",
        "gate_g1.csv": "Download CSV",
        "gate_g2.csv": "Download CSV",
        "gates.zip": "Download gates (ZIP)",
        "outcomes.csv": "Download CSV",
        "alias_key.csv": "Download key (CSV)",
        "setup.zip": "Download setup (ZIP)",
    }
    assert 'aria-label="Download Gate 1 CSV"' in text
    for old in (">Zip all<", ">Zip gates<", ">Zip setup<", ">CSV<", ">Download key<"):
        assert old not in text, old


def test_extract_setup_says_panels_csv_is_long(client: TestClient) -> None:
    """Ruling 67, AD-84: Panels downloads a column per panel; Extract
    setup's panels.csv is a row per member, and its card says so."""
    text = client.get(f"/applydesk/operator/exercises/{EX}/extract").text
    at = text.index("data-xd-panels-shape")
    note = text[at : text.index("</p>", at)]
    assert "one row per member: panel, name, email, note" in note
    assert "a column per panel" in note
    e = sample_data.exercise(EX)
    assert e is not None
    assert dict(extract.setup(e))["panels.csv"][0] == ("panel", "name", "email", "note")
