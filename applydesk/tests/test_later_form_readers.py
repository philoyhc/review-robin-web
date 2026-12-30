"""The readers of a later Form's application (segment AD4F rung 5): it is
on its Create dossiers dossier's row and page, in Extract, and read by
rules, nominated sources and evaluators as that dossier's."""

from __future__ import annotations

import html
import re
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from applydesk import (
    candidates,
    db,
    extract,
    rules,
    sample_data,
    stages,
    submissions,
    visibility,
    visibility_grid,
    workflow,
)
from applydesk.models import Application, Candidate, Dossier, Exercise, Person, ViewItem
from applydesk.tests._host import host_with
from applydesk.tests._later_form import later_form

pytestmark = pytest.mark.usefixtures("applydesk_db")

ME = "admin@example.edu"  # the tests' fake account (`conftest`)


@pytest.fixture
def session() -> Iterator[Session]:
    s = db.new_session()
    yield s
    s.close()


@pytest.fixture
def exercise(session: Session) -> Exercise:
    public_id = later_form([(ME, "Mine", "Physics", "Seen before"), (ME, "Other", "", "")])
    row = session.scalars(select(Exercise).where(Exercise.public_id == public_id)).one()
    visibility.seed(session, row, ["q1", "q2", "q3", "d2"], None)  # d1, d3 kept back
    session.commit()
    return row


@pytest.fixture
def client() -> TestClient:
    return TestClient(host_with(("applydesk",))[0])


def _dossier(session: Session, title: str = "Mine") -> str:
    return session.scalars(
        select(Dossier.public_id)
        .join(Candidate, Candidate.id == Dossier.candidate_id)
        .where(Candidate.title == title)
    ).one()


def _me(session: Session) -> Person:
    found = candidates.on_record(session, ME)
    assert found is not None
    return found


def _draft(session: Session, exercise: Exercise, plain: str = "Said here") -> Application:
    draft = submissions.start(session, exercise, _me(session), _dossier(session))
    draft = submissions.save(
        session,
        exercise,
        draft,
        _me(session),
        {"q1": "Chemistry", "q3": plain},
        draft.revision,
    )
    session.commit()
    return draft


def _submit(session: Session, exercise: Exercise, app: Application) -> None:
    broken = submissions.submit(
        session,
        exercise,
        app,
        _me(session),
        dict(app.answers or {}),
        app.revision,
        lambda _p, _a: True,
    )
    assert not broken


def _submitted(session: Session, exercise: Exercise) -> Application:
    draft = _draft(session, exercise)
    _submit(session, exercise, draft)
    session.commit()
    return draft


def _row(exercise: Exercise, dossier_id: str) -> stages.Row:
    rows = stages.plan_of(exercise.public_id).rows
    assert len(rows) == 2  # one per dossier, whatever was applied for
    return next(r for r in rows if r.dossier.public_id == dossier_id)


def _tr(page: str, dossier_id: str) -> str:
    found = re.search(rf'<tr[^>]*data-ap-name="{dossier_id}".*?</tr>', page, re.S)
    assert found
    return html.unescape(found[0])


def test_the_application_is_on_its_dossiers_row(session: Session, exercise: Exercise) -> None:
    mine = _dossier(session)
    draft = _draft(session, exercise)
    held = _row(exercise, mine).dossier
    assert held.later is not None and held.later.public_id == draft.public_id
    assert held.key == mine and held.enterable
    assert held.answered is None  # a draft's answers are the applicant's alone
    _submit(session, exercise, draft)
    session.commit()
    held = _row(exercise, mine).dossier
    assert held.answered is not None and held.key == mine and held.state == stages.CANDIDATE


def test_a_new_application_takes_a_withdrawn_ones_place(
    session: Session, exercise: Exercise
) -> None:
    first = _submitted(session, exercise)
    submissions.withdraw(session, exercise, first, _me(session), "")
    session.commit()
    held = _row(exercise, _dossier(session)).dossier
    assert held.later is not None and held.later.state == "Withdrawn"
    assert held.answered is None and held.enterable
    again = _draft(session, exercise)
    held = _row(exercise, _dossier(session)).dossier
    assert held.later is not None and held.later.public_id == again.public_id


