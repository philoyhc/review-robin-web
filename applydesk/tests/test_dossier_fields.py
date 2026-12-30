"""A *Create dossiers* dossier's own fields (segment AD4G rung 2,
`applydesk/dossier_fields.py`): keyed ``d<n>`` for life, a rename keeping
the key and a removed field retired; each field's shape checked; fixed once
the stage is published; a type change refused while an entry holds a
value; a value checked by the Form's own rules; the save audited."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import replace

import pytest
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from applydesk import db, dossier_fields, local_seed
from applydesk.dossier_fields import Field, Refused
from applydesk.models import AuditEvent, Candidate, DossierField, Exercise
from applydesk.models import Stage as StageRow

pytestmark = pytest.mark.usefixtures("applydesk_db")


@pytest.fixture
def session() -> Iterator[Session]:
    s = db.new_session()
    yield s
    s.close()


@pytest.fixture
def exercise(session: Session) -> Exercise:
    """The local seed's Create dossiers exercise, its stage back to draft so
    its fields may change."""
    made = next(m for m in local_seed.seed_local() if m.name == local_seed.CREATE_DOSSIERS)
    found = session.scalars(select(Exercise).where(Exercise.public_id == made.public_id)).one()
    session.execute(
        update(StageRow)
        .where(StageRow.exercise_id == found.id, StageRow.kind == "candidates")
        .values(status="draft")
    )
    session.flush()
    return found


DEPT = Field("", "Department", "list", options="Physics, Chemistry", exclusive=True)
YEAR = Field("", "Year", "integer", min="1", max="4", required=True)


def test_keys_are_minted_kept_through_a_rename_and_never_reused(
    session: Session, exercise: Exercise
) -> None:
    saved = dossier_fields.save(session, exercise, [DEPT, YEAR], None)
    assert [f.key for f in saved] == ["d1", "d2"]
    # A rename keeps its key; one not sent is retired.
    renamed = Field("d1", "School", "list", options="Physics, Chemistry")
    saved = dossier_fields.save(session, exercise, [renamed], None)
    assert [(f.key, f.label) for f in saved] == [("d1", "School")]
    retired = session.scalars(
        select(DossierField).where(
            DossierField.exercise_id == exercise.id, DossierField.key == "d2"
        )
    ).one()
    assert retired.retired_at is not None
    # A new field never takes a key held before.
    saved = dossier_fields.save(session, exercise, [renamed, Field("", "Notes")], None)
    assert [f.key for f in saved] == ["d1", "d3"]
    events = session.scalar(
        select(func.count())
        .select_from(AuditEvent)
        .where(
            AuditEvent.event_type == "dossier_field.saved",
            AuditEvent.exercise_id == exercise.id,
        )
    )
    assert events == 3
    # Saving the same again changes nothing and records nothing.
    dossier_fields.save(session, exercise, list(saved), None)
    again = session.scalar(
        select(func.count())
        .select_from(AuditEvent)
        .where(
            AuditEvent.event_type == "dossier_field.saved",
            AuditEvent.exercise_id == exercise.id,
        )
    )
    assert again == 3


@pytest.mark.parametrize(
    ("sent", "key"),
    [
        ([Field("", "  ")], "label"),
        ([Field("", "Email")], "reserved"),
        ([Field("", " title ")], "reserved"),
        ([Field("", "Area", "photo")], "type"),
        ([Field("", "Area", "list", options=" , ")], "options"),
        ([Field("", "Weeks", "integer", min="x")], "bounds"),
        ([Field("", "Weeks", "integer", min="5", max="2")], "bounds"),
        ([Field("", "Area"), Field("", " area ")], "twice"),
        ([Field("", "Notes", "string", max="10.0")], "bounds"),
        ([Field("", "Notes", "string", min="1e1")], "bounds"),
    ],
)
def test_a_bad_shape_is_refused(
    session: Session, exercise: Exercise, sent: list[Field], key: str
) -> None:
    with pytest.raises(Refused) as refused:
        dossier_fields.save(session, exercise, sent, None)
    assert refused.value.key == key


def test_fixed_once_create_dossiers_is_published(session: Session, exercise: Exercise) -> None:
    saved = dossier_fields.save(session, exercise, [DEPT], None)
    session.execute(
        update(StageRow)
        .where(StageRow.exercise_id == exercise.id, StageRow.kind == "candidates")
        .values(status="published")
    )
    session.flush()
    assert dossier_fields.fixed(session, exercise)
    assert dossier_fields.save(session, exercise, list(saved), None) == saved  # unchanged
    with pytest.raises(Refused) as refused:
        dossier_fields.save(session, exercise, [*saved, YEAR], None)
    assert refused.value.key == "fixed"


def test_a_type_change_waits_for_no_value(session: Session, exercise: Exercise) -> None:
    (dept,) = dossier_fields.save(session, exercise, [DEPT], None)
    as_text = Field(dept.key, "Department", "string")
    assert dossier_fields.save(session, exercise, [as_text], None)[0].type == "string"
    entry = session.scalars(select(Candidate).where(Candidate.exercise_id == exercise.id)).first()
    assert entry is not None
    entry.fields = {dept.key: "Physics"}
    session.flush()
    with pytest.raises(Refused) as refused:
        dossier_fields.save(
            session, exercise, [Field(dept.key, "Department", "list", options="Physics")], None
        )
    assert refused.value.key == "in_use"


def test_a_held_value_already_refused_does_not_block_a_rename(
    session: Session, exercise: Exercise
) -> None:
    """AP8's cold read: "3.0" was taken for a whole number before the plain
    digits rule; a rename is not what breaks it, a tighter maximum over a
    good value still is."""
    (year,) = dossier_fields.save(session, exercise, [YEAR], None)
    entry = session.scalars(select(Candidate).where(Candidate.exercise_id == exercise.id)).first()
    assert entry is not None
    entry.fields = {year.key: "3.0"}
    session.flush()
    renamed = replace(year, label="Year of study")
    assert dossier_fields.save(session, exercise, [renamed], None)[0].label == "Year of study"
    entry.fields = {year.key: "3"}
    session.flush()
    with pytest.raises(Refused) as refused:
        dossier_fields.save(session, exercise, [replace(renamed, max="2")], None)
    assert refused.value.key == "in_use"


def test_a_value_takes_the_form_s_rules() -> None:
    assert dossier_fields.check(YEAR, "") == "An answer is required."
    assert dossier_fields.check(YEAR, "5") == "At most 4."
    assert dossier_fields.check(YEAR, "2.5") == "A whole number, in digits."
    assert dossier_fields.check(YEAR, "3") == ""
    assert dossier_fields.check(DEPT, "Biology") == "Choose from the options given."
    assert dossier_fields.check(DEPT, "Physics") == ""


def test_create_dossiers_shows_its_fields_sub_card(session: Session, exercise: Exercise) -> None:
    """Rung 3, scaffold: a *Dossier fields* sub-card on Create dossiers, its
    rows drawn from the saved fields, its controls not yet wired."""
    from fastapi.testclient import TestClient

    from applydesk.tests._host import host_with

    session.commit()  # the stage back to draft, as the page reads it
    client = TestClient(host_with(("applydesk",))[0])
    url = f"/applydesk/operator/exercises/{exercise.public_id}/process"
    page = client.get(url).text
    assert '<span class="gsec-t">Dossier fields</span>' in page
    assert "No dossier fields yet." in page
    assert 'data-df-act="add">+Field' in page  # live on a draft (rung 4)
    dossier_fields.save(session, exercise, [DEPT, YEAR], None)
    session.commit()
    page = client.get(url).text
    # The cards alone, not the new items' templates after them.
    cards = page[page.index('id="pc-cards"') : page.index('<template id="pc-new-stage">')]
    assert cards.count('class="pr-row" data-df="') == 2
    assert "data-gsec-sum>Department · Year<" in cards
    assert "Integer · Required" in cards


def test_process_s_save_keeps_the_fields_and_refuses_a_bad_one() -> None:
    """Rung 4: the fields travel with Process's *Save*; none sent (no
    Create dossiers on the page) leaves them; a bad one refuses the save."""
    from applydesk.tests.test_new_exercise import _client, _create, _post_process, _stage

    client = _client()
    made = _create(client)
    sent = {
        "stages": [_stage("People", candidates=True), _stage("Review")],
        "dossier_fields": [
            {
                "key": "",
                "label": "Department",
                "type": "list",
                "options": "Physics, Chemistry",
                "exclusive": True,
                "required": True,
            },
            {"key": "", "label": "Year", "type": "integer", "min": "1", "max": "4"},
        ],
    }
    assert _post_process(client, made, sent).status_code == 200
    assert [(f.key, f.label) for f in dossier_fields.of(made)] == [
        ("d1", "Department"),
        ("d2", "Year"),
    ]
    # Left alone when the page sends none.
    assert _post_process(client, made, {"stages": sent["stages"]}).status_code == 200
    assert len(dossier_fields.of(made)) == 2
    bad = {**sent, "dossier_fields": [{"key": "", "label": "Email", "type": "string"}]}
    refused = _post_process(client, made, bad)
    assert refused.status_code == 400 and "the CSV's own column" in refused.json()["error"]
    assert len(dossier_fields.of(made)) == 2


def test_a_key_sent_twice_is_not_one_row_twice(session: Session, exercise: Exercise) -> None:
    """Codex on #4334: the second field sent with a live key is a new one,
    so no field sent is lost."""
    (first,) = dossier_fields.save(session, exercise, [Field("", "First")], None)
    saved = dossier_fields.save(
        session, exercise, [Field(first.key, "First"), Field(first.key, "Second")], None
    )
    assert [(f.key, f.label) for f in saved] == [("d1", "First"), ("d2", "Second")]


def test_a_save_reverting_create_dossiers_may_change_its_fields() -> None:
    """Codex on #4336: fixed only while Create dossiers is published before
    the save and after it; one save may revert it and change the fields,
    and one keeping it published may not."""
    from applydesk.tests.test_new_exercise import _client, _create, _post_process, _stage

    client = _client()
    made = _create(client)
    dept = {"key": "", "label": "Department", "type": "string"}
    published = _stage("People", candidates=True, published=True)
    review = _stage("Review")
    # Published by the save that defines its fields: kept.
    sent = {"stages": [published, review], "dossier_fields": [dept]}
    assert _post_process(client, made, sent).status_code == 200, "publish"
    assert [f.label for f in dossier_fields.of(made)] == ["Department"]
    session = db.new_session()
    try:
        keys = list(
            session.scalars(
                select(StageRow.key)
                .join(Exercise, Exercise.id == StageRow.exercise_id)
                .where(Exercise.public_id == made, StageRow.retired_at.is_(None))
                .order_by(StageRow.position)
            )
        )
    finally:
        session.close()
    published, review = {**published, "key": keys[0]}, {**review, "key": keys[1]}
    sent = {"stages": [published, review]}
    renamed = {"key": "d1", "label": "School", "type": "string"}
    kept = _post_process(client, made, {**sent, "dossier_fields": [renamed]})
    assert kept.status_code == 400 and "Revert it to draft" in kept.json()["error"]
    # A stale page is told so first, not that the fields are fixed (cold read).
    stale = _post_process(client, made, {**sent, "dossier_fields": [renamed], "revision": 0})
    assert stale.status_code == 409 and "Reload" in stale.json()["error"]
    # An unchanged save from the published page keeps them.
    same = {"key": "d1", "label": "Department", "type": "string"}
    again = _post_process(client, made, {**sent, "dossier_fields": [same]})
    assert again.status_code == 200, again.text
    # More than the most says so (cold read).
    many = [{"key": "", "label": f"F{i}", "type": "string"} for i in range(41)]
    over = _post_process(client, made, {**sent, "dossier_fields": many})
    assert over.status_code == 400 and over.json()["error"] == "At most 40 dossier fields."
    draft = {**published, "published": False}
    reverted = _post_process(client, made, {"stages": [draft, review], "dossier_fields": [renamed]})
    assert reverted.status_code == 200, reverted.text
    assert [f.label for f in dossier_fields.of(made)] == ["School"]


def test_a_change_its_held_values_would_break_is_refused(
    session: Session, exercise: Exercise
) -> None:
    """Author, 2026-12-01: a field whose entries hold values takes no change
    those values would break; widening it, or making it Required, is open
    (a blank is not held: an entry added through the search has none)."""
    (dept,) = dossier_fields.save(session, exercise, [DEPT], None)
    entry = session.scalars(select(Candidate).where(Candidate.exercise_id == exercise.id)).first()
    assert entry is not None
    entry.fields = {dept.key: "Chemistry"}
    session.flush()
    narrowed = Field(dept.key, "Department", "list", options="Physics", exclusive=True)
    with pytest.raises(Refused) as refused:
        dossier_fields.save(session, exercise, [narrowed], None)
    assert refused.value.key == "in_use" and "“Chemistry”" in str(refused.value)
    wider = Field(dept.key, "Department", "list", options="Physics, Chemistry, Biology")
    assert dossier_fields.save(session, exercise, [replace(wider, required=True)], None)
    year = Field("", "Year", "integer", max="9")
    (_, y) = dossier_fields.save(session, exercise, [wider, year], None)
    entry.fields = {dept.key: "Physics", y.key: "7"}
    session.flush()
    with pytest.raises(Refused):
        dossier_fields.save(session, exercise, [wider, replace(y, max="5")], None)
    assert dossier_fields.save(session, exercise, [wider, replace(y, max="8")], None)
