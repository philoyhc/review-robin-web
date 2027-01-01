"""Apply Desk's emails (segment AD7B, rung 2): a receipt queued by the submit
that causes it, written and sent by the clock's pass, tried again only where
nothing can have gone, and the Messages page that lists them."""

from __future__ import annotations

import re
import time
from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from applydesk import exercises, mail_clock, messages, operators, sample_data, submissions
from applydesk.models import AuditEvent, EmailSend, EmailTemplate, Exercise, Message
from applydesk.tests._host import host_with
from applydesk.tests.test_submissions import _anyone, _applicant, _exercise, _keys, _valid
from applydesk.tests.test_submissions import open_form as open_form
from applydesk.tests.test_submissions import session as session
from applydesk.workflow import DEFAULT_TEMPLATES, fill
from cordware.app_mail import AppMailError, AppMessage, AppReceipt, FakeAppMailer

pytestmark = pytest.mark.usefixtures("applydesk_db")

BASE = "https://desk.example.edu/applydesk"
OWNER = operators.Actor(None, platform=True)


class Refusing(FakeAppMailer):
    """Raises ``error`` for every send."""

    def __init__(self, error: Exception) -> None:
        super().__init__()
        self.error = error
        self.asked = 0

    def send_mail(self, message: AppMessage, trace: Any = None) -> AppReceipt:
        self.asked += 1
        raise self.error


def _write(session: Session, exercise: Exercise, *, receipt: bool = True) -> None:
    """Process ticks the receipt (or nothing), and Emails has its wording."""
    session.query(EmailSend).filter_by(exercise_id=exercise.id).delete()
    session.query(EmailTemplate).filter_by(exercise_id=exercise.id).delete()
    exercise.sends_saved = True
    if receipt:
        pair = {"item": "receipt", "audience": "Applicants"}
        session.add(EmailSend(exercise_id=exercise.id, **pair))
        subject, body = DEFAULT_TEMPLATES["receipt"]
        session.add(EmailTemplate(exercise_id=exercise.id, subject=subject, body=body, **pair))
    session.flush()


def _submit(
    session: Session, exercise: Exercise, address: str = "new.applicant@example.edu"
) -> Any:
    person = _applicant(session, address)
    draft = submissions.start(session, exercise, person)
    found = submissions.submit(
        session, exercise, draft, person, _valid(_keys(session, draft)), draft.revision, _anyone
    )
    assert found == {}
    session.commit()
    return draft


@pytest.fixture
def exercise(session: Session, open_form: str) -> Exercise:
    found = _exercise(session, open_form)
    found.help_contact = "help@example.edu"
    _write(session, found)
    session.commit()
    return found


def _rows(session: Session) -> list[Message]:
    session.expire_all()
    return list(session.scalars(select(Message).order_by(Message.id)))


def _pass(session: Session, mailer: Any, at: datetime | None = None) -> dict[str, int]:
    clock: Callable[[], datetime] = (lambda: at) if at else (lambda: datetime.now(UTC))
    return dict(mail_clock.run_pass(session, lambda: mailer, BASE, clock))


def _copies(session: Session, exercise: Exercise, many: int) -> None:
    """``many`` more emails waiting, to the one person queued."""
    first = _rows(session)[0]
    for n in range(many):
        session.add(
            Message(
                exercise_id=exercise.id,
                person_id=first.person_id,
                application_id=first.application_id,
                kind="receipt",
                item="receipt",
                audience="Applicants",
                occasion=f"copy:{n}",
            )
        )
    session.commit()


# --- Queuing -----------------------------------------------------------------


def test_a_submit_queues_one_receipt_and_each_resubmission_another(
    session: Session, exercise: Exercise
) -> None:
    draft = _submit(session, exercise)
    (row,) = _rows(session)
    assert (row.kind, row.state, row.occasion) == ("receipt", "waiting", f"receipt:{draft.id}:1")
    messages.receipt(session, exercise, draft, row_person(session, row), 1)  # the same occasion
    session.commit()
    assert len(_rows(session)) == 1
    messages.receipt(session, exercise, draft, row_person(session, row), 2)
    session.commit()
    assert len(_rows(session)) == 2


def row_person(session: Session, row: Message) -> Any:
    from applydesk.models import Person

    return session.get_one(Person, row.person_id)


def test_a_submit_rolled_back_queues_nothing(session: Session, exercise: Exercise) -> None:
    person = _applicant(session)
    draft = submissions.start(session, exercise, person)
    submissions.submit(session, exercise, draft, person, _valid(_keys(session, draft)), 0, _anyone)
    session.rollback()
    assert _rows(session) == []


