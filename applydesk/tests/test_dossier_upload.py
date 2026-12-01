"""A *Create dossiers* CSV upload (segment AD4G rung 5,
`applydesk/dossier_upload.py`): rows matched to entries by address and
title; columns filling the dossier fields by label, each cell checked by
its field's rules; *Upsert* and *Replace*; a bad row refusing the file;
the preview's counts; Process's and Dossiers' upload asking first."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from applydesk import candidates, db, dossier_fields, dossier_upload, local_seed
from applydesk.dossier_fields import Field
from applydesk.models import AuditEvent, Candidate, Exercise
from applydesk.models import Stage as StageRow
from applydesk.tests._host import host_with

pytestmark = pytest.mark.usefixtures("applydesk_db")

DEPT = Field("", "Department", "list", options="Physics, Chemistry", exclusive=True)
AREAS = Field("", "Areas", "list", options="Optics, Fluids, Ions", exclusive=False)
YEAR = Field("", "Year", "integer", min="1", max="4", required=True)


@pytest.fixture
def session() -> Iterator[Session]:
    s = db.new_session()
    yield s
    s.close()


@pytest.fixture
def exercise(session: Session) -> Exercise:
    """The local seed's Create dossiers exercise with its entries removed
    and three dossier fields."""
    made = next(m for m in local_seed.seed_local() if m.name == local_seed.CREATE_DOSSIERS)
    found = session.scalars(select(Exercise).where(Exercise.public_id == made.public_id)).one()
    session.execute(
        update(StageRow)
        .where(StageRow.exercise_id == found.id, StageRow.kind == "candidates")
        .values(status="draft")
    )
    for entry in candidates.listing(session, found.public_id):
        candidates.remove(session, found.public_id, entry.id, None)
    dossier_fields.save(session, found, [DEPT, AREAS, YEAR], None)
    session.commit()
    return found


def _fields(session: Session, exercise: Exercise) -> dict[tuple[str, str], dict[str, object]]:
    rows = session.scalars(
        select(Candidate).where(
            Candidate.exercise_id == exercise.id, Candidate.removed_at.is_(None)
        )
    )
    listed = {c.id: c.email for c in candidates.listing(session, exercise.public_id)}
    return {(listed[c.id], c.title): dict(c.fields or {}) for c in rows}


FILE = (
    "Email,Title,department,Areas,Year,Notes\n"
    'ann@example.edu,Lens,Physics,"Optics, Ions",2,x\n'
    "ann@example.edu,,Chemistry,,3,\n"
    "bo@example.edu,Pump,,Fluids,1,\n"
)


def test_columns_fill_the_fields_by_label(session: Session, exercise: Exercise) -> None:
    pid = exercise.public_id
    seen = dossier_upload.preview(session, pid, FILE)
    assert (seen.rows, seen.bad, seen.ignored) == (3, (), ("Notes",))
    assert (seen.adds, seen.changes, seen.removes) == (3, 0, 0)
    done = dossier_upload.apply(session, pid, FILE, "upsert", None)
    assert (done.added, done.changed, done.removed, done.ignored) == (3, 0, 0, ("Notes",))
    assert _fields(session, exercise) == {
        ("ann@example.edu", "Lens"): {"d1": "Physics", "d2": ["Optics", "Ions"], "d3": "2"},
        ("ann@example.edu", "Dossier 2"): {"d1": "Chemistry", "d3": "3"},
        ("bo@example.edu", "Pump"): {"d2": ["Fluids"], "d3": "1"},
    }


def test_upsert_changes_and_adds_replace_also_removes(session: Session, exercise: Exercise) -> None:
    pid = exercise.public_id
    dossier_upload.apply(session, pid, FILE, "upsert", None)
    # Ann's Lens changes (a blank cell clears it); Bo's Pump is not in the
    # file; Cy is new. Case and spaces in the title still match.
    second = (
        "Email,Title,Department,Year\nANN@example.edu, lens ,,4\ncy@example.edu,Kiln,Physics,1\n"
    )
    seen = dossier_upload.preview(session, pid, second)
    assert (seen.adds, seen.changes, seen.removes) == (1, 1, 2)
    done = dossier_upload.apply(session, pid, second, "upsert", None)
    assert (done.added, done.changed, done.unchanged, done.removed) == (1, 1, 0, 0)
    now = _fields(session, exercise)
    # The Areas column absent leaves Ann's areas as they were.
    assert now[("ann@example.edu", "Lens")] == {"d2": ["Optics", "Ions"], "d3": "4"}
    assert len(now) == 4
    done = dossier_upload.apply(session, pid, second, "replace", None)
    assert (done.added, done.changed, done.unchanged, done.removed) == (0, 0, 2, 2)
    assert set(_fields(session, exercise)) == {
        ("ann@example.edu", "Lens"),
        ("cy@example.edu", "Kiln"),
    }
    event = session.scalars(
        select(AuditEvent)
        .where(AuditEvent.event_type == "candidate.imported")
        .order_by(AuditEvent.id.desc())
    ).first()
    assert event is not None and (event.detail or {})["context"] == {"mode": "replace"}
    assert (event.detail or {})["counts"]["removed"] == 2


@pytest.mark.parametrize(
    ("text", "said"),
    [
        ("Email,Year\na@example.edu,5\n", "Row 2, Year: At most 4."),
        ("Email,Year\na@example.edu,\n", "Row 2, Year: An answer is required."),
        ("Email,Year,Department\na@example.edu,1,Biology\n", "Row 2, Department: Choose"),
        (
            'Email,Year,Department\na@example.edu,1,"Physics, Chemistry"\n',
            "Row 2, Department: Choose one.",
        ),
        ("Email\na@example.edu\n", "The file has no Year column, and it is required."),
        (
            "Email,Title,Year\na@example.edu,X,1\nA@example.edu,x,2\n",
            "Row 3: A@example.edu, x, is in the file twice.",
        ),
    ],
)
def test_a_bad_row_refuses_the_file(
    session: Session, exercise: Exercise, text: str, said: str
) -> None:
    seen = dossier_upload.preview(session, exercise.public_id, text)
    assert seen.bad and seen.bad[0].startswith(said)
    with pytest.raises(dossier_upload.BadRows):
        dossier_upload.apply(session, exercise.public_id, text, "replace", None)
    assert candidates.listing(session, exercise.public_id) == ()


def test_a_field_column_twice_is_refused(session: Session, exercise: Exercise) -> None:
    with pytest.raises(candidates.Refused, match="Year column twice"):
        dossier_upload.preview(session, exercise.public_id, "Email,Year,year\n")


def test_the_route_previews_then_saves_as_the_mode_picked(exercise: Exercise) -> None:
    client = TestClient(host_with(("applydesk",))[0], follow_redirects=False)
    url = f"/applydesk/operator/exercises/{exercise.public_id}/candidates"
    seen = client.post(url, json={"action": "csv_preview", "text": FILE})
    assert seen.status_code == 200
    assert seen.json()["preview"] == {
        "rows": 3,
        "bad": [],
        "ignored": ["Notes"],
        "adds": 3,
        "changes": 0,
        "removes": 0,
    }
    odd = client.post(url, json={"action": "csv", "text": FILE, "mode": "merge"})
    assert odd.status_code == 400 and "malformed" in odd.json()["error"]
    saved = client.post(url, json={"action": "csv", "text": FILE, "mode": "upsert"})
    assert saved.status_code == 200, saved.text
    assert saved.json()["said"].startswith("3 added. Columns not read: Notes. Directory: ")
    bad = client.post(url, json={"action": "csv", "text": "Email,Year\nx@example.edu,9\n"})
    assert bad.status_code == 400 and bad.json()["bad"] == ["Row 2, Year: At most 4."]
    page = client.get(f"/applydesk/operator/exercises/{exercise.public_id}/dossiers").text
    assert 'data-cand-mode="replace">Replace' in page


def test_a_person_named_by_their_sign_in_name_matches_their_entry(
    session: Session, exercise: Exercise
) -> None:
    """Cold read: a directory-bound person's address on record is their
    mail; a file naming them by their sign-in name still matches the
    entries they hold, and naming them both ways at once is a repeat."""
    from applydesk import people
    from cordware.graph import DirectoryUser

    jane = people.from_directory(
        session,
        DirectoryUser("oid-jane", "Jane Doe", "jane.doe@example.edu", "jdoe@example.edu"),
        "tenant",
        None,
    )
    candidates.add(session, exercise.public_id, jane, "search", None, title="Lens")
    session.commit()
    text = "Email,Title,Year\njdoe@example.edu,Lens,2\n"
    seen = dossier_upload.preview(session, exercise.public_id, text)
    assert (seen.adds, seen.changes, seen.removes) == (0, 1, 0)
    twice = text + "JANE.DOE@example.edu,lens,3\n"
    assert dossier_upload.preview(session, exercise.public_id, twice).bad == (
        "Row 3: JANE.DOE@example.edu, lens, is in the file twice.",
    )


def test_a_title_cut_to_its_most_matches_again(session: Session, exercise: Exercise) -> None:
    """Cold read: cut at the most a title holds and stripped, as stored."""
    title = "x" * (candidates.MAX_TITLE - 1) + " y"
    text = f"Email,Title,Year\nann@example.edu,{title},1\n"
    dossier_upload.apply(session, exercise.public_id, text, "upsert", None)
    assert dossier_upload.preview(session, exercise.public_id, text).adds == 0


def test_a_row_the_directory_names_matches_its_person_s_entry(
    session: Session, exercise: Exercise
) -> None:
    """Codex on #4337: an address the directory resolves to someone already
    on record matches the entries they hold, whatever address or sign-in
    name is stored for them; preview and apply agree."""
    from applydesk import directory_check, people
    from cordware.graph import DirectoryUser, Outcome

    old = DirectoryUser("oid-jo", "Jo Lim", "jo.lim@example.edu", "jlim@example.edu")
    jo = people.from_directory(session, old, "tenant", None)
    candidates.add(session, exercise.public_id, jo, "search", None, title="Lens")
    session.commit()
    renamed = DirectoryUser("oid-jo", "Jo Lim", "jo.lim@example.edu", "jo.new@example.edu")
    lookup = directory_check.Lookup({"jo.new@example.edu": Outcome("OK", "upn", renamed)})
    text = "Email,Title,Year\njo.new@example.edu,Lens,2\n"
    seen = dossier_upload.preview(
        session, exercise.public_id, text, None, lookup=lookup, tenant_id="tenant"
    )
    assert (seen.adds, seen.changes, seen.removes) == (0, 1, 0)
    done = dossier_upload.apply(
        session, exercise.public_id, text, "replace", None, lookup=lookup, tenant_id="tenant"
    )
    assert (done.added, done.changed, done.removed) == (0, 1, 0)
    assert [c.title for c in candidates.listing(session, exercise.public_id)] == ["Lens"]


def test_replace_removes_every_entry_the_file_lacks(session: Session, exercise: Exercise) -> None:
    """Codex on #4337: two live entries of one title are both counted, one
    matched and the other removed by Replace."""
    from applydesk import people

    ann = people.pending(session, "ann@example.edu", None)
    for _ in range(2):
        candidates.add(session, exercise.public_id, ann, "search", None, title="Lens")
    session.commit()
    text = "Email,Title,Year\nann@example.edu,Lens,1\n"
    seen = dossier_upload.preview(session, exercise.public_id, text)
    assert (seen.adds, seen.removes) == (0, 1)
    done = dossier_upload.apply(session, exercise.public_id, "Email,Year\n", "replace", None)
    assert done.removed == 2 and candidates.listing(session, exercise.public_id) == ()


def test_a_row_naming_someone_by_sign_in_name_adds_to_them(
    session: Session, exercise: Exercise
) -> None:
    """Codex on #4337: with no directory, a row naming a bound person by
    their sign-in name adds its entry to them, so the next upload of the
    same file matches it rather than adding again."""
    from applydesk import people
    from cordware.graph import DirectoryUser

    kim = people.from_directory(
        session,
        DirectoryUser("oid-kim", "Kim", "kim@example.edu", "kim.upn@example.edu"),
        "tenant",
        None,
    )
    session.commit()
    text = "Email,Title,Year\nkim.upn@example.edu,Lens,1\n"
    dossier_upload.apply(session, exercise.public_id, text, "upsert", None)
    (entry,) = candidates.listing(session, exercise.public_id)
    assert entry.person_id == kim.id
    seen = dossier_upload.preview(session, exercise.public_id, text)
    assert (seen.adds, seen.changes, seen.removes) == (0, 0, 0)


def test_the_preview_writes_nothing(session: Session, exercise: Exercise) -> None:
    """The preview runs the upload in a savepoint and rolls it back."""
    seen = dossier_upload.preview(session, exercise.public_id, FILE)
    assert seen.adds == 3
    assert candidates.listing(session, exercise.public_id) == ()


def test_a_quote_left_open_refuses_the_file(session: Session, exercise: Exercise) -> None:
    """Codex on #4337: an unterminated quote is a bad row, so Replace never
    removes an entry the file holds past it."""
    dossier_upload.apply(session, exercise.public_id, FILE, "upsert", None)
    text = 'Email,Title,Year,Notes\nann@example.edu,Lens,2,"unfinished\nbo@example.edu,Pump,1,x\n'
    seen = dossier_upload.preview(session, exercise.public_id, text)
    assert seen.bad and "could not be read" in seen.bad[0]
    with pytest.raises(dossier_upload.BadRows):
        dossier_upload.apply(session, exercise.public_id, text, "replace", None)


def test_the_preview_reads_people_as_the_upload_does(session: Session, exercise: Exercise) -> None:
    """Codex on #4337: when a stored person's mail and sign-in name now name
    two directory accounts, a file holding both with one title is two
    people's dossiers, in the preview as in the upload."""
    from applydesk import directory_check, people
    from cordware.graph import DirectoryUser, Outcome

    people.from_directory(
        session,
        DirectoryUser("oid-a", "Al", "al@example.edu", "al.upn@example.edu"),
        "tenant",
        None,
    )
    session.commit()
    other = DirectoryUser("oid-b", "Bea", "bea@example.edu", "al.upn@example.edu")
    al = DirectoryUser("oid-a", "Al", "al@example.edu", "al.new@example.edu")
    lookup = directory_check.Lookup(
        {
            "al@example.edu": Outcome("OK", "mail", al),
            "al.upn@example.edu": Outcome("OK", "upn", other),
        }
    )
    text = "Email,Title,Year\nal@example.edu,Lens,1\nal.upn@example.edu,Lens,2\n"
    seen = dossier_upload.preview(
        session, exercise.public_id, text, None, lookup=lookup, tenant_id="tenant"
    )
    assert (seen.rows, seen.bad, seen.adds) == (2, (), 2)
    assert candidates.listing(session, exercise.public_id) == ()
