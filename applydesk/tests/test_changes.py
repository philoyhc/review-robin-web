"""*Results expected* and the changes people are told about (segment AD3
rung 7, R5 and R6; `changes`): what is recorded, whom it concerns, and what
takes it off the list again."""

from __future__ import annotations

from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import asdict, replace
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from applydesk import (
    changes,
    closing,
    db,
    exercises,
    form_store,
    local_seed,
    mail_clock,
    operators,
    process_store,
    sample_data,
    stages,
)
from applydesk.lookups import exercise_or_404
from applydesk.models import (
    Application,
    ApplicationVersion,
    AuditEvent,
    Candidate,
    Exercise,
    ExerciseChange,
    FormVersion,
    Invitee,
    Message,
    Person,
)
from applydesk.models import Stage as StageRow
from applydesk.tests._host import host_with
from cordware.app_mail import FakeAppMailer

pytestmark = pytest.mark.usefixtures("applydesk_db")

SAMPLE = "wa9juxbc2t"  # expects its results in December 2026
LOBBY = "/applydesk/operator/exercises"
OWNER = operators.Actor(None, platform=True)


@pytest.fixture
def grant(monkeypatch: pytest.MonkeyPatch) -> str:
    """The local seed's exercise with an open form: four submitted
    applications, two drafts. It alone, as another's emails would go too."""
    monkeypatch.setattr(local_seed, "SCENARIOS", (local_seed.open_form,))
    (made,) = local_seed.seed_local()
    return made.public_id


@contextmanager
def _writing() -> Generator[Session]:
    session = db.new_session()
    try:
        yield session
        session.commit()
    finally:
        session.close()


def _client() -> TestClient:
    return TestClient(host_with(("applydesk",))[0], follow_redirects=False)


def _texts(public_id: str) -> list[str]:
    return [c.text for c in changes.untold(public_id)]


def _people(public_id: str, state: str) -> list[int]:
    with _writing() as session:
        return list(
            session.scalars(
                select(Application.person_id)
                .join(Exercise, Exercise.id == Application.exercise_id)
                .where(Exercise.public_id == public_id, Application.state == state)
            )
        )


def _details(public_id: str, **over: Any) -> dict[str, Any]:
    shown, revision = exercises.stored_at(exercise_or_404(public_id))
    return {
        "revision": revision,
        "name": shown.name,
        "code": shown.code,
        "description": shown.summary,
        "contact": shown.help_contact,
        "timezone": shown.timezone or sample_data.DEFAULT_TIMEZONE,
        "expected": "" if shown.expected_outcome == "Not set" else shown.expected_outcome,
        "blind": shown.blind,
        **over,
    }


def _lock(public_id: str, **over: Any) -> Any:
    return _client().post(f"{LOBBY}/{public_id}/details", json=_details(public_id, **over))


def _move_end(public_id: str, by: timedelta) -> None:
    built = tuple(
        replace(st, when=replace(st.when, end=st.when.end + by)) if st.form and st.when else st
        for st in stages.plan_of(public_id).stages
    )
    with _writing() as session:
        process_store.save(session, public_id, built, process_store.revision(public_id), None)


def _saved(public_id: str, *steps: stages.Stage) -> None:
    """The timeline saved as each stage in turn."""
    for only in steps:
        with _writing() as session:
            process_store.save(session, public_id, (only,), process_store.revision(public_id), None)


def _without_form(public_id: str) -> stages.Stage:
    """The form's stage reverted, then a published *Create dossiers*. What
    it was, without its gates, to put back."""
    held = replace(next(st for st in stages.plan_of(public_id).stages if st.form), columns=())
    names = replace(held, form=False, candidates=True, when=None, status="Draft")
    _saved(public_id, names, replace(names, status="Published"))
    assert not any(st.form for st in stages.plan_of(public_id).stages)
    return held


# --- A form taken off the timeline (Codex on #4554) ---------------------------


def test_changes_are_kept_once_an_opened_form_is_taken_off(grant: str) -> None:
    _without_form(grant)
    assert _texts(grant) == []  # no closing date governs
    assert _lock(grant, expected="March 2027").status_code == 200
    assert [t[:16] for t in _texts(grant)] == ["Results expected"]
    early = {"anyway": "1", "reason": "Called off"}
    assert _client().post(f"{LOBBY}/{grant}/close", data=early).status_code == 303
    assert "The exercise was closed before all its results were released" in _texts(grant)
    assert len(changes.concerning(grant, _people(grant, "submitted")[0])) == 2


