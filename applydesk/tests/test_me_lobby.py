"""The User Lobby (segment AD4H, `applydesk/me_lobby.py`): a row per
exercise the person takes part in (invited, or applied in; an open call
only once started), its current stage with a line, and a pill per form;
`/me` draws them, or the empty state."""

from __future__ import annotations

import dataclasses
from datetime import date, datetime

import pytest
from fastapi.testclient import TestClient

from applydesk import local_seed, me_lobby, sample_data, stages, submissions, timeline
from applydesk.eligibility import Reason
from applydesk.tests._host import host_with

pytestmark = pytest.mark.usefixtures("applydesk_db")

FORM = me_lobby._Form("Nomination form", 3)  # pyright: ignore[reportPrivateUsage]  -- the facts a row reads


def _app(exercise_id: str, public_id: str, state: str) -> sample_data.Application:
    base = sample_data.APPLICATIONS[0]
    return dataclasses.replace(base, exercise_id=exercise_id, public_id=public_id, state=state)


@pytest.fixture
def startable(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(submissions, "start_refusal", lambda _e, _p: "")


def _labels(pills: tuple[me_lobby.Pill, ...]) -> list[tuple[str, str]]:
    return [(p.label, p.state) for p in pills]


# --- Who has a row ----------------------------------------------------------


def test_an_open_call_is_listed_only_once_started(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(me_lobby, "_form", lambda _i: FORM)
    monkeypatch.setattr(me_lobby, "current_stage", lambda _e: ("Applications", ""))
    monkeypatch.setattr(submissions, "start_refusal", lambda _e, _p: "")
    a, b, c, d = sample_data.EXERCISES[:4]
    admitted: tuple[tuple[sample_data.Exercise, Reason], ...] = (
        (a, "open"),
        (b, "invited"),
        (c, "dossier"),
    )
    rows = me_lobby.rows(1, admitted, (_app(d.public_id, "x1", "Submitted"),), (a, b, c, d))
    assert {r.exercise.public_id for r in rows} == {b.public_id, c.public_id, d.public_id}
    started = me_lobby.rows(1, admitted, (_app(a.public_id, "x2", "Draft"),), (a, b, c))
    assert a.public_id in {r.exercise.public_id for r in started}


def test_rows_are_newest_created_first(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(me_lobby, "_form", lambda _i: FORM)
    monkeypatch.setattr(me_lobby, "current_stage", lambda _e: ("", ""))
    monkeypatch.setattr(submissions, "start_refusal", lambda _e, _p: "")
    old, new = (
        dataclasses.replace(e, created=at)
        for e, at in zip(
            sample_data.EXERCISES[:2], ("2026-01-01T00:00:00+00:00", "2026-06-01T00:00:00+00:00")
        )
    )
    rows = me_lobby.rows(1, ((old, "invited"), (new, "invited")), (), (old, new))
    assert [r.exercise.public_id for r in rows] == [new.public_id, old.public_id]


def test_an_application_in_an_exercise_not_shown_has_no_row() -> None:
    a = sample_data.EXERCISES[0]
    assert me_lobby.rows(1, (), (_app("gone", "x1", "Draft"),), (a,)) == ()


# --- Pills ------------------------------------------------------------------


@pytest.mark.usefixtures("startable")
def test_applications_are_titled_and_numbered_and_the_next_is_offered() -> None:
    e = sample_data.EXERCISES[0]
    apps = [_app(e.public_id, "x1", "Submitted"), _app(e.public_id, "x2", "Submitted")]
    pills = me_lobby.pills(e, apps, True, 1, FORM)
    assert _labels(pills) == [
        ("Nomination form 1", "Submitted"),
        ("Nomination form 2", "Submitted"),
        ("Nomination form 3", "Start"),
    ]
    assert pills[0].href == f"/me/exercises/{e.public_id}/applications/x1"
    assert pills[2].href == f"/me/exercises/{e.public_id}" and pills[2].tone == me_lobby.START


@pytest.mark.usefixtures("startable")
def test_no_next_while_a_draft_is_open_or_at_the_most() -> None:
    e = sample_data.EXERCISES[0]
    draft = me_lobby.pills(e, [_app(e.public_id, "x1", "Draft")], True, 1, FORM)
    assert _labels(draft) == [("Nomination form", "Draft")]
    one = dataclasses.replace(FORM, most=1)
    full = me_lobby.pills(e, [_app(e.public_id, "x1", "Submitted")], True, 1, one)
    assert _labels(full) == [("Nomination form", "Submitted")]


@pytest.mark.usefixtures("startable")
def test_a_withdrawn_application_frees_its_place() -> None:
    e = sample_data.EXERCISES[0]
    one = dataclasses.replace(FORM, most=1)
    pills = me_lobby.pills(e, [_app(e.public_id, "x1", "Withdrawn")], True, 1, one)
    assert _labels(pills) == [("Nomination form 1", "Withdrawn"), ("Nomination form 2", "Start")]


def test_an_invitee_with_none_reads_not_open_yet_or_closed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    e = sample_data.EXERCISES[0]
    monkeypatch.setattr(submissions, "start_refusal", lambda _e, _p: "no_form")
    assert _labels(me_lobby.pills(e, [], True, 1, FORM)) == [("Nomination form", "Not open yet")]
    monkeypatch.setattr(submissions, "start_refusal", lambda _e, _p: "closed")
    monkeypatch.setattr(me_lobby, "_not_yet", lambda _e: True)
    assert _labels(me_lobby.pills(e, [], True, 1, FORM)) == [("Nomination form", "Not open yet")]
    monkeypatch.setattr(me_lobby, "_not_yet", lambda _e: False)
    assert _labels(me_lobby.pills(e, [], True, 1, FORM)) == [("Nomination form", "Closed")]


def test_someone_no_longer_admitted_keeps_their_applications_only() -> None:
    e = sample_data.EXERCISES[0]
    pills = me_lobby.pills(e, [_app(e.public_id, "x1", "Submitted")], False, 1, FORM)
    assert _labels(pills) == [("Nomination form", "Submitted")]


# --- Current stage ----------------------------------------------------------


def _view(
    name: str, start: date | None, end: date | None, state: str, number: int = 1
) -> timeline.StageView:
    return timeline.StageView(number, name, start, end, "", state, 0.0, ())


def _timeline(
    monkeypatch: pytest.MonkeyPatch,
    today: date,
    *views: timeline.StageView,
    form: int = 0,
    window: stages.StageDates | None = None,
) -> sample_data.Exercise:
    e = dataclasses.replace(sample_data.EXERCISES[0], state="Published")
    monkeypatch.setattr(
        timeline,
        "of",
        lambda _e, _t=None, applicant=False: timeline.Timeline(views, None, None, today),
    )
    held = tuple(stages.Stage(v.number, v.name, None, form=v.number == form) for v in views)
    monkeypatch.setattr(stages, "plan_of", lambda _i: stages.Plan(held, ()))
    monkeypatch.setattr(stages, "form_window", lambda _i: window)
    return e


APPS = _view("Applications", date(2026, 12, 1), date(2027, 1, 15), "Next")
REVIEW = _view("Peer review", date(2027, 1, 20), date(2027, 2, 10), "Next", 2)


def test_the_stage_under_way_says_when_it_closes(monkeypatch: pytest.MonkeyPatch) -> None:
    """Author, 2026-11-29: the stage under way, *Closes <day>*."""
    review = dataclasses.replace(REVIEW, state="Now")
    e = _timeline(monkeypatch, date(2027, 1, 25), APPS, review)
    assert me_lobby.current_stage(e) == ("Peer review", "Closes 10 Feb 2027")


def test_before_the_first_or_in_a_gap_the_next_says_when_it_opens(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Author, 2026-11-29: not started, or between two stages, the next
    stage, *Opens <day>*."""
    before = _timeline(monkeypatch, date(2026, 11, 1), APPS, REVIEW)
    assert me_lobby.current_stage(before) == ("Applications", "Opens 1 Dec 2026")
    gap = _timeline(monkeypatch, date(2027, 1, 17), APPS, REVIEW)
    assert me_lobby.current_stage(gap) == ("Peer review", "Opens 20 Jan 2027")


def test_after_the_last_it_says_when_it_closed(monkeypatch: pytest.MonkeyPatch) -> None:
    after = _timeline(monkeypatch, date(2027, 3, 1), APPS, REVIEW)
    assert me_lobby.current_stage(after) == ("Peer review", "Closed 10 Feb 2027")


def test_the_form_s_stage_reads_the_form_s_own_window(monkeypatch: pytest.MonkeyPatch) -> None:
    """The form's open and close, inside its stage's dates."""
    form = stages.StageDates(datetime(2026, 12, 3, 9, 0), datetime(2027, 1, 10, 17, 0))
    ahead = _timeline(monkeypatch, date(2026, 11, 1), APPS, REVIEW, form=1, window=form)
    assert me_lobby.current_stage(ahead) == ("Applications", "Opens 3 Dec 2026")
    now = dataclasses.replace(APPS, state="Now")
    under_way = _timeline(monkeypatch, date(2026, 12, 5), now, REVIEW, form=1, window=form)
    assert me_lobby.current_stage(under_way) == ("Applications", "Closes 10 Jan 2027")
    # The cold read: inside the stage but before the form opens, it opens;
    # after the form closes, the next stage opens (no past *Closes*).
    early = _timeline(monkeypatch, date(2026, 12, 2), now, REVIEW, form=1, window=form)
    assert me_lobby.current_stage(early) == ("Applications", "Opens 3 Dec 2026")
    late = _timeline(monkeypatch, date(2027, 1, 12), now, REVIEW, form=1, window=form)
    assert me_lobby.current_stage(late) == ("Peer review", "Opens 20 Jan 2027")
    alone = _timeline(monkeypatch, date(2027, 1, 12), now, form=1, window=form)
    assert me_lobby.current_stage(alone) == ("Applications", "Closed 10 Jan 2027")


def test_the_form_stage_is_known_by_number_not_name(monkeypatch: pytest.MonkeyPatch) -> None:
    """The cold read: two stages of one name, only one holding the form."""
    form = stages.StageDates(datetime(2026, 12, 3, 9, 0), datetime(2027, 1, 10, 17, 0))
    first = _view("Round", date(2026, 12, 1), date(2027, 1, 15), "Done")
    second = _view("Round", date(2027, 1, 20), date(2027, 2, 10), "Now", 2)
    e = _timeline(monkeypatch, date(2027, 1, 25), first, second, form=1, window=form)
    assert me_lobby.current_stage(e) == ("Round", "Closes 10 Feb 2027")


def test_with_no_dates_the_form_s_stage_or_not_started(monkeypatch: pytest.MonkeyPatch) -> None:
    undated = _view("Applications", None, None, "Next")
    e = _timeline(monkeypatch, date(2026, 12, 5), undated, form=1)
    assert me_lobby.current_stage(e) == ("Applications", "")
    plain = _timeline(monkeypatch, date(2026, 12, 5), _view("Review", None, None, "Next"))
    assert me_lobby.current_stage(plain) == ("Not started", "")


def test_not_open_yet_is_the_form_never_opened_on_home(monkeypatch: pytest.MonkeyPatch) -> None:
    """Home's *Open form* is the switch (AD4C), so an open time ahead
    does not hold a form shut on the lobby either (the cold read)."""
    from applydesk import workflow

    e = sample_data.EXERCISES[0]
    monkeypatch.setattr(workflow, "form_state", lambda _e: "Draft")
    assert me_lobby._not_yet(e)  # pyright: ignore[reportPrivateUsage]  -- the rule itself
    monkeypatch.setattr(workflow, "form_state", lambda _e: "Closed")
    assert not me_lobby._not_yet(e)  # pyright: ignore[reportPrivateUsage]  -- the rule itself


def test_the_form_facts_read_the_published_version() -> None:
    """The local seed's open Form: its published title and its maximum;
    an exercise not stored reads the untitled defaults."""
    made = next(m for m in local_seed.seed_local() if m.name == local_seed.OPEN_FORM)
    facts = me_lobby._form(made.public_id)  # pyright: ignore[reportPrivateUsage]  -- the facts a row reads
    assert facts.title not in ("", me_lobby.UNTITLED) and facts.most >= 1
    assert me_lobby._form("zz-none") == me_lobby._Form(me_lobby.UNTITLED, 1)  # pyright: ignore[reportPrivateUsage]  -- the defaults


def test_a_closed_exercise_reads_closed() -> None:
    e = dataclasses.replace(sample_data.EXERCISES[0], state="Closed")
    assert me_lobby.current_stage(e) == ("Closed", "")


# --- The page ---------------------------------------------------------------


def test_the_lobby_is_one_table_or_the_empty_state(monkeypatch: pytest.MonkeyPatch) -> None:
    client = TestClient(host_with(("applydesk",))[0])
    monkeypatch.setattr(sample_data, "EXERCISES", ())
    page = client.get("/applydesk/me").text
    assert "data-me-empty" in page and "data-me-lobby" not in page
    assert "Use the link its organizers sent you." in page
    for old in ("My applications", "Open to me", "Dossiers I am asked to evaluate"):
        assert old not in page


def test_a_started_open_call_is_a_row_with_its_pill() -> None:
    """The local seed's open Form, started by the local operator: a row,
    its stage, its form's pill linking the draft."""
    made = next(m for m in local_seed.seed_local() if m.name == local_seed.OPEN_FORM)
    client = TestClient(host_with(("applydesk",))[0], follow_redirects=False)
    assert made.name not in client.get("/applydesk/me").text
    started = client.post(f"/applydesk/me/exercises/{made.public_id}/applications")
    app_id = started.headers["location"].rsplit("/", 1)[-1]
    lobby = client.get("/applydesk/me").text
    row = lobby[lobby.index(f'data-me-row="{made.public_id}"') :]
    row = row[: row.index("</tr>")]
    assert f'/applications/{app_id}" data-me-pill>' in row and "· Draft</span>" in row


def test_an_exercise_taken_off_me_has_no_row_though_applied_in() -> None:
    """The AD4H close: an exercise reverted to Draft leaves /me, its pages
    answer 404, so its row goes too, though the person applied there."""
    from sqlalchemy import select

    from applydesk import db
    from applydesk.models import Exercise as ExerciseRow
    from applydesk.models import Stage as StageRow

    made = next(m for m in local_seed.seed_local() if m.name == local_seed.OPEN_FORM)
    client = TestClient(host_with(("applydesk",))[0], follow_redirects=False)
    client.post(f"/applydesk/me/exercises/{made.public_id}/applications")
    assert f'data-me-row="{made.public_id}"' in client.get("/applydesk/me").text
    session = db.new_session()
    try:
        row = session.scalars(
            select(ExerciseRow).where(ExerciseRow.public_id == made.public_id)
        ).one()
        for stage in session.scalars(select(StageRow).where(StageRow.exercise_id == row.id)):
            stage.status = "draft"
        session.commit()
    finally:
        session.close()
    assert client.get(f"/applydesk/me/exercises/{made.public_id}").status_code == 404
    assert f'data-me-row="{made.public_id}"' not in client.get("/applydesk/me").text


def test_an_outcome_reads_on_its_day(monkeypatch: pytest.MonkeyPatch) -> None:
    """Segment AD2Z: an Outcome is a milestone, *On <day>*, before, on or
    after its date."""
    award = dataclasses.replace(
        _view("Award", date(2027, 2, 20), date(2027, 2, 20), "Next", 3), milestone=True
    )
    ahead = _timeline(monkeypatch, date(2027, 2, 12), APPS, REVIEW, award)
    assert me_lobby.current_stage(ahead) == ("Award", "On 20 Feb 2027")
    after = _timeline(monkeypatch, date(2027, 3, 1), APPS, REVIEW, award)
    assert me_lobby.current_stage(after) == ("Award", "On 20 Feb 2027")
