"""Where a dossier field is read (segment AD4G rung 5b): a column each on
Dossiers, saying whether evaluators see it; Extract's applications file;
and a rule's ruling-30 condition, offered, named and evaluated off a
Create dossiers dossier's own fields."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update

from applydesk import (
    db,
    dossier_fields,
    dossier_upload,
    dossiers,
    extract,
    rules,
    sample_data,
    stages,
    visibility,
)
from applydesk.dossier_fields import Field
from applydesk.models import Exercise
from applydesk.models import Stage as StageRow
from applydesk.tests._host import host_with
from applydesk.tests.test_candidate_dossiers import _exercise

pytestmark = pytest.mark.usefixtures("applydesk_db")

DEPT = Field("", "Department", "list", options="Physics, Chemistry", exclusive=True)
AREAS = Field("", "Areas", "list", options="Optics, Ions", exclusive=False)


def _filled(*, published: bool) -> str:
    """A Create dossiers exercise with two fields and two entries filled
    by a CSV; published, so each has its dossier."""
    ex = _exercise(form=False, published=False)
    session = db.new_session()
    try:
        exercise = session.scalars(select(Exercise).where(Exercise.public_id == ex)).one()
        dossier_fields.save(session, exercise, [DEPT, AREAS], None)
        # Segment AD2V: every gate's view shows Department, not Areas.
        visibility.seed(session, exercise, ["d1"])
        if published:
            session.execute(
                update(StageRow)
                .where(StageRow.exercise_id == exercise.id)
                .values(status="published")
            )
        text = (
            "Email,Department,Areas\n"
            'ann@example.edu,Physics,"Optics, Ions"\n'
            "bob@example.edu,Chemistry,\n"
        )
        dossier_upload.apply(session, ex, text, "upsert", None)
        session.commit()
    finally:
        session.close()
    return ex


@pytest.mark.parametrize("published", [True, False])
def test_dossiers_shows_a_column_per_field(published: bool) -> None:
    ex = _filled(published=published)
    client = TestClient(host_with(("applydesk",))[0], follow_redirects=False)
    page = client.get(f"/applydesk/operator/exercises/{ex}/dossiers").text
    assert 'data-ap-sort="df:d1">Department' in page and 'data-ap-sort="df:d2">Areas' in page
    assert page.count("Who reads it: Visibility</span>") == 2  # no ceiling set (AD2V)
    assert 'data-df-cell="d2" data-v="Optics; Ions">Optics; Ions<' in page
    assert 'data-df-cell="d2" data-v="">—<' in page
    if published:  # a rule reads the single values off each dossier's row
        assert 'data-answers="{&#34;d1&#34;: &#34;Physics&#34;}"' in page


def test_extract_s_applications_file_carries_the_fields() -> None:
    ex = _filled(published=True)
    found = sample_data.exercise(ex)
    assert found is not None
    header, rows = extract.applications(found)
    assert header[-2:] == ("Department", "Areas")
    assert [r[0] for r in rows] == ["", ""]  # no application ID
    assert [(r[2], r[4], r[-2], r[-1]) for r in rows] == [
        ("ann@example.edu", "By hand", "Physics", "Optics; Ions"),
        ("bob@example.edu", "By hand", "Chemistry", ""),
    ]


def test_a_rule_reads_a_choose_one_field() -> None:
    ex = _filled(published=True)
    lists = sample_data.rule_lists(ex)
    assert lists["d1"].options == ("Physics", "Chemistry")
    assert "d2" not in lists  # choose any: not a ruling-30 condition
    rule = stages.Rule((("form", "d1", "is", "Physics"),), "Yes", "No")
    out = stages.Outcome("o1", 1, "Physicist", ("Yes", "No"), None, "", rule=rule)
    plan = stages.plan_of(ex)
    held = stages.Plan((stages.Stage(1, "Decide", None, columns=(out,)),), plan.rows, ex)
    assert stages.rule_text(held, out).startswith("Department is Physics → Yes")
    assert stages.rule_problems(held, out, lists) == ()
    gone = dict(lists)
    del gone["d1"]
    assert stages.rule_problems(held, out, gone) == (
        "reads a dossier field no longer kept as a choose-one List field",
    )
    rows = rules.rows_of(held, lambda _a: {}, {}, dossier_fields.rule_values(ex))
    assert sorted(r.answers.get("d1", "") for r in rows) == ["Chemistry", "Physics"]


def test_process_s_save_checks_a_rule_against_the_fields_it_saves() -> None:
    """Cold read: one Save that drops a choose-one field a rule reads is
    refused, the check reading the fields as this save leaves them."""
    from applydesk.tests.test_new_exercise import PEOPLE, _client, _create, _post_process, _stage

    client = _client()
    made = _create(client)
    dept = {
        "key": "",
        "label": "Department",
        "type": "list",
        "options": "Physics, Chemistry",
        "exclusive": True,
    }
    outcome = {
        "key": "o1",
        "label": "Physicist",
        "due": "",
        "values": ["Yes", "No"],
        "weights": {},
        "rule": {"when": [["form", "d1", "is", "Physics"]], "then": "Yes", "otherwise": "No"},
        "applicants_email": False,
        "evaluators_email": False,
    }
    stages_ = [PEOPLE, _stage("Award", outcome=outcome)]
    first = _post_process(client, made, {"stages": stages_, "dossier_fields": [dept]})
    assert first.status_code == 200, first.text
    dropped = _post_process(client, made, {"stages": stages_, "dossier_fields": []})
    assert dropped.status_code == 400, dropped.text
    assert dropped.json()["error"] == (
        "Physicist's rule reads a dossier field no longer kept as a choose-one List field."
    )
    assert [f.key for f in dossier_fields.of(made)] == ["d1"]


def test_a_create_dossiers_dossier_has_its_page() -> None:
    """Author, 2026-12-01: a Create dossiers dossier opens its own page from
    Dossiers: its entry, its gates and outcomes, and its fields under
    Shown to evaluators or Not shown, as the gates' views name them."""
    ex = _filled(published=True)
    (ann,) = [h for h in dossiers.hand_rows(ex) if h.email.startswith("ann")]
    client = TestClient(host_with(("applydesk",))[0], follow_redirects=False)
    table = client.get(f"/applydesk/operator/exercises/{ex}/dossiers").text
    url = f"/applydesk/operator/exercises/{ex}/dossiers/{ann.dossier_id}"
    assert f'href="{url}"' in table
    page = client.get(url)
    assert page.status_code == 200
    text = page.text
    assert f"<h1>Dossier {ann.dossier_id}</h1>" in text and "Created by hand" in text
    shown = text[text.index('data-od-card="shown"') : text.index('data-od-card="not-shown"')]
    hidden = text[text.index('data-od-card="not-shown"') :]
    assert "<dt>Department</dt><dd>Physics</dd>" in shown and "Areas" not in shown
    assert "<dt>Areas</dt><dd>Optics; Ions</dd>" in hidden
    # Evaluators have a page for it since a later Form may be answered for it
    # (segment AD4F).
    assert f'href="/applydesk/me/exercises/{ex}/dossiers/{ann.dossier_id}"' in text
    assert client.get(f"/applydesk/operator/exercises/{ex}/dossiers/zzzzzzzzzz").status_code == 404