@pytest.mark.parametrize("moved", [False, True])
def test_a_form_put_back_is_a_change_only_if_its_date_moved(grant: str, moved: bool) -> None:
    held = _without_form(grant)
    names = replace(held, form=False, candidates=True, when=None, status="Draft")
    _saved(grant, names, replace(held, status="Draft"), held)
    assert _texts(grant) == []
    if moved:
        _move_end(grant, timedelta(days=2))
        assert [t[:23] for t in _texts(grant)] == ["Closing date moved from"]


# --- Results expected -------------------------------------------------------


def test_results_expected_is_typed_on_details_and_shown_to_applicants(grant: str) -> None:
    assert _lock(grant, expected="  Early   March 2027 ").status_code == 200
    home = _client().get(f"{LOBBY}/{grant}").text
    assert '<dd data-dt-show="expected">Early March 2027</dd>' in home
    page = _client().get(f"/applydesk/me/exercises/{grant}").text
    assert "Results expected Early March 2027 (an estimate)." in page
    assert _lock(grant, expected="").status_code == 200
    assert exercise_or_404(grant).expected_outcome == "Not set"


def test_too_long_an_estimate_is_refused(grant: str) -> None:
    refused = _lock(grant, expected="x" * 81)
    assert refused.status_code == 400 and refused.json()["field"] == "expected"


def test_a_sample_keeps_its_estimate_once_recorded() -> None:
    assert _lock(SAMPLE, description="Edited").status_code == 200
    assert exercise_or_404(SAMPLE).expected_outcome == "December 2026"


def test_a_copy_takes_no_estimate(grant: str) -> None:
    assert _lock(grant, expected="Early March 2027").status_code == 200
    with _writing() as session:
        made = Exercise(public_id="copyofgrnt")
        session.add(made)
        session.flush()
        exercises.copy_settings(session, grant, made, None)
        assert made.expected_outcome is None


# --- What is recorded, and for whom -------------------------------------------


def test_results_expected_concerns_those_who_submitted(grant: str) -> None:
    assert _lock(grant, expected="March 2027").status_code == 200
    assert _texts(grant) == ["Results expected set to “March 2027”"]
    (entry,) = changes.untold(grant)
    assert entry.people == 4 and entry.when and entry.by
    submitted, draft = _people(grant, "submitted")[0], _people(grant, "draft")[0]
    assert [c.text for c in changes.concerning(grant, submitted)] == _texts(grant)
    assert changes.concerning(grant, draft) == () == changes.concerning(grant, None)
    home = _client().get(f"{LOBBY}/{grant}").text
    assert "Changes for applicants" in home and "concerns 4 people" in home
    assert "data-changes-send" in home and "data-changes-none" in home


def test_a_change_moved_back_leaves_the_list_and_the_audit_keeps_both(grant: str) -> None:
    """One entry per kind until it is told: a further change updates it, from
    what people last knew."""
    _lock(grant, expected="March 2027")
    with _writing() as session:
        row = session.scalars(select(ExerciseChange)).one()
        row.told_at = datetime.now(UTC)
    _lock(grant, expected="April 2027")
    _lock(grant, expected="May 2027")
    assert _texts(grant) == ["Results expected changed from “March 2027” to “May 2027”"]
    _lock(grant, expected="March 2027")
    assert _texts(grant) == []
    # What was told stays on the applicant's page.
    who = _people(grant, "submitted")[0]
    assert len(changes.concerning(grant, who)) == 1
    with _writing() as session:
        noted = session.scalars(
            select(AuditEvent)
            .where(AuditEvent.event_type == "exercise.change_noted")
            .order_by(AuditEvent.id)
        ).all()
        assert [e.detail["changes"]["results_expected"] for e in noted] == [
            ["", "March 2027"],
            ["March 2027", "April 2027"],
            ["April 2027", "May 2027"],
            ["May 2027", "March 2027"],
        ]


def test_nothing_is_recorded_before_the_form_has_opened(grant: str) -> None:
    with _writing() as session:
        row = session.scalars(
            select(StageRow)
            .join(Exercise, Exercise.id == StageRow.exercise_id)
            .where(Exercise.public_id == grant, StageRow.kind == "form")
        ).one()
        row.form_state = "draft"
    _lock(grant, expected="March 2027")
    _move_end(grant, timedelta(days=2))
    assert _texts(grant) == []


