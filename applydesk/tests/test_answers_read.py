"""What reads an application's answers, and the form's close (segment AD4C
rung 3): an answer the applicant saved is shown and extracted in place of
the sample's derived one; an exercise made with New exercise says its
form's close from its timeline, never "Not set"."""

from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from applydesk import db, extract, local_seed, people, sample_data, stages, submissions
from applydesk.lookups import exercise_or_404
from applydesk.models import Exercise
from applydesk.tests._host import host_with

pytestmark = pytest.mark.usefixtures("applydesk_db")


@pytest.fixture
def open_form() -> str:
    return next(m for m in local_seed.seed_local() if m.name == local_seed.OPEN_FORM).public_id


def _saved(public_id: str) -> tuple[str, dict[str, str], dict[str, str]]:
    """An applicant's answers saved by a submit the mentor question
    refuses (it names at most one): kept as a draft, two mentors named."""
    session = db.new_session()
    try:
        exercise = session.scalars(select(Exercise).where(Exercise.public_id == public_id)).one()
        person = people.pending(session, "own.answers@example.edu", None)
        draft = submissions.start(session, exercise, person)
        asked = {c.label: c.key for c in submissions.cards(session, draft) if c.kind == "field"}
        sent: dict[str, Any] = {
            asked["Project title"]: "Rooftop bees",
            asked["Summary"]: "Bees, carefully.",
            asked["Area"]: "Environment",
            asked["Weeks it will run"]: "4",
            asked["Mentor"]: ["a@example.edu", "b@example.edu"],
        }
        found = submissions.submit(session, exercise, draft, person, sent, 0, lambda p, a: True)
        session.commit()
        return draft.public_id, found, asked
    finally:
        session.close()


def test_a_saved_answer_is_shown_and_extracted(open_form: str) -> None:
    app_id, found, asked = _saved(open_form)
    assert found == {asked["Mentor"]: "Name at most 1."}
    application = sample_data.application(open_form, app_id)
    assert application is not None
    e = exercise_or_404(open_form)
    shown, hidden = extract.form_answers(e, application)
    answers = dict(shown + hidden)
    assert answers["Project title"] == "Rooftop bees"
    assert answers["Mentor"] == "a@example.edu; b@example.edu"
    header, rows = extract.applications(e, rows="all", drafts=True)
    row = next(r for r in rows if r[0] == app_id)
    assert row[header.index("Project title")] == "Rooftop bees"
    # A rule's form condition reads the choose-one answer the applicant gave.
    assert sample_data.answers(open_form, application)[asked["Area"]] == "Environment"


def test_a_new_exercise_s_form_close_is_its_timeline_s(open_form: str) -> None:
    closes = stages.closes_text(open_form)
    assert closes != "Not set"
    client = TestClient(host_with(("applydesk",))[0])
    home = client.get(f"/applydesk/operator/exercises/{open_form}").text
    assert f"Applications close {closes}." in home
    # The {closes} placeholder an email fills (workflow.sample_values).
    from applydesk import workflow

    email = workflow.Email("Reminder", "", True, "reminder", "Applicants")
    assert workflow.sample_values(exercise_or_404(open_form), email)["closes"] == closes
    admin = client.get("/applydesk/admin/exercises").text
    assert closes in admin and stages.opens_text(open_form) in admin