def test_extract_carries_a_create_dossiers_dossier_with_no_fields() -> None:
    """Author, 2026-12-01: a row per Create dossiers dossier always, its
    fields or none."""
    from applydesk.tests.test_candidate_dossiers import _add

    ex = _exercise(form=False, published=True)
    _add(ex, "cy@example.edu")
    found = sample_data.exercise(ex)
    assert found is not None
    header, rows = extract.applications(found)
    assert header == extract.APPLICATION_KEYS + tuple(c.label for c in extract._questions(ex))
    assert [(r[0], r[3], r[4]) for r in rows] == [("", "cy@example.edu", "By hand")]


def test_a_rule_reads_one_pick_kept_as_a_list() -> None:
    """Codex on #4338: a value uploaded while the field was choose-any is a
    one-item list; made choose-one, a rule still reads it."""
    assert dossier_fields.rule_view({"d1": ["Physics"], "d2": ["A", "B"], "d3": "x"}) == {
        "d1": "Physics",
        "d3": "x",
    }


def test_a_save_reverting_create_dossiers_checks_rules_against_its_fields() -> None:
    """Codex on #4338: one Save that reverts Create dossiers and drops a
    field a rule reads is refused, the rules read against the fields it
    leaves; a retired field's stored values are never read."""
    from applydesk.tests.test_new_exercise import _client, _create, _post_process, _stage

    client = _client()
    made = _create(client)
    dept = {
        "key": "",
        "label": "Department",
        "type": "list",
        "options": "Physics, Chemistry",
        "exclusive": True,
    }
    outcome = {
        "key": "o1",
        "label": "Physicist",
        "due": "",
        "values": ["Yes", "No"],
        "weights": {},
        "rule": {"when": [["form", "d1", "is", "Physics"]], "then": "Yes", "otherwise": "No"},
        "applicants_email": False,
        "evaluators_email": False,
    }
    people = _stage("People", candidates=True, published=True)
    sent = {"stages": [people, _stage("Award", outcome=outcome)], "dossier_fields": [dept]}
    assert _post_process(client, made, sent).status_code == 200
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
    draft = {**people, "key": keys[0], "published": False}
    award = _stage("Award", outcome=outcome, key=keys[1])
    dropped = _post_process(client, made, {"stages": [draft, award], "dossier_fields": []})
    assert dropped.status_code == 400, dropped.text
    assert "dossier field no longer kept" in dropped.json()["error"]
    assert [f.key for f in dossier_fields.of(made)] == ["d1"]
    assert dossier_fields.rule_view({"d1": "Physics", "d9": "x"}, {"d1"}) == {"d1": "Physics"}