def test_a_moved_closing_date_concerns_drafts_too_and_moves_back(grant: str) -> None:
    _move_end(grant, timedelta(days=2))
    (text,) = _texts(grant)
    assert text.startswith("Closing date moved from ")
    assert stages.closes_text(grant) == text.partition(" to ")[2]
    assert changes.untold(grant)[0].people == 6
    _move_end(grant, timedelta(days=-2))
    assert _texts(grant) == []


def _begin_now(public_id: str, person_id: int, **values: Any) -> None:
    with _writing() as session:
        row = session.scalars(
            select(Application)
            .join(Exercise, Exercise.id == Application.exercise_id)
            .where(Exercise.public_id == public_id, Application.person_id == person_id)
        ).one()
        row.started_at = datetime.now(UTC)
        for name, value in values.items():
            setattr(row, name, value)


def test_a_closing_date_moved_back_is_told_to_those_who_began_meanwhile(grant: str) -> None:
    """The author, 2026-12-31: they alone saw the date it is no longer."""
    before = stages.closes_text(grant)
    early, late = _people(grant, "draft")[0], _people(grant, "submitted")[0]
    _move_end(grant, timedelta(days=2))
    _begin_now(grant, late)
    _move_end(grant, timedelta(days=1))  # moved again, in between
    _move_end(grant, timedelta(days=-3))
    (home,) = changes.untold(grant)
    assert (home.text, home.people) == (f"Closing date is {before} again", 1)
    assert [c.text for c in changes.concerning(grant, late)] == [home.text]
    assert changes.concerning(grant, early) == ()

    # Moved once more, it is everyone's again, from the date they knew.
    _move_end(grant, timedelta(days=2))
    (home,) = changes.untold(grant)
    assert home.text.startswith(f"Closing date moved from {before} to ")
    assert home.people == 6


def test_each_time_moved_and_back_tells_only_those_who_began_in_it(grant: str) -> None:
    """The cold read: someone who began between two of them was told."""
    first, between = _people(grant, "submitted")[:2]
    third = _people(grant, "draft")[0]
    _move_end(grant, timedelta(days=2))
    _begin_now(grant, first)
    _move_end(grant, timedelta(days=-2))
    _begin_now(grant, between)
    _move_end(grant, timedelta(days=4))
    _begin_now(grant, third)
    (text,) = _texts(grant)
    assert text.startswith("Closing date moved from ")
    _move_end(grant, timedelta(days=-4))
    assert [e.people for e in changes.untold(grant)] == [1, 1]
    told = [len(changes.concerning(grant, who)) for who in (first, between, third)]
    assert told == [1, 0, 1]


def test_the_line_goes_when_those_it_concerns_withdraw(grant: str) -> None:
    who = _people(grant, "draft")[0]
    _move_end(grant, timedelta(days=2))
    _begin_now(grant, who)
    _move_end(grant, timedelta(days=-2))
    assert len(_texts(grant)) == 1
    _begin_now(grant, who, state="withdrawn")
    assert _texts(grant) == []


def test_a_closing_date_moved_back_tells_nobody_who_has_withdrawn(grant: str) -> None:
    _move_end(grant, timedelta(days=2))
    _begin_now(grant, _people(grant, "draft")[0], state="withdrawn")
    _move_end(grant, timedelta(days=-2))
    assert _texts(grant) == []


def test_a_new_timezone_moves_the_closing_date(grant: str) -> None:
    assert _lock(grant, timezone="Europe/London").status_code == 200
    assert [t[:12] for t in _texts(grant)] == ["Closing date"]


def test_a_closing_date_the_form_no_longer_closes_on_is_not_shown(grant: str) -> None:
    _move_end(grant, timedelta(days=2))
    moved = _client().post(f"{LOBBY}/{grant}/form/move", data={"to": "closed"})
    assert "form_said=closed" in moved.headers["location"]
    assert _texts(grant) == []


def test_invitees_who_have_not_begun_hear_of_the_closing_date(grant: str) -> None:
    submitted = _people(grant, "submitted")[0]
    with _writing() as session:
        exercise = session.scalars(select(Exercise).where(Exercise.public_id == grant)).one()
        exercise.eligibility = "invitation"
        asked = Person(email="new@example.edu")
        late = Person(email="late@example.edu")
        session.add_all([asked, late])
        session.flush()
        long_ago = datetime.now(UTC) - timedelta(days=1)
        for person_id, at in (
            (asked.id, long_ago),
            (submitted, long_ago),
            (late.id, datetime.now(UTC) + timedelta(days=1)),
        ):
            session.add(
                Invitee(exercise_id=exercise.id, person_id=person_id, via="search", added_at=at)
            )
        asked_id, late_id = asked.id, late.id
    _move_end(grant, timedelta(days=2))
    _lock(grant, expected="March 2027")
    assert [c.text[:12] for c in changes.concerning(grant, asked_id)] == ["Closing date"]
    assert changes.concerning(grant, late_id) == ()  # invited after it moved
    assert sorted(c.people for c in changes.untold(grant)) == [4, 7]


