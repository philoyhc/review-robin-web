"""The emails a result and a closing date cause (segment AD7B, rung 3):
outcome notices once a release opens, corrections and withdrawals where the
operator asks, and the reminder to drafts."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from applydesk import (
    cells,
    clock,
    db,
    exercises,
    locks,
    mail_clock,
    messages,
    notices,
    operators,
    process_store,
    stages,
    submissions,
    workflow,
)
from applydesk.models import (
    Application,
    EmailSend,
    EmailTemplate,
    Exercise,
    Gate,
    Message,
    Outcome,
    OutcomeRelease,
)
from applydesk.models import Stage as StageRow
from applydesk.tests._host import host_with
from applydesk.tests.test_submissions import _applicant, _exercise
from applydesk.tests.test_submissions import open_form as open_form
from cordware.app_mail import FakeAppMailer

pytestmark = pytest.mark.usefixtures("applydesk_db")

MODEL = "wa9juxbc2t"
APP = "m3qx8vkt2n"  # Re-appointment at o1, released to applicants 6 Nov
NOON = datetime(2026, 12, 1, 4, tzinfo=UTC)
WEEK = timedelta(days=7)


@pytest.fixture(autouse=True)
def _emails_written(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(locks, "release_lock", lambda e, o: locks.OPEN)
    _at(monkeypatch, NOON)


def _at(monkeypatch: pytest.MonkeyPatch, now: datetime) -> None:
    monkeypatch.setattr(clock, "moment", lambda zone, sample=False: now)


@pytest.fixture
def session() -> Iterator[Session]:
    got = db.new_session()
    yield got
    got.close()


@pytest.fixture
def client() -> TestClient:
    return TestClient(host_with(("applydesk",))[0])


def _lock(
    client: TestClient,
    changed: list[tuple[str, str, str]] | None = None,
    releases: list[dict[str, Any]] | None = None,
    **over: Any,
) -> None:
    sent = {
        "revision": cells.revision(MODEL),
        "cells": [{"row": r, "key": k, "value": v, "how": "hand"} for r, k, v in changed or []],
        "releases": releases or [],
        "reason": "Typed in the wrong row",
        **over,
    }
    reply = client.post(f"/applydesk/operator/exercises/{MODEL}/dossiers/cells", json=sent)
    assert reply.status_code == 200, reply.text


def _rows(session: Session, kind: str = "") -> list[Message]:
    session.expire_all()
    asked = select(Message).order_by(Message.id)
    found = list(session.scalars(asked.where(Message.kind == kind) if kind else asked))
    # Let go of, so a Lock in the page's own session is not kept waiting.
    session.expunge_all()
    session.rollback()
    return found


def _pass(session: Session, ahead: timedelta = timedelta()) -> FakeAppMailer:
    """The clock's pass, ``ahead`` of now; the sample keeps its own day."""
    mailer = FakeAppMailer()
    session.expire_all()
    mail_clock.run_pass(
        session,
        lambda: mailer,
        "https://desk.example.edu/applydesk",
        lambda: datetime.now(UTC) + ahead,
    )
    return mailer


def _mine() -> str:
    """The applicant's row, by its handle."""
    row = stages.row_of(stages.plan_of(MODEL), APP)
    assert row is not None
    return row.dossier.key


def _decided(key: str) -> list[stages.Row]:
    plan = stages.plan_of(MODEL)
    column = next(c for c in plan.columns if c.key == key)
    assert isinstance(column, stages.Outcome)
    return [
        r
        for r in plan.rows
        if r.dossier.answered is not None
        and r.dossier.answered.state == "Submitted"
        and r.cells.get(key, stages.Cell("")).value in column.values
    ]


def _again(client: TestClient, session: Session, **over: Any) -> None:
    """The first outcome taken back without a word and released again."""
    off = {"key": "o1", "on": False, "opens": "", "reason": "Too early"}
    _lock(client, releases=[off])
    assert _rows(session) == []
    _lock(client, releases=[{"key": "o1", "on": True, "opens": "", **over}])


# --- Outcome notices ---------------------------------------------------------


