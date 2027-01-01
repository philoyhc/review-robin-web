"""An applicant's draft and submission (segment AD4C rung 2,
`applydesk/submissions.py`): a draft started on the published version,
saved as typed and guarded by its revision, submitted only when every
answer keeps its question's rules; each move refused when the applicant is
not admitted or the form is not open; each audited."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from applydesk import db, form_store, local_seed, people, process_store, submissions
from applydesk.models import Application, AuditEvent, Exercise
from applydesk.models import Stage as StageRow
from applydesk.sample_data import FormCard
from applydesk.submissions import Refused
from cordware.graph import DirectoryUser, GraphError

pytestmark = pytest.mark.usefixtures("applydesk_db")


@pytest.fixture
def open_form(monkeypatch: pytest.MonkeyPatch) -> str:
    """The local seed's open Form: published, open, anyone signed in. It
    alone: another scenario's emails wait, and a pass would send them."""
    monkeypatch.setattr(local_seed, "SCENARIOS", (local_seed.open_form,))
    (made,) = local_seed.seed_local()
    return made.public_id


@pytest.fixture
def session() -> Iterator[Session]:
    s = db.new_session()
    yield s
    s.close()


def _exercise(session: Session, public_id: str) -> Exercise:
    return session.scalars(select(Exercise).where(Exercise.public_id == public_id)).one()


def _applicant(session: Session, address: str = "new.applicant@example.edu") -> Any:
    person = people.pending(session, address, None)
    person.display_name = "New Applicant"
    session.flush()
    return person


def _keys(session: Session, application: Application) -> dict[str, FormCard]:
    return {c.label: c for c in submissions.cards(session, application) if c.kind == "field"}


def _anyone(pool: str, address: str) -> bool:
    return True


def _valid(asked: dict[str, FormCard]) -> dict[str, Any]:
    return {
        asked["Project title"].key: "Herb garden",
        asked["Summary"].key: "Herbs on the roof.",
        asked["Area"].key: "Environment",
        asked["Weeks it will run"].key: "6",
        asked["Mentor"].key: ["mentor@example.edu"],
    }


def test_start_makes_one_draft_on_the_published_version(session: Session, open_form: str) -> None:
    exercise = _exercise(session, open_form)
    person = _applicant(session)
    first = submissions.start(session, exercise, person)
    again = submissions.start(session, exercise, person)
    session.commit()
    assert again.id == first.id and first.state == "draft"
    version = form_store.current_version(session, exercise)
    assert version is not None and first.form_version_id == version.id
    started = session.scalar(
        select(func.count())
        .select_from(AuditEvent)
        .where(AuditEvent.event_type == "application.started")
    )
    assert started == 1


def test_save_keeps_only_the_version_s_questions_and_raises_the_revision(
    session: Session, open_form: str
) -> None:
    exercise = _exercise(session, open_form)
    person = _applicant(session)
    draft = submissions.start(session, exercise, person)
    asked = _keys(session, draft)
    sent = {asked["Project title"].key: "  Herb garden  ", "q999": "not asked", "Area": "x"}
    submissions.save(session, exercise, draft, person, sent, 0)
    session.commit()
    assert draft.answers == {asked["Project title"].key: "Herb garden"}
    assert draft.revision == 1
    with pytest.raises(Refused) as stale:
        submissions.save(session, exercise, draft, person, sent, 0)
    assert stale.value.key == "stale"


def test_a_submit_that_breaks_a_rule_stays_a_draft_and_says_why(
    session: Session, open_form: str
) -> None:
    exercise = _exercise(session, open_form)
    person = _applicant(session)
    draft = submissions.start(session, exercise, person)
    asked = _keys(session, draft)
    sent = _valid(asked) | {asked["Weeks it will run"].key: "13"}
    sent.pop(asked["Area"].key)
    found = submissions.submit(session, exercise, draft, person, sent, 0, _anyone)
    session.commit()
    assert found == {
        asked["Area"].key: "An answer is required.",
        asked["Weeks it will run"].key: "At most 12.",
    }
    assert draft.state == "draft" and draft.answers  # the answers are kept