def test_an_unticked_receipt_is_not_queued(session: Session, exercise: Exercise) -> None:
    _write(session, exercise, receipt=False)
    _submit(session, exercise)
    assert _rows(session) == []


# --- Sending -----------------------------------------------------------------


def test_a_receipt_goes_with_its_tags_filled_and_is_kept_as_sent(
    session: Session, exercise: Exercise
) -> None:
    draft = _submit(session, exercise)
    mailer = FakeAppMailer()
    assert _pass(session, mailer) == {"sent": 1}
    (message,) = mailer.sent
    assert message.to == ("new.applicant@example.edu",)
    assert message.subject == f"{exercise.name}: application received"
    assert message.reply_to == "help@example.edu" and mail_clock.NO_REPLY not in message.body
    assert draft.public_id in message.body and "Dear New Applicant" in message.body
    assert f"{BASE}/me/exercises/{exercise.public_id}" in message.body and "$" not in message.body
    (row,) = _rows(session)
    assert (row.state, row.subject, row.body) == ("sent", message.subject, message.body)
    assert row.address == "new.applicant@example.edu" and row.finished_at is not None
    assert _pass(session, mailer) == {} and len(mailer.sent) == 1
    event = session.scalar(
        select(AuditEvent).where(AuditEvent.event_type == "exercise.emails_sent")
    )
    assert event is not None and (event.detail or {})["counts"] == {"sent": 1}


def test_no_help_address_says_nobody_reads_replies(session: Session, exercise: Exercise) -> None:
    """And the usual body's line about it goes, its tag being empty."""
    exercise.help_contact = None
    _submit(session, exercise)
    mailer = FakeAppMailer()
    _pass(session, mailer)
    (message,) = mailer.sent
    assert message.reply_to is None and message.body.endswith(mail_clock.NO_REPLY)
    assert "Questions?" not in message.body


@pytest.mark.parametrize(
    ("spoil", "why"),
    [("address", "no_address"), ("not one", "bad_address"), ("wording", "no_template")],
)
def test_one_that_cannot_be_written_is_not_sent_and_says_why(
    session: Session, exercise: Exercise, spoil: str, why: str
) -> None:
    _submit(session, exercise)
    (row,) = _rows(session)
    if spoil == "wording":
        session.query(EmailTemplate).filter_by(exercise_id=exercise.id).delete()
    else:
        row_person(session, row).email = None if spoil == "address" else "not an address"
    session.commit()
    mailer = FakeAppMailer()
    assert _pass(session, mailer) == {"not_sent": 1} and mailer.sent == []
    (row,) = _rows(session)
    assert row.why == why and why in messages.WHY


@pytest.mark.parametrize(
    ("kind", "step", "state", "why"),
    [
        ("throttled", "send", "waiting", "busy"),
        ("network", "token", "waiting", "busy"),
        ("unauthorized", "identity", "waiting", "busy"),
        ("network", "send", "may_have_gone", "broke"),
        ("server", "send", "may_have_gone", "broke"),
        ("forbidden", "send", "waiting", "busy"),
        ("unauthorized", "send", "waiting", "busy"),
        ("bad_response", "send", "not_sent", "refused"),
    ],
)
def test_only_what_cannot_have_gone_is_tried_again(
    session: Session, exercise: Exercise, kind: str, step: str, state: str, why: str
) -> None:
    _submit(session, exercise)
    assert _pass(session, Refusing(AppMailError(kind, step=step))) == {state: 1}
    (row,) = _rows(session)
    assert (row.state, row.why, row.attempts) == (state, why, 1)


def test_an_unknown_failure_while_handing_over_may_have_gone(
    session: Session, exercise: Exercise
) -> None:
    _submit(session, exercise)
    assert _pass(session, Refusing(RuntimeError("?"))) == {"may_have_gone": 1}


def test_a_busy_service_is_tried_five_times_in_about_an_hour(
    session: Session, exercise: Exercise
) -> None:
    _submit(session, exercise)
    mailer = Refusing(AppMailError("throttled", step="send"))
    at = start = datetime.now(UTC) + timedelta(seconds=1)
    for after in messages.AFTER:
        assert _pass(session, mailer, at) == {"waiting": 1}
        assert _pass(session, mailer, at + timedelta(minutes=after, seconds=-1)) == {}
        at += timedelta(minutes=after)
    assert _pass(session, mailer, at) == {"not_sent": 1}
    assert mailer.asked == messages.ATTEMPTS == 5 and at - start == timedelta(minutes=60)


def test_a_busy_service_ends_the_pass(session: Session, exercise: Exercise) -> None:
    _submit(session, exercise)
    _copies(session, exercise, 3)
    mailer = Refusing(AppMailError("throttled", step="send"))
    _pass(session, mailer)
    assert mailer.asked == 1