def test_a_removed_dossiers_application_is_no_row(session: Session, exercise: Exercise) -> None:
    _submitted(session, exercise)
    dossier_id = _dossier(session)
    entry = session.scalars(select(Candidate.id).where(Candidate.title == "Mine")).one()
    assert candidates.remove(session, exercise.public_id, entry, None)
    session.commit()
    rows = stages.plan_of(exercise.public_id).rows
    assert [r.dossier.public_id for r in rows] == [_dossier(session, "Other")]
    assert sample_data.by_dossier(exercise.public_id, dossier_id) is None


def test_the_dossiers_page_shows_its_state(
    session: Session, exercise: Exercise, client: TestClient
) -> None:
    app = _submitted(session, exercise)
    page = client.get(f"/applydesk/operator/exercises/{exercise.public_id}/dossiers").text
    row = _tr(page, _dossier(session))
    assert f'data-form-app="{app.public_id}"' in row and 'data-app-state="Submitted"' in row
    assert "By hand" in row and "Return to draft" in row and "Said here" in row
    other = _tr(page, _dossier(session, "Other"))
    assert "data-form-app" not in other and "Return to draft" not in other


def test_extract_carries_the_answers_once_submitted(session: Session, exercise: Exercise) -> None:
    mine = _dossier(session)
    e = sample_data.exercise(exercise.public_id)
    assert e is not None
    draft = _draft(session, exercise)

    def row(drafts: bool = False) -> dict[str, str]:
        header, body = extract.applications(e, "all", drafts)
        assert len(body) == 2
        # Department is a question and a field: the first is the answer.
        found = next(r for r in body if r[1] == mine)
        return dict(reversed(list(zip(header, found, strict=True))))

    assert row()["state"] == "By hand" and row()["Plain"] == ""
    assert row(drafts=True)["state"] == "Draft"
    _submit(session, exercise, draft)
    session.commit()
    got = row()
    assert got["application_id"] == draft.public_id and got["state"] == "Submitted"
    assert got["Plain"] == "Said here" and got["Department"] == "Chemistry"
    assert got["Note"] == "Seen before"
    header, _ = extract.applications(e, "all")
    assert header.count("Note") == 1  # shown only: the field's column alone
    assert [draft.public_id, ""] == sorted((r[1] for r in extract.alias_key(e)[1]), reverse=True)


def test_a_rule_reads_its_answers_and_its_fields(session: Session, exercise: Exercise) -> None:
    _submitted(session, exercise)
    plan = stages.plan_of(exercise.public_id)
    mine = _dossier(session)
    rows = rules.rows_of(
        plan, sample_data.answers_of(exercise.public_id), {}, {mine: {"d1": "Chemistry"}}
    )
    said = next(r for r in rows if r.app == mine)
    assert said.answers["q1"] == "Chemistry" and said.answers["d1"] == "Chemistry"
    assert said.rank == 1


def test_a_gate_before_the_form_leaves_withdrawal_open(
    session: Session, exercise: Exercise, monkeypatch: pytest.MonkeyPatch
) -> None:
    app = _submitted(session, exercise)
    mine = _dossier(session)
    plan = stages.plan_of(exercise.public_id)
    gate = stages.Gate("g1", 1, "Early", "RRW")
    row = _row(exercise, mine)
    made, form = plan.stages[0], plan.stages[1]
    early = stages.Stage(2, "Early", None, (gate,))
    entered = stages.Row(row.dossier, {"g1": stages.Cell("Entered")})
    monkeypatch.setattr(workflow, "gate_sent", lambda *_: ("Results in", ""))
    for order, closed in (
        ((made, early, form), {}),
        ((made, form, early), {app.public_id: "Early"}),
    ):
        now = stages.Plan(order, (entered,), exercise.public_id)
        monkeypatch.setattr(stages, "plan_of", lambda _, now=now: now)
        assert workflow.closed_by(exercise.public_id) == closed


def test_the_dossier_pages_show_fields_and_answers(
    session: Session, exercise: Exercise, client: TestClient
) -> None:
    mine = _dossier(session)
    at = f"/exercises/{exercise.public_id}/dossiers/{mine}"
    _draft(session, exercise)
    page = client.get(f"/applydesk/me{at}")
    assert page.status_code == 200
    assert "Seen before" in page.text and "Said here" not in page.text  # a draft's stay unread
    app = session.scalars(select(Application).where(Application.exercise_id == exercise.id)).one()
    _submit(session, exercise, app)
    session.commit()
    page = html.unescape(client.get(f"/applydesk/me{at}").text)
    assert "<h1>Mine</h1>" in page and "Said here" in page
    assert page.count("<dt>Note</dt>") == 1
    told = html.unescape(client.get(f"/applydesk/operator{at}").text)
    assert "Said here" in told and "Seen before" in told and app.public_id in told