@pytest.mark.parametrize("dossiers", [False, True])
def test_someone_named_who_begins_after_it_keeps_the_closing_date(
    grant: str, monkeypatch: pytest.MonkeyPatch, dossiers: bool
) -> None:
    """Codex on #4554: beginning took it off; withdrawing still does."""
    monkeypatch.setattr(changes.eligibility, "from_dossiers", lambda *_: dossiers)
    with _writing() as session:
        exercise = session.scalars(select(Exercise).where(Exercise.public_id == grant)).one()
        exercise.eligibility = "invitation"
        asked = Person(email="new@example.edu")
        session.add(asked)
        session.flush()
        named: dict[str, Any] = {
            "exercise_id": exercise.id,
            "person_id": asked.id,
            "added_at": datetime.now(UTC) - timedelta(days=1),
        }
        session.add(
            Candidate(**named, via="search") if dossiers else Invitee(**named, via="search")
        )
        asked_id, exercise_id = asked.id, exercise.id
    _move_end(grant, timedelta(days=2))
    assert len(changes.concerning(grant, asked_id)) == 1
    with _writing() as session:
        row = Application(
            exercise_id=exercise_id,
            person_id=asked_id,
            public_id="begunafter",
            state="draft",
            started_at=datetime.now(UTC) + timedelta(minutes=1),
        )
        session.add(row)
        session.flush()
        row_id = row.id
    assert len(changes.concerning(grant, asked_id)) == 1
    [told] = changes.untold(grant)
    assert told.people == 7
    with _writing() as session:
        session.get_one(Application, row_id).state = "withdrawn"
    assert changes.concerning(grant, asked_id) == ()


def test_someone_who_applied_after_a_change_is_not_shown_it(grant: str) -> None:
    _move_end(grant, timedelta(days=2))
    who = _people(grant, "draft")[0]
    assert changes.concerning(grant, who)
    with _writing() as session:
        row = session.scalars(
            select(Application)
            .join(Exercise, Exercise.id == Application.exercise_id)
            .where(Exercise.public_id == grant, Application.person_id == who)
        ).one()
        row.started_at = datetime.now(UTC) + timedelta(minutes=1)
    assert changes.concerning(grant, who) == ()


def test_a_change_stays_with_someone_who_submits_after_it(grant: str) -> None:
    """The cold read: submitting, or submitting again, took it off."""
    _move_end(grant, timedelta(days=2))
    _lock(grant, expected="March 2027")
    who, again = _people(grant, "draft")[0], _people(grant, "submitted")[0]
    later = datetime.now(UTC) + timedelta(minutes=1)
    with _writing() as session:
        for person_id in (who, again):
            row = session.scalars(
                select(Application)
                .join(Exercise, Exercise.id == Application.exercise_id)
                .where(Exercise.public_id == grant, Application.person_id == person_id)
            ).one()
            if person_id == again:  # submitted first before the change
                session.add(
                    ApplicationVersion(
                        application_id=row.id,
                        number=1,
                        answers={},
                        pictures={},
                        submitted_at=row.submitted_at,
                    )
                )
            row.state, row.submitted_at = "submitted", later
    assert [c.text[:7] for c in changes.concerning(grant, who)] == ["Closing"]
    assert len(changes.concerning(grant, again)) == 2
    assert sorted(c.people for c in changes.untold(grant)) == [4, 6]


# --- The form's questions ---------------------------------------------------------


def _republish(public_id: str, cards: list[dict[str, Any]]) -> None:
    """The form saved with ``cards`` and frozen, as a revert, an edit and a
    republish leave it."""
    with _writing() as session:
        exercise = session.scalars(select(Exercise).where(Exercise.public_id == public_id)).one()
        form = form_store.parse(
            {"title": "Apply", "description": "", "cards": cards},
            sample_data.people_pools(public_id),
            {},
        )
        form_store.save(
            session, public_id, form, exercise.form_revision, None, published=lambda: False
        )
        form_store.freeze(session, exercise, None)