def test_extract_s_preview_lists_the_fields_the_file_carries() -> None:
    """Codex on #4338: the Extract page's column list is the file's own."""
    ex = _filled(published=True)
    found = sample_data.exercise(ex)
    assert found is not None
    header, _ = extract.applications(found)
    assert extract.of(found).application_columns == header
    assert header[-2:] == ("Department", "Areas")


def test_a_reverting_save_may_add_a_rule_on_a_field_it_makes_choose_one() -> None:
    """Codex on #4338: one Save that reverts Create dossiers, makes a
    choose-any field choose-one and adds a rule reading it is kept, its
    rules read against the fields it keeps."""
    from applydesk.tests.test_new_exercise import _client, _create, _post_process, _stage

    client = _client()
    made = _create(client)
    areas = {"key": "", "label": "Area", "type": "list", "options": "Ions, Optics"}
    people = _stage("People", candidates=True, published=True)
    first = {"stages": [people, _stage("Award")], "dossier_fields": [{**areas, "exclusive": False}]}
    assert _post_process(client, made, first).status_code == 200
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
    outcome = {
        "key": "o1",
        "label": "Ionic",
        "due": "",
        "values": ["Yes", "No"],
        "weights": {},
        "rule": {"when": [["form", "d1", "is", "Ions"]], "then": "Yes", "otherwise": "No"},
        "applicants_email": False,
        "evaluators_email": False,
    }
    stages_ = [
        {**people, "key": keys[0], "published": False},
        _stage("Award", outcome=outcome, key=keys[1]),
    ]
    one = {**areas, "key": "d1", "exclusive": True}
    kept = _post_process(client, made, {"stages": stages_, "dossier_fields": [one]})
    assert kept.status_code == 200, kept.text
    assert [(f.key, f.exclusive) for f in dossier_fields.of(made)] == [("d1", True)]


def test_the_outline_s_check_reads_the_fields_on_the_page() -> None:
    """Codex on #4338: the live rule check reads the dossier fields the page
    sends, so a rule on a field the page removes is flagged before Save."""
    from applydesk.tests.test_new_exercise import PEOPLE, _client, _create, _post_process, _stage

    client = _client()
    made = _create(client)
    dept = {
        "key": "",
        "label": "Department",
        "type": "list",
        "options": "Physics, Chemistry",
        "exclusive": True,
    }
    outcome = {
        "key": "o1",
        "label": "Physicist",
        "due": "",
        "values": ["Yes", "No"],
        "weights": {},
        "rule": {"when": [["form", "d1", "is", "Physics"]], "then": "Yes", "otherwise": "No"},
        "applicants_email": False,
        "evaluators_email": False,
    }
    stages_ = [PEOPLE, _stage("Award", outcome=outcome)]
    assert (
        _post_process(client, made, {"stages": stages_, "dossier_fields": [dept]}).status_code
        == 200
    )
    url = f"/applydesk/operator/exercises/{made}/process/problems"
    kept = client.post(url, json={"stages": stages_})
    assert kept.json()["problems"]["o1"] == []
    dropped = client.post(url, json={"stages": stages_, "dossier_fields": []})
    assert dropped.json()["problems"]["o1"] == [
        "reads a dossier field no longer kept as a choose-one List field"
    ]