def test_a_blind_exercise_names_nobody(
    session: Session, exercise: Exercise, client: TestClient
) -> None:
    session.execute(
        update(Exercise).where(Exercise.id == exercise.id).values(blind=True, revision=1)
    )
    session.commit()
    at = f"/applydesk/me/exercises/{exercise.public_id}/dossiers/{_dossier(session)}"
    page = client.get(at).text
    main = page[page.index("<h1>") :]
    assert "A dossier" in main and "Redacted" in main
    assert "Mine" not in main and ME not in main
    assert "<title>Dossier" in page


def test_the_applicants_page_shows_the_field(
    session: Session, exercise: Exercise, client: TestClient
) -> None:
    app = _submitted(session, exercise)
    page = html.unescape(
        client.get(
            f"/applydesk/me/exercises/{exercise.public_id}/applications/{app.public_id}"
        ).text
    )
    # In the form's order, a *Show only* question with its field's value.
    said = re.findall(r"<dt>(Department|Note|Plain)</dt><dd[^>]*>\s*([^<]*?)\s*<", page)
    assert said == [("Department", "Chemistry"), ("Note", "Seen before"), ("Plain", "Said here")]


def test_an_answer_read_through_its_field_is_shown_to_evaluators(
    session: Session, exercise: Exercise
) -> None:
    """The views name *Department*'s field and not its question: the answer
    written back is read, so the applicant's page must not say otherwise."""
    app = _submitted(session, exercise)
    session.execute(delete(ViewItem).where(ViewItem.exercise_id == exercise.id))
    visibility.seed(session, exercise, ["d1"], None)
    session.commit()
    found = sample_data.exercise(exercise.public_id)
    mine = sample_data.application(exercise.public_id, app.public_id)
    assert found is not None and mine is not None
    shown, hidden = visibility_grid.evaluators_split(found, mine, {"d2": "Seen before"})
    assert [label for label, _, _ in shown] == ["Department"]
    assert [label for label, _, _ in hidden] == ["Note", "Plain"]


def test_a_gate_before_the_form_cannot_name_its_answers(
    exercise: Exercise, monkeypatch: pytest.MonkeyPatch
) -> None:
    made, form = stages.plan_of(exercise.public_id).stages
    before = stages.Stage(2, "Early", None, (stages.Gate("g1", 1, "Early", "RRW"),))
    after = stages.Stage(4, "Late", None, (stages.Gate("g2", 2, "Late", "RRW"),))
    plan = stages.Plan((made, before, form, after), (), exercise.public_id)
    monkeypatch.setattr(stages, "plan_of", lambda _: plan)
    offers = visibility_grid.offers(visibility_grid.grid(exercise.public_id))
    assert ("g1", "q1") not in offers and ("g2", "q1") in offers
    assert ("g1", "d1") in offers  # a field is there from the start


def test_a_field_shown_past_its_questions_ceiling_is_flagged(
    exercise: Exercise, monkeypatch: pytest.MonkeyPatch
) -> None:
    """*Department* is kept from evaluators while the field its answer is
    written to is shown to them; a *Show only* question writes nothing."""
    made, form = stages.plan_of(exercise.public_id).stages
    after = stages.Stage(3, "Late", None, (stages.Gate("g1", 1, "Late", "RRW"),))
    plan = stages.Plan((made, form, after), (), exercise.public_id)
    monkeypatch.setattr(stages, "plan_of", lambda _: plan)
    grid = visibility_grid.grid(exercise.public_id)
    items = {it.key: it for g in grid.groups for it in g.items}
    assert items["d1"].writers == (("q1", "Department"),)
    assert items["d2"].writers == items["q1"].writers == ()

    def flagged(ceiling: str, *shown: str) -> bool:
        views = visibility.Views(True, {"g1": frozenset(shown)}, {}, {"q1": ceiling})
        return visibility_grid.past_ceiling(views, items["d1"], "q1", grid.views)

    assert flagged("evaluators", "d1") and flagged("both", "d1")
    assert not flagged("evaluators")  # the field is shown to nobody
    assert not flagged("", "d1") and not flagged("candidates", "d1")