def test_one_put_back_once_its_exercise_is_archived_does_not_go(
    session: Session, exercise: Exercise
) -> None:
    """Held by a server as it was archived, so not canceled then (cold read)."""
    _submit(session, exercise)
    _pass(session, Refusing(AppMailError("throttled", step="send")))
    exercise.archived_at = datetime.now(UTC)
    session.commit()
    assert _pass(session, FakeAppMailer(), datetime.now(UTC) + timedelta(hours=1)) == {
        "canceled": 1
    }
    assert [r.why for r in _rows(session)] == ["archived"]


def test_a_stopping_server_takes_up_no_more(session: Session, exercise: Exercise) -> None:
    _submit(session, exercise)
    _copies(session, exercise, 3)
    mailer, at = FakeAppMailer(), datetime.now(UTC) + timedelta(seconds=1)
    mail_clock.run_pass(session, lambda: mailer, BASE, lambda: at, lambda: len(mailer.sent) == 2)
    assert len(mailer.sent) == 2


def test_twenty_five_go_in_a_minute_and_the_rest_wait(session: Session, exercise: Exercise) -> None:
    _submit(session, exercise)
    _copies(session, exercise, 29)
    at = datetime.now(UTC) + timedelta(seconds=1)
    mailer = FakeAppMailer()
    assert _pass(session, mailer, at) == {"sent": messages.A_MINUTE}
    assert _pass(session, mailer, at + timedelta(seconds=59)) == {}
    assert _pass(session, mailer, at + timedelta(seconds=61)) == {"sent": 5}


def test_one_left_by_a_stopped_server_may_have_gone_and_is_not_sent_again(
    session: Session, exercise: Exercise
) -> None:
    _submit(session, exercise)
    now = datetime.now(UTC)
    assert mail_clock._claim(session, now) is not None  # pyright: ignore[reportPrivateUsage]  -- a claim whose server then stops
    mailer = FakeAppMailer()
    assert _pass(session, mailer, now + timedelta(minutes=9)) == {}
    assert _rows(session)[0].state == "sending"
    _pass(session, mailer, now + timedelta(minutes=11))
    (row,) = _rows(session)
    assert (row.state, row.why) == ("may_have_gone", "stopped") and mailer.sent == []


def test_nothing_is_claimed_while_the_mail_service_is_not_set_up(
    session: Session, exercise: Exercise
) -> None:
    _submit(session, exercise)

    def unset() -> Any:
        raise AppMailError("not_configured", step="config", missing="X")

    with pytest.raises(AppMailError):
        mail_clock.run_pass(session, unset, BASE)
    (row,) = _rows(session)
    assert (row.state, row.attempts) == ("waiting", 0)


def test_a_sample_exercise_emails_nobody_through_the_real_mailer(session: Session) -> None:
    sample = session.scalars(
        select(Exercise).where(Exercise.public_id.in_([e.public_id for e in sample_data.EXERCISES]))
    ).first()
    assert sample is not None
    person = _applicant(session)
    session.add(
        Message(
            exercise_id=sample.id,
            person_id=person.id,
            kind="receipt",
            item="receipt",
            audience="Applicants",
            occasion="sample",
        )
    )
    session.commit()

    class Real:
        mailbox = "x@example.edu"

        def send_mail(self, *_: Any, **__: Any) -> Any:
            raise AssertionError("sent")

    assert _pass(session, Real()) == {"canceled": 1}


def test_archiving_cancels_what_waits_and_trying_again_is_refused(
    session: Session, exercise: Exercise
) -> None:
    _submit(session, exercise)
    _pass(session, Refusing(AppMailError("bad_response", step="send")))
    (row,) = _rows(session)
    _copies(session, exercise, 1)
    exercise.closed_at = datetime.now(UTC)
    session.flush()
    gone = _pictures(session, exercise)
    exercises.archive(session, [exercise.public_id], OWNER, lambda _: False, gone)
    session.commit()
    assert [r.state for r in _rows(session)] == ["not_sent", "canceled"]
    with pytest.raises(Exception, match="rchived"):
        messages.try_again(session, exercise.public_id, [row.id], None)


def _pictures(session: Session, exercise: Exercise) -> int:
    from applydesk.models import Application, ApplicationPhoto

    return (
        session.scalar(
            select(func.count())
            .select_from(ApplicationPhoto)
            .join(Application, Application.id == ApplicationPhoto.application_id)
            .where(Application.exercise_id == exercise.id, ApplicationPhoto.deleted_at.is_(None))
        )
        or 0
    )


# --- Filling -----------------------------------------------------------------