def _cards(public_id: str) -> list[dict[str, Any]]:
    with _writing() as session:
        form = form_store.load(session, public_id)
        assert form is not None
        return [asdict(c) for c in form.cards]


def test_a_republished_form_with_its_questions_changed_is_a_change(grant: str) -> None:
    first = _cards(grant)
    asked = next(i for i, c in enumerate(first) if c["kind"] == "field")
    reworded = [{**c, "label": "Reworded"} if i == asked else dict(c) for i, c in enumerate(first)]
    _republish(grant, reworded)
    assert _texts(grant) == ["The application form's questions changed"]
    assert changes.untold(grant)[0].people == 6
    _republish(grant, first)
    assert _texts(grant) == []


def test_a_republish_that_leaves_the_questions_alone_is_none(grant: str) -> None:
    cards = _cards(grant)
    _republish(grant, cards)
    section = {**cards[0], "kind": "section", "key": "", "label": "A new heading"}
    _republish(grant, [section, *cards])
    assert _texts(grant) == []


def test_only_what_takes_an_answer_counts_as_a_question() -> None:
    """Codex on #4554: a text block's rewording was a change."""
    asked = sample_data.FormCard("field", label="Title", key="q1")
    text = sample_data.FormCard("field", "text", "Read this", key="q2")
    shown = sample_data.FormCard(
        "field", label="Supervisor", key="q3", prefill="d1", prefill_mode="show"
    )
    drawn = replace(asked, key="q4", prefill="d2", prefill_mode="edit")
    cards = [asdict(c) for c in (asked, text, shown, drawn, sample_data.FormCard("pagebreak"))]
    version = FormVersion(number=1, form_revision=1, frozen={"cards": cards})
    assert set(form_store._questions(version)) == {"q1", "q4"}


def test_rewording_a_text_block_is_no_change(grant: str) -> None:
    text = {**_cards(grant)[0], "kind": "field", "type": "text", "key": "", "label": "Read this"}
    _republish(grant, [text, *_cards(grant)])
    now = _cards(grant)
    assert now[0]["type"] == "text" and now[0]["key"]
    _republish(grant, [{**now[0], "label": "Read this first"}, *now[1:]])
    assert _texts(grant) == []


# --- Closing before the last release -------------------------------------------------


def test_an_early_close_is_a_change_until_reopened(grant: str) -> None:
    state, outstanding, unreleased = closing.now(grant)
    assert outstanding and unreleased and state == "Published"
    _move_end(grant, timedelta(days=2))  # its date no longer governs once closed
    early = {"anyway": "1", "reason": "Called off"}
    assert _client().post(f"{LOBBY}/{grant}/close", data=early).status_code == 303
    assert _texts(grant) == ["The exercise was closed before all its results were released"]
    who = _people(grant, "submitted")[0]
    assert "Called off" not in str(changes.concerning(grant, who))
    assert _client().post(f"{LOBBY}/{grant}/reopen").status_code == 303
    assert [t[:12] for t in _texts(grant)] == ["Closing date"]


def test_a_reopening_after_people_were_told_is_a_change_of_its_own(grant: str) -> None:
    with _writing() as session:
        now = lambda: ("Published", ("x",), True)  # noqa: E731
        exercises.close(session, grant, OWNER, now, anyway=True, reason="Called off")
        session.scalars(select(ExerciseChange)).one().told_at = datetime.now(UTC)
    with _writing() as session:
        exercises.reopen(session, grant, OWNER)
    assert _texts(grant) == ["The exercise was reopened"]


def test_a_close_with_nothing_outstanding_but_no_release_is_a_change(grant: str) -> None:
    """Codex on #4554: every stage completed, and no outcome set up."""
    with _writing() as session:
        now = lambda: ("Completed", (), True)  # noqa: E731
        exercises.close(session, grant, OWNER, now, anyway=False, reason="")
    assert _texts(grant) == ["The exercise was closed before all its results were released"]


def test_a_close_with_every_result_released_is_none(grant: str) -> None:
    with _writing() as session:
        now = lambda: ("Published", ("x",), False)  # noqa: E731
        exercises.close(session, grant, OWNER, now, anyway=True, reason="Done early")
    with _writing() as session:
        exercises.reopen(session, grant, OWNER)
    assert _texts(grant) == []


# --- Telling people (segment AD7B) ---------------------------------------------


def _marks(public_id: str) -> list[str]:
    return [c.mark for c in changes.untold(public_id)]