def test_a_release_emails_each_applicant_it_shows_a_result(
    client: TestClient, session: Session
) -> None:
    """Queued in the Lock, one per application, saying its own result."""
    _again(client, session)
    rows = _rows(session)
    people = {r.dossier.answered.public_id: r.cells["o1"].value for r in _decided("o1")}  # type: ignore[union-attr]  # pyright: ignore[reportOptionalMemberAccess]  -- `_decided` keeps those with one
    ids = {a.id: a.public_id for a in session.scalars(select(Application))}
    assert {ids[r.application_id or 0] for r in rows} == set(people) and len(rows) == len(people)
    assert {r.kind for r in rows} == {"outcome-applicants"}
    mailer = _pass(session)
    (mine,) = [r for r in _rows(session) if ids[r.application_id or 0] == APP]
    assert mine.state == "sent" and f"is: {people[APP]}." in mine.body and "$" not in mine.body
    assert mine.subject.endswith(" outcome") and len(mailer.sent) <= 25
    _pass(session, timedelta(minutes=5))
    assert len(_rows(session)) == len(people)  # the clock finds nothing more


def test_a_timed_release_emails_once_it_has_opened(
    client: TestClient, session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    _again(client, session, opens="2026-12-03T09:00")
    _pass(session)
    assert _rows(session) == []
    _at(monkeypatch, datetime(2026, 12, 3, 1, tzinfo=UTC))
    _pass(session)
    found = len(_rows(session))
    assert found == len(_decided("o1"))
    _pass(session, timedelta(minutes=2))
    assert len(_rows(session)) == found


def test_a_timed_release_taken_off_first_emails_nobody(
    client: TestClient, session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    _again(client, session, opens="2026-12-03T09:00")
    _lock(client, releases=[{"key": "o1", "on": False, "opens": ""}])
    _at(monkeypatch, NOON + WEEK)
    _pass(session)
    assert _rows(session) == []


def test_releases_made_before_emails_nobody(session: Session) -> None:
    """Each sample's release is the past, as the migration marks one."""
    assert session.scalar(select(OutcomeRelease.id)) is not None
    _pass(session)
    assert _rows(session) == []


def test_an_outcome_process_does_not_email_is_silent(client: TestClient, session: Session) -> None:
    exercise = _exercise(session, MODEL)
    exercise.sends_saved = True
    session.commit()
    _again(client, session)
    _pass(session)
    assert _rows(session) == []


def test_evaluators_get_one_each_with_the_tally(client: TestClient, session: Session) -> None:
    """The gates since the outcome before it, its own evaluators alone."""
    session.add(
        EmailTemplate(
            exercise_id=_exercise(session, MODEL).id,
            item="o2",
            audience="Evaluators",
            subject="Done",
            body="$evaluator_name: $outcome",
        )
    )
    assert notices.told(session, MODEL)["o2"].evaluators == 0  # its gate is not sent yet
    session.execute(update(Gate).where(Gate.key == "g3").values(rr_state="sent"))
    session.commit()
    told = notices.told(session, MODEL)["o2"]
    session.rollback()
    _lock(client, releases=[{"key": "o2", "on": True, "opens": ""}])
    rows = _rows(session, "outcome-evaluators")
    assert len(rows) == told.evaluators > 0
    assert len({r.person_id for r in rows}) == len(rows)
    _pass(session)
    sent = next(r for r in _rows(session, "outcome-evaluators") if r.state == "sent")
    plan = stages.plan_of(MODEL)
    o2 = next(c for c in plan.columns if c.key == "o2")
    assert sent.body.split("\n")[0].endswith(f": {stages.counts(plan, o2)}")


def test_a_result_first_decided_after_the_release_is_emailed_then(
    client: TestClient, session: Session
) -> None:
    _lock(client, [(_mine(), "o1", "Pending")])
    assert _rows(session) == []
    _lock(client, [(_mine(), "o1", "Interview")])
    (row,) = _rows(session)
    assert row.kind == "outcome-applicants"


# --- Corrected or withdrawn --------------------------------------------------


def test_a_correction_is_emailed_only_where_asked(client: TestClient, session: Session) -> None:
    _lock(client, [(_mine(), "o1", "Interview")])
    assert _rows(session) == []
    _lock(client, [(_mine(), "o1", "Re-appointment")], email=True)
    _pass(session)
    (row,) = _rows(session)
    assert (row.kind, row.state) == ("correction", "sent")
    assert "has been corrected." in row.body and "is now: Re-appointment." in row.body
    assert "wrong row" not in row.body and APP in row.body


def test_a_result_taken_away_says_withdrawn(client: TestClient, session: Session) -> None:
    _lock(client, [(_mine(), "o1", "Pending")], email=True)
    _pass(session)
    (row,) = _rows(session)
    assert "has been withdrawn." in row.body and "is now: none." in row.body


def test_a_withdrawn_release_cancels_what_waits_and_emails_where_asked(
    client: TestClient, session: Session
) -> None:
    _again(client, session)
    found = len(_rows(session))
    off = {"key": "o1", "on": False, "opens": "", "reason": "Wrong list", "email": True}
    _lock(client, releases=[off])
    rows = _rows(session, "outcome-applicants")
    assert {(r.state, r.why) for r in rows} == {("canceled", "withdrawn")}
    assert len(_rows(session, "correction")) == found


def test_one_corrected_while_its_notice_waits_goes_corrected_once(
    client: TestClient, session: Session
) -> None:
    _again(client, session)
    found = len(_rows(session))
    _lock(client, [(_mine(), "o1", "Interview")], email=True)
    assert len(_rows(session)) == found
    _pass(session)
    _pass(session, timedelta(minutes=2))
    ids = {a.public_id: a.id for a in session.scalars(select(Application))}
    (row,) = [r for r in _rows(session) if r.application_id == ids[APP]]
    assert row.kind == "outcome-applicants" and "is: Interview." in row.body


def _mine_only(session: Session) -> list[tuple[str, str]]:
    """The applicant's emails, as kind and state."""
    mine = session.scalar(select(Application.id).where(Application.public_id == APP))
    return [(r.kind, r.state) for r in _rows(session) if r.application_id == mine]


def _state(session: Session, state: str) -> None:
    session.execute(update(Application).where(Application.public_id == APP).values(state=state))
    session.commit()


def test_a_result_given_again_before_the_email_goes_is_one_email(
    client: TestClient, session: Session
) -> None:
    """Withdrawn and told, then decided again, or released again (cold read)."""
    _lock(client, [(_mine(), "o1", "Pending")], email=True)
    _lock(client, [(_mine(), "o1", "Interview")])
    assert _mine_only(session) == [("correction", "canceled"), ("outcome-applicants", "waiting")]
    off = {"key": "o1", "on": False, "opens": "", "reason": "Wrong list", "email": True}
    _lock(client, releases=[off])
    _lock(client, releases=[{"key": "o1", "on": True, "opens": ""}])
    waiting = [k for k, state in _mine_only(session) if state == "waiting"]
    assert waiting == ["outcome-applicants"]


def test_released_again_while_a_server_holds_the_first_is_one_email_each(
    client: TestClient, session: Session
) -> None:
    """Claimed but not yet written, it will say the new release's result."""
    _again(client, session)
    found = len(_rows(session))
    session.execute(update(Message).values(state="sending", claimed_at=datetime.now(UTC)))
    session.commit()
    off = {"key": "o1", "on": False, "opens": "", "reason": "Wrong list"}
    _lock(client, releases=[off])
    _lock(client, releases=[{"key": "o1", "on": True, "opens": ""}])
    assert {r.state for r in _rows(session)} == {"sending"} and len(_rows(session)) == found


@pytest.mark.parametrize("first", ["correction", "outcome-applicants"])
def test_one_withdrawn_while_a_server_holds_its_email_is_told_once(
    client: TestClient, session: Session, first: str
) -> None:
    """The held correction will say it is withdrawn; a held notice will not go."""
    if first == "correction":
        _lock(client, [(_mine(), "o1", "Interview")], email=True)
    else:
        _again(client, session)
    session.execute(update(Message).values(state="sending", claimed_at=datetime.now(UTC)))
    session.commit()
    _lock(client, [(_mine(), "o1", "Pending")], email=True)
    told = [("correction", "sending")]
    if first != "correction":
        told = [("outcome-applicants", "sending"), ("correction", "waiting")]
    assert _mine_only(session) == told


def test_one_corrected_as_its_timed_release_opens_is_one_email(
    client: TestClient, session: Session
) -> None:
    """Open, its notices not yet queued, when the Lock corrects it."""
    release = session.scalars(
        select(OutcomeRelease)
        .join(Outcome, Outcome.id == OutcomeRelease.outcome_id)
        .join(Exercise, Exercise.id == Outcome.exercise_id)
        .where(Exercise.public_id == MODEL, Outcome.key == "o1")
        .where(OutcomeRelease.audience == "applicants")
    ).one()
    release.notified_at = None
    session.commit()
    _lock(client, [(_mine(), "o1", "Interview")], email=True)
    assert _mine_only(session) == [("correction", "canceled"), ("outcome-applicants", "waiting")]


@pytest.mark.parametrize("queued_first", [True, False])
def test_one_returned_to_draft_is_told_once_submitted_again(
    client: TestClient, session: Session, queued_first: bool
) -> None:
    if not queued_first:
        _state(session, "draft")
    _again(client, session)
    _state(session, "draft")
    _pass(session)
    assert ("outcome-applicants", "waiting") not in _mine_only(session)
    _state(session, "submitted")

    def submit() -> int:
        exercise = session.scalars(select(Exercise).where(Exercise.public_id == MODEL)).one()
        mine = session.scalars(select(Application).where(Application.public_id == APP)).one()
        queued = notices.submitted(session, exercise, mine)
        session.commit()
        return queued

    assert submit() == 1
    assert ("outcome-applicants", "waiting") in _mine_only(session)
    assert submit() == 0  # once


def test_one_nobody_can_read_when_it_is_written_is_canceled(
    client: TestClient, session: Session
) -> None:
    """Tried again after its application was withdrawn, say."""
    _again(client, session)
    session.execute(
        update(Application).where(Application.public_id == APP).values(state="withdrawn")
    )
    session.commit()
    _pass(session)
    _pass(session, timedelta(minutes=2))
    rows = _rows(session)
    assert [r.why for r in rows if r.state == "canceled"] == ["withdrawn"]


def test_an_open_release_whose_exercise_was_archived_emails_nobody(
    client: TestClient, session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    _again(client, session, opens="2026-12-03T09:00")
    session.execute(update(Exercise).where(Exercise.public_id == MODEL).values(closed_at=NOON))
    session.commit()
    exercises.archive(session, [MODEL], operators.Actor(None, platform=True), lambda _: False)
    session.commit()
    _at(monkeypatch, NOON + WEEK)
    _pass(session)
    assert _rows(session) == []


# --- The prompts and the template --------------------------------------------


def test_dossiers_carries_whom_each_release_emails(client: TestClient) -> None:
    page = client.get(f"/applydesk/operator/exercises/{MODEL}/dossiers").text
    assert page.count("data-mail-applicants") >= 2 and 'data-mail-evaluators="0"' in page
    assert "no email is sent yet" not in page and "data-ap-ask-email" in page


def test_the_corrected_template_is_never_owed(client: TestClient) -> None:
    email = next(e for e in workflow.usual_emails(MODEL) if e.item == "correction")
    assert email.ok and email.usual and email not in workflow.emails(MODEL)
    page = client.get(f"/applydesk/operator/exercises/{MODEL}/emails").text
    assert email.name in page and "Until you save your own" in page
    sent = {
        "item": email.item,
        "audience": email.audience,
        "name": email.name,
        "subject": "Changed",
        "body": "",
        "version": 0,
        "revision": workflow.process_revision(MODEL),
    }
    url = f"/applydesk/operator/exercises/{MODEL}/emails"
    reply = client.post(url, json=sent)
    assert reply.status_code == 400 and "needs a subject and a body" in reply.json()["error"]
    assert client.post(url, json={**sent, "body": "$change"}).status_code == 200
    assert "$closes" in client.post(url, json={**sent, "body": "$closes"}).json()["error"]


# --- The reminder ------------------------------------------------------------


@pytest.fixture
def closing(session: Session, open_form: str) -> Exercise:
    """An open form that emails drafts its reminder, with one draft."""
    exercise = _exercise(session, open_form)
    exercise.sends_saved = True
    pair = {"item": "reminder", "audience": "Applicants"}
    session.add(EmailSend(exercise_id=exercise.id, **pair))
    session.add(EmailTemplate(exercise_id=exercise.id, subject="S", body="By $closes", **pair))
    session.execute(  # the seed's own drafts
        update(Application)
        .where(Application.exercise_id == exercise.id, Application.state == "draft")
        .values(state="withdrawn")
    )
    submissions.start(session, exercise, _applicant(session))
    session.commit()
    return exercise


def _closes(session: Session, exercise: Exercise, at: datetime) -> None:
    """The form closes ``at``; its draft was begun long before."""
    there = clock.wall(exercise.timezone or clock.DEFAULT_ZONE, at=at)
    session.execute(
        update(StageRow)
        .where(StageRow.exercise_id == exercise.id, StageRow.form_state == "open")
        .values(ends_at=there.replace(tzinfo=UTC))
    )
    session.execute(
        update(Application)
        .where(Application.exercise_id == exercise.id)
        .values(started_at=at - 4 * WEEK)
    )
    session.commit()


@pytest.mark.parametrize(
    ("early", "goes"),
    [
        (WEEK + timedelta(hours=1), False),
        (WEEK - timedelta(hours=1), True),
        (WEEK - timedelta(hours=23), True),
        (WEEK - timedelta(hours=25), False),
    ],
)
def test_a_draft_is_reminded_a_week_before_or_not_at_all(
    session: Session, closing: Exercise, early: timedelta, goes: bool
) -> None:
    now = datetime.now(UTC)
    _closes(session, closing, now + early)
    mailer = _pass(session)
    assert len(mailer.sent) == goes
    if goes:
        assert mailer.sent[0].body.startswith(f"By {stages.closes_text(closing.public_id)}")
        # Once per application, though the close moves later.
        _closes(session, closing, now + WEEK + early)
        assert _pass(session, WEEK).sent == []


@pytest.mark.parametrize("again", [False, True])
def test_a_reminder_held_up_past_its_time_goes_only_if_tried_again(
    session: Session, closing: Exercise, again: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A busy service's own retry, due after its time, is no reason to go."""
    now = datetime.now(UTC)
    _closes(session, closing, now + WEEK - timedelta(hours=2))
    assert notices.due(session, now) == 1
    later = now + timedelta(days=2) - timedelta(minutes=1)
    session.execute(update(Message).values(due_at=later, state="not_sent" if again else "waiting"))
    session.commit()
    if again:
        monkeypatch.setattr(messages, "_now", lambda: later)
        assert messages.try_again(session, closing.public_id, [_rows(session)[0].id], None) == 1
        session.commit()
    assert len(_pass(session, timedelta(days=2)).sent) == again
    (row,) = _rows(session)
    assert (row.state, row.why) == (("sent", "") if again else ("canceled", "late"))


def test_one_begun_too_late_or_sent_meanwhile_is_not_reminded(
    session: Session, closing: Exercise
) -> None:
    now = datetime.now(UTC)
    _closes(session, closing, now + WEEK - timedelta(hours=2))
    session.execute(
        update(Application)
        .where(Application.exercise_id == closing.id)
        .values(started_at=now - timedelta(hours=1))
    )
    session.commit()
    assert _pass(session).sent == []
    assert session.scalar(select(Message.id)) is None
    _closes(session, closing, now + WEEK - timedelta(hours=2))
    assert notices.due(session, now) == 1
    session.execute(
        update(Application)
        .where(Application.exercise_id == closing.id)
        .values(state="submitted", submitted_at=now)
    )
    session.commit()
    assert _pass(session).sent == []
    (row,) = _rows(session)
    assert (row.state, row.why) == ("canceled", "moot")


def test_one_exercise_that_fails_holds_up_no_other(
    client: TestClient, session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    _again(client, session)

    def broken(*_: Any) -> Any:
        raise RuntimeError("?")

    monkeypatch.setattr(notices, "opened", broken)
    session.execute(update(OutcomeRelease).values(notified_at=None))
    session.commit()
    assert len(_pass(session).sent) > 0


def test_a_later_release_set_again_emails_though_made_before(
    client: TestClient, session: Session
) -> None:
    """One the migration marked, once its time is set again on Dossiers."""
    _again(client, session, opens="2026-12-03T09:00")
    session.execute(update(OutcomeRelease).values(notified_at=NOON))
    session.commit()
    _lock(client, releases=[{"key": "o1", "on": True, "opens": "2026-12-04T09:00"}])
    session.expire_all()
    live = session.scalars(
        select(OutcomeRelease).where(
            OutcomeRelease.withdrawn_at.is_(None), OutcomeRelease.opens_at.is_not(None)
        )
    ).all()
    assert [r.notified_at for r in live] == [None]
    assert process_store.is_waiting(live[0], NOON)