def test_a_valid_submit_submits_and_is_audited(session: Session, open_form: str) -> None:
    exercise = _exercise(session, open_form)
    person = _applicant(session)
    draft = submissions.start(session, exercise, person)
    found = submissions.submit(
        session, exercise, draft, person, _valid(_keys(session, draft)), 0, _anyone
    )
    session.commit()
    assert found == {} and draft.state == "submitted" and draft.submitted_at is not None
    assert draft.form_revision == exercise.form_revision
    with pytest.raises(Refused) as again:
        submissions.save(session, exercise, draft, person, {}, draft.revision)
    assert again.value.key == "not_draft"
    event = session.scalar(
        select(AuditEvent).where(AuditEvent.event_type == "application.submitted")
    )
    assert event is not None and (event.detail or {})["refs"]["application_id"] == draft.id


def test_a_closed_form_refuses_every_move(session: Session, open_form: str) -> None:
    exercise = _exercise(session, open_form)
    person = _applicant(session)
    draft = submissions.start(session, exercise, person)
    session.commit()
    process_store.move_form(session, open_form, "closed", True, None)
    session.commit()
    with pytest.raises(Refused) as closed:
        submissions.save(session, exercise, draft, person, {}, 0)
    assert closed.value.key == "closed"
    with pytest.raises(Refused):
        submissions.start(session, exercise, _applicant(session, "late@example.edu"))


def test_a_passed_close_time_closes_the_form(session: Session, open_form: str) -> None:
    exercise = _exercise(session, open_form)
    row = session.scalars(
        select(StageRow).where(StageRow.exercise_id == exercise.id, StageRow.kind == "form")
    ).one()
    row.ends_at = datetime.now(UTC) - timedelta(days=2)
    session.commit()
    assert not submissions.is_open(session, exercise)
    with pytest.raises(Refused) as closed:
        submissions.start(session, exercise, _applicant(session))
    assert closed.value.key == "closed"


def test_someone_not_admitted_is_refused(session: Session, open_form: str) -> None:
    exercise = _exercise(session, open_form)
    exercise.eligibility = "invitation"
    session.commit()
    with pytest.raises(Refused) as refused:
        submissions.start(session, exercise, _applicant(session))
    assert refused.value.key == "not_admitted"


def test_someone_else_s_draft_is_not_theirs(session: Session, open_form: str) -> None:
    exercise = _exercise(session, open_form)
    draft = submissions.start(session, exercise, _applicant(session))
    with pytest.raises(Refused) as other:
        submissions.save(session, exercise, draft, _applicant(session, "other@example.edu"), {}, 0)
    assert other.value.key == "not_yours"


# --- Each rule, on cards of its own ----------------------------------------


def _card(type_: str, **over: Any) -> FormCard:
    return FormCard("field", type_, label="Q", key="q1", **over)


@pytest.mark.parametrize(
    ("card", "value", "said"),
    [
        (_card("string", required=True), None, "An answer is required."),
        (_card("string"), None, ""),
        (_card("string", min="3"), "ab", "At least 3 characters."),
        (_card("string", max="3"), "abcd", "At most 3 characters."),
        (_card("integer"), "2.5", "A whole number, in digits."),
        (_card("integer"), "x", "A whole number, in digits."),
        (_card("decimal"), "NaN", "A number, in digits such as 12.5."),
        (_card("integer", min="1", max="10"), "0", "At least 1."),
        (_card("decimal", max="1.5"), "1.6", "At most 1.5."),
        (_card("integer", min="1", step="2"), "4", "In steps of 2."),
        (_card("integer", min="1", step="2"), "5", ""),
        (
            _card("integer", step="1"),
            "1" + "0" * 28,
            "In steps of 1.",
        ),  # too large to check (Codex)
        # Plain decimals only (AP8): `Decimal` reads each of these.
        (_card("integer"), "1e1", "A whole number, in digits."),
        (_card("integer"), "1_0", "A whole number, in digits."),
        (_card("integer"), "6.0", "A whole number, in digits."),
        (_card("integer"), "\u0661\u0660", "A whole number, in digits."),
        (_card("decimal"), "1e1", "A number, in digits such as 12.5."),
        (_card("decimal"), "\u0661", "A number, in digits such as 12.5."),
        (_card("integer"), "-6", ""),
        (_card("decimal"), "+6.50", "A number, in digits such as 12.5."),
        (_card("decimal"), "6.", "A number, in digits such as 12.5."),
        (_card("decimal"), "-.5", ""),
        (_card("decimal"), ".5", ""),
        (_card("decimal", max="1e1"), "11", "At most 1e1."),  # a bound reads as it did
        (_card("list", options="A, B"), "C", "Choose from the options given."),
        (_card("list", options="A, B"), ["A", "B"], "Choose one."),
        (_card("list", options="A, B", exclusive=False), ["A", "B"], ""),
        (_card("people", min="2"), ["a@x.edu"], "Name at least 2."),
        (_card("people", max="1"), ["a@x.edu", "b@x.edu"], "Name at most 1."),
        (_card("people"), ["a@x.edu", "A@X.edu"], ""),
        (_card("string", min="²"), "x", ""),  # not an ASCII bound: no bound
    ],
)
def test_each_rule(card: FormCard, value: Any, said: str) -> None:
    answers = {} if value is None else {"q1": value}
    assert submissions.problems((card,), answers, _anyone).get("q1", "") == said