def _press(public_id: str, act: str, marks: list[str]) -> str:
    """One of the card's two buttons; what Home then says it did."""
    reply = _client().post(f"{LOBBY}/{public_id}/changes/{act}", data={"change": marks})
    assert reply.status_code == 303
    return parse_qs(urlsplit(reply.headers["location"]).query)["changes_said"][0]


def _sent() -> dict[int, str]:
    """The body of what the clock sends each person; each gets one."""
    mailer = FakeAppMailer()
    with _writing() as session:
        mail_clock.run_pass(session, lambda: mailer, "https://desk.example.edu/applydesk")
        gone = session.scalars(select(Message).where(Message.state == "sent")).all()
        found = {m.person_id: m.body for m in gone}
    assert len(found) == len(mailer.sent)
    return found


def test_everyone_concerned_gets_one_email_of_what_concerns_them(grant: str) -> None:
    assert _lock(grant, expected="March 2027").status_code == 200
    _move_end(grant, timedelta(days=2))
    assert _press(grant, "email", _marks(grant)) == "told"
    assert changes.untold(grant) == ()
    sent = _sent()
    submitted, drafts = _people(grant, "submitted"), _people(grant, "draft")
    assert set(sent) == {*submitted, *drafts}
    both, one = sent[submitted[0]], sent[drafts[0]]
    assert "- Results expected set to “March 2027”" in both and "- Closing date moved" in both
    assert "Results expected" not in one and "- Closing date moved" in one
    # Still on their page; a further move is a change from what they were told.
    assert len(changes.concerning(grant, submitted[0])) == 2
    assert _lock(grant, expected="April 2027").status_code == 200
    assert _texts(grant) == ["Results expected changed from “March 2027” to “April 2027”"]


def test_nothing_to_send_emails_nobody_and_leaves_their_page(grant: str) -> None:
    assert _lock(grant, expected="March 2027").status_code == 200
    assert _press(grant, "dismiss", _marks(grant)) == "dismissed"
    assert changes.untold(grant) == () and _sent() == {}
    assert len(changes.concerning(grant, _people(grant, "submitted")[0])) == 1
    home = _client().get(f"{LOBBY}/{grant}?changes_said=dismissed").text
    assert "Nobody was emailed" in home and "data-changes-send" not in home


@pytest.mark.parametrize("act", ["email", "dismiss"])
def test_a_page_that_listed_something_else_tells_nobody(grant: str, act: str) -> None:
    assert _lock(grant, expected="March 2027").status_code == 200
    listed = _marks(grant)
    assert _lock(grant, expected="April 2027").status_code == 200
    assert _press(grant, act, listed) == _press(grant, act, []) == "stale"
    assert _lock(grant, expected="March 2027").status_code == 200
    assert _press(grant, act, listed) == "stale"  # the same again, changed since
    assert len(_texts(grant)) == 1 and _sent() == {}
    assert _press(grant, act, _marks(grant)) != "stale"
    assert _press(grant, act, listed) == "already"  # told once


def test_someone_who_withdraws_first_is_not_emailed(grant: str) -> None:
    assert _lock(grant, expected="March 2027").status_code == 200
    who = _people(grant, "submitted")[0]
    assert _press(grant, "email", _marks(grant)) == "told"
    with _writing() as session:
        mine = select(Application).where(Application.person_id == who)
        for a in session.scalars(mine):
            a.state = "withdrawn"
    assert who not in _sent()
    with _writing() as session:
        row = session.scalars(select(Message).where(Message.person_id == who)).one()
        assert (row.state, row.why) == ("canceled", "unconcerned")


def test_a_close_is_told_once_closed_but_not_once_archived(grant: str) -> None:
    early = {"anyway": "1", "reason": "Called off"}
    assert _client().post(f"{LOBBY}/{grant}/close", data=early).status_code == 303
    marks = _marks(grant)
    assert _press(grant, "email", marks) == "told"
    bodies = list(_sent().values())
    assert len(bodies) == 6 and all("closed before all its results" in b for b in bodies)
    assert not any("Called off" in b for b in bodies)
    again = f"{LOBBY}/{grant}/messages/again"
    assert _client().post(again, data={"email": "1"}).status_code == 303
    with _writing() as session:
        row = session.scalars(select(Exercise).where(Exercise.public_id == grant)).one()
        row.archived_at = datetime.now(UTC)
    assert _client().post(again, data={"email": "1"}).status_code == 409
    asked = _client().post(f"{LOBBY}/{grant}/changes/email", data={"change": marks})
    assert asked.status_code == 409