def test_fill_reads_tags_as_the_emails_page_does() -> None:
    values = {"a": "Ann", "b": ""}
    assert fill("$a ${a} $$5 $zzz", values) == "Ann Ann $5 $zzz"
    assert fill("one $b\n\ntwo", values) == "one \n\ntwo"
    assert fill("one $b\n\ntwo", values, default=True) == "two"
    assert fill("$a", {"a": "$b"}) == "$b"  # a value is not read for tags


# --- The page ----------------------------------------------------------------


@pytest.fixture
def client() -> Iterator[TestClient]:
    yield TestClient(host_with(("applydesk",))[0], follow_redirects=False)


def _page(client: TestClient, exercise: Exercise, **asked: Any) -> str:
    r = client.get(f"/applydesk/operator/exercises/{exercise.public_id}/messages", params=asked)
    assert r.status_code == 200
    return r.text


def test_the_page_lists_filters_and_pages_the_emails(
    session: Session, exercise: Exercise, client: TestClient
) -> None:
    assert "data-ms-empty" in _page(client, exercise)
    _submit(session, exercise)
    _copies(session, exercise, 60)
    page = _page(client, exercise)
    assert page.count("data-ms-row") == messages.PAGE and "Showing 1–50 of 61 emails" in page
    assert "Sending is off on this server" in page and "to send" not in page
    assert _page(client, exercise, offset=50).count("data-ms-row") == 11
    _pass(session, FakeAppMailer())
    assert _page(client, exercise, state="sent").count("data-ms-row") == messages.A_MINUTE
    assert "data-ms-none" in _page(client, exercise, state="not_sent")
    assert "data-ms-none" in _page(client, exercise, q="nobody%")
    assert _page(client, exercise, q="NEW APPL").count("data-ms-row") == messages.PAGE
    assert "data-ms-row" in _page(client, exercise, offset="x", kind="?", state="?")


def test_try_ticked_again_queues_only_this_exercise_s_unsent(
    session: Session, exercise: Exercise, client: TestClient
) -> None:
    _submit(session, exercise)
    _copies(session, exercise, 1)
    _pass(session, Refusing(AppMailError("bad_response", step="send")))
    session.rollback()
    exercise.closed_at = datetime.now(UTC)  # which still takes it (Codex on #4580)
    session.commit()
    home = client.get(f"/applydesk/operator/exercises/{exercise.public_id}").text
    assert re.search(r"data-mail-trouble>2 emails were", home)
    first, second = (row.id for row in _rows(session))
    _state(session, second, "sent")
    where = f"/applydesk/operator/exercises/{exercise.public_id}/messages/again"
    session.rollback()  # no transaction held while the route writes
    r = client.post(where, data={"email": [str(first), str(second), "x"]})
    assert r.status_code == 303 and r.headers["location"].endswith("said=again")
    assert [(m.state, m.attempts) for m in _rows(session)] == [("waiting", 0), ("sent", 1)]
    session.rollback()
    assert client.post(where, data={"email": str(first)}).headers["location"].endswith("none")
    _state(session, first, "not_sent")
    other = next(e for e in sample_data.EXERCISES if not e.archived)
    r = client.post(
        f"/applydesk/operator/exercises/{other.public_id}/messages/again",
        data={"email": str(first)},
    )
    assert r.headers["location"].endswith("none") and _rows(session)[0].state == "not_sent"


def _state(session: Session, row: int, state: str) -> None:
    session.get_one(Message, row).state = state
    session.commit()


# --- The loop ----------------------------------------------------------------


def test_the_clock_sends_with_nobody_signed_in(
    session: Session, exercise: Exercise, monkeypatch: pytest.MonkeyPatch
) -> None:
    _submit(session, exercise)
    monkeypatch.setenv("APPLYDESK_MAIL_CLOCK_SECONDS", "0.05")
    mailer = FakeAppMailer()
    monkeypatch.setattr(mail_clock, "app_mailer", lambda: mailer)
    with TestClient(host_with(("applydesk",))[0]):
        until = time.monotonic() + 10
        while _rows(session)[0].state != "sent" and time.monotonic() < until:
            session.rollback()
            time.sleep(0.05)
    assert len(mailer.sent) == 1


def test_a_real_mailer_with_no_public_address_holds(monkeypatch: pytest.MonkeyPatch) -> None:
    """An email's link would lead nowhere."""
    from applydesk.main import create_app

    app = create_app()
    assert "off" in mail_clock.holding(app)
    monkeypatch.setenv("APPLYDESK_MAIL_CLOCK_SECONDS", "30")
    monkeypatch.setattr(mail_clock, "app_mailer", object)
    assert "not set up" in mail_clock.holding(app)
    app.state.public_base_url = BASE
    assert mail_clock.holding(app) == ""