def test_a_person_the_pool_does_not_hold_is_named() -> None:
    card = _card("people", pool="p1")
    found = submissions.problems(
        (card,), {"q1": ["in@x.edu", "out@x.edu"]}, lambda pool, a: a == "in@x.edu"
    )
    assert found == {"q1": "Not found among those this question names from: out@x.edu."}


def test_a_draft_moves_to_a_new_version_on_its_next_save(session: Session, open_form: str) -> None:
    from dataclasses import replace

    from applydesk import stages

    exercise = _exercise(session, open_form)
    person = _applicant(session)
    draft = submissions.start(session, exercise, person)
    first = draft.form_version_id
    session.commit()
    # Revert, reword a question, publish again: version 2.
    plan = process_store.load(session, open_form)
    assert plan is not None
    built = tuple(replace(st, status="Draft", revert_reason="Reword") for st in plan.stages)
    process_store.save(session, open_form, built, exercise.process_revision, None)
    session.commit()
    stored = form_store.load(session, open_form)
    assert stored is not None
    sent_cards = [
        {**c.__dict__, "label": "Project name" if c.label == "Project title" else c.label}
        for c in stored.cards
    ]
    form = form_store.parse(
        {"title": stored.title, "description": stored.description, "cards": sent_cards},
        ("institution", *(c.pool for c in stored.cards if c.type == "people")),
        {},
    )
    form_store.save(session, open_form, form, exercise.form_revision, None, published=lambda: False)
    built = tuple(replace(st, status="Published") for st in stages.plan_of(open_form).stages)
    process_store.save(session, open_form, built, exercise.process_revision, None)
    session.commit()
    submissions.save(session, exercise, draft, person, {}, 0)
    session.commit()
    assert draft.form_version_id != first
    assert "Project name" in _keys(session, draft)


def test_people_are_kept_once_in_any_case() -> None:
    card = _card("people")
    kept = submissions.from_post((card,), lambda key: ["a@x.edu, A@X.edu; b@x.edu"])
    assert submissions._kept((card,), kept) == {"q1": ["a@x.edu", "b@x.edu"]}


def test_the_close_minute_is_open_to_its_end(session: Session, open_form: str) -> None:
    exercise = _exercise(session, open_form)
    row = session.scalars(
        select(StageRow).where(StageRow.exercise_id == exercise.id, StageRow.kind == "form")
    ).one()
    row.ends_at = datetime(2026, 12, 1, 23, 59, tzinfo=UTC)  # wall clock, stored as UTC
    session.commit()
    zone = ZoneInfo("Asia/Singapore")
    inside = datetime(2026, 12, 1, 23, 59, 30, tzinfo=zone)
    after = datetime(2026, 12, 2, 0, 0, tzinfo=zone)
    assert submissions.is_open(session, exercise, inside)
    assert not submissions.is_open(session, exercise, after)


def test_a_choose_any_list_keeps_options_that_differ_in_case() -> None:
    """Codex on #4300: only people are folded by case."""
    card = _card("list", options="US, us", exclusive=False)
    assert submissions._kept((card,), {"q1": ["US", "us", "US"]}) == {"q1": ["US", "us"]}


def test_a_blank_choose_one_is_not_kept() -> None:
    """The page's "No answer" radio sends an empty value: no answer kept."""
    card = _card("list", options="A, B")
    assert submissions._kept((card,), {"q1": ""}) == {}


def test_a_directory_outage_is_not_read_as_nobody_there() -> None:
    """AP7: neither no directory nor a failed search says *Not found*."""

    class Down:
        def find_users(self, address: str) -> list[DirectoryUser]:
            raise GraphError("network")

    card = _card("people", pool="institution")
    for finder in (None, Down()):
        known = submissions.known_in("wa9juxbc2t", finder)
        said = submissions.problems((card,), {"q1": ["a@x.edu"]}, known)["q1"]
        assert said.startswith("The directory could not be reached to check a@x.edu.")
