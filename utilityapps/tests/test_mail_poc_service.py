"""The scheduled mail proof of concept's rules (segment U5, rung 4):
*Compose* checked, rows queued one per send time, and the clock's pass
claiming each due row once, sending it with nobody's token, never
retrying, and logging each step with no address, body or token."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta, tzinfo
from typing import cast

import pytest
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from cordware.app_mail import (
    AppMailError,
    AppMessage,
    AppReceipt,
    AppSender,
    FakeAppMailer,
    Step,
    Trace,
)
from utilityapps import db, diaglog
from utilityapps.mail_poc import service
from utilityapps.mail_poc.service import Refused
from utilityapps.models import DiagnosticEvent, MailPocSend

pytestmark = pytest.mark.usefixtures("utility_db")

# 10:00 in Singapore is 02:00 UTC.
NOW = datetime(2026, 12, 4, 2, 0, tzinfo=UTC)
TO = ["ada@example.edu", "ben@example.edu"]


def local(hhmm: str, day: int = 4) -> str:
    return f"2026-12-{day:02d}T{hhmm}"


def compose(times: list[str] | None = None, to: list[str] | None = None) -> service.Compose:
    return service.check(to or TO, "Hello", "Body text", times, NOW)


def test_times_are_singapore_time_and_blanks_are_ignored() -> None:
    checked = compose(["", local("10:30"), "", local("10:05"), ""])
    assert checked.send_at == (
        datetime(2026, 12, 4, 2, 5, tzinfo=UTC),
        datetime(2026, 12, 4, 2, 30, tzinfo=UTC),
    )


@pytest.mark.parametrize(
    ("times", "said"),
    [
        (["", "", "", "", ""], "Fill in at least one send time."),
        ([local("09:59")], "has passed."),
        ([local("10:01", day=11)], "more than seven days ahead."),
        ([local("10:30"), local("10:30")], "Two send times are the same minute."),
        ([local("10:30")] * 6, "At most 5 send times."),
        (["tomorrow"], "is not a date and time."),
        (["0001-01-01T00:00"], "is not a date and time."),
        (["2026-12-04T10:30+08:00"], "Give the time without a zone"),
    ],
)
def test_bad_times_are_refused(times: list[str], said: str) -> None:
    with pytest.raises(Refused, match=said):
        compose(times)


@pytest.mark.parametrize(
    ("to", "said"),
    [
        ([], "Add at least one addressee."),
        (["  "], "Add at least one addressee."),
        (["not-an-address"], "is not an email address."),
        ([f"p{i}@example.edu" for i in range(11)], "At most 10 addressees."),
    ],
)
def test_bad_addressees_are_refused(to: list[str], said: str) -> None:
    with pytest.raises(Refused, match=said):
        service.check(to, "Hello", "Body", [local("10:30")], NOW)


def test_addressees_are_deduplicated_ignoring_case() -> None:
    checked = compose([local("10:30")], ["Ada@example.edu", "ada@EXAMPLE.edu", "ben@example.edu"])
    assert checked.to == ("Ada@example.edu", "ben@example.edu")


@pytest.mark.parametrize(
    ("subject", "body", "said"),
    [("", "b", "subject"), ("x" * 201, "b", "subject is longer"), ("s", "  ", "Write a message")],
)
def test_subject_and_body_are_required(subject: str, body: str, said: str) -> None:
    with pytest.raises(Refused, match=said):
        service.check(TO, subject, body, [local("10:30")], NOW)


def test_send_now_is_one_row_due_now() -> None:
    assert service.check(TO, "s", "b", None, NOW).send_at == (NOW,)


def rows() -> list[MailPocSend]:
    session = db.new_session()
    try:
        return list(session.scalars(select(MailPocSend).order_by(MailPocSend.send_at)))
    finally:
        session.close()


@pytest.fixture(autouse=True)
def _log_clock(monkeypatch: pytest.MonkeyPatch) -> None:
    """The log's own clock stands at `NOW`: a write prunes by it, and the
    real one would drop this file's rows once it passes `NOW` + 30 days."""

    class Frozen(datetime):
        @classmethod
        def now(cls, tz: tzinfo | None = None) -> datetime:
            return NOW

    monkeypatch.setattr(diaglog, "datetime", Frozen)


def log_rows() -> list[DiagnosticEvent]:
    session = db.new_session()
    try:
        return list(session.scalars(select(DiagnosticEvent).order_by(DiagnosticEvent.id)))
    finally:
        session.close()


def queue(times: list[str] | None) -> str:
    session = db.new_session()
    try:
        return service.queue(session, compose(times), "admin@example.edu", NOW)
    finally:
        session.close()


def test_a_schedule_queues_one_row_per_time_sharing_a_batch() -> None:
    batch = queue([local("10:05"), local("10:10"), local("10:15")])
    queued = rows()
    assert [r.batch_id for r in queued] == [batch] * 3
    assert {r.status for r in queued} == {"pending"}
    assert queued[0].to_addresses == "ada@example.edu\nben@example.edu"
    (event,) = log_rows()
    assert (event.event, event.recipients, event.ref) == ("send.queued", 2, batch)


def run(sender: object, now: datetime) -> service.PassResult:
    session = db.new_session()
    try:
        return service.run_pass(session, lambda: cast("AppSender", sender), now)
    finally:
        session.close()


def test_a_pass_sends_only_what_is_due_once() -> None:
    queue([local("10:05"), local("10:10")])
    fake = FakeAppMailer()
    assert run(fake, NOW) == service.PassResult(0, 0, 0)
    assert run(fake, NOW + timedelta(minutes=5)) == service.PassResult(1, 1, 0)
    assert run(fake, NOW + timedelta(minutes=6)) == service.PassResult(0, 0, 0)
    assert [r.status for r in rows()] == ["sent", "pending"]
    assert fake.sent == [AppMessage(tuple(TO), "Hello", "Body text")]
    assert run(fake, NOW + timedelta(minutes=10)).sent == 1
    assert len(fake.sent) == 2


def test_two_passes_racing_send_a_row_once() -> None:
    """The claim is a conditional update: a second pass finding the same
    due row cannot claim it once the first has."""
    queue([local("10:05")])
    session_a, session_b = db.new_session(), db.new_session()
    try:
        at = NOW + timedelta(minutes=5)
        (due,) = service._due(session_a, at)  # pyright: ignore[reportPrivateUsage]  -- the race itself
        first = service._claim_one(session_a, due, at)  # pyright: ignore[reportPrivateUsage]  -- the race itself
        second = service._claim_one(session_b, due, at)  # pyright: ignore[reportPrivateUsage]  -- the race itself
    finally:
        session_a.close()
        session_b.close()
    assert first and not second


class Failing:
    mailbox = "notify@example.edu"

    def __init__(self, error: AppMailError) -> None:
        self.error = error
        self.calls = 0

    def send_mail(self, message: AppMessage, trace: Trace) -> AppReceipt:
        self.calls += 1
        trace(
            Step(
                "mail.send",
                "failed",
                status=self.error.status,
                code=self.error.code,
                request_id=self.error.request_id,
                recipients=len(message.to),
            )
        )
        raise self.error


def test_a_failed_send_is_marked_failed_and_never_retried() -> None:
    queue([local("10:05")])
    failing = Failing(AppMailError("server", step="send", status=503, request_id="req-503"))
    assert run(failing, NOW + timedelta(minutes=5)).failed == 1
    assert run(failing, NOW + timedelta(minutes=6)).claimed == 0
    assert failing.calls == 1
    (row,) = rows()
    assert (row.status, row.request_id) == ("failed", "req-503")
    assert row.error is not None and row.error.startswith("server at send (503)")


class Raising:
    mailbox = "notify@example.edu"

    def send_mail(self, message: AppMessage, trace: Trace) -> AppReceipt:
        raise ValueError("a malformed endpoint")


def test_an_unexpected_error_fails_the_row_rather_than_stranding_it() -> None:
    queue([local("10:05"), local("10:10")])
    result = run(Raising(), NOW + timedelta(minutes=10))
    assert result == service.PassResult(2, 0, 2)
    failed = ("failed", "unexpected error (ValueError)")
    assert [(r.status, r.error) for r in rows()] == [failed] * 2


def test_each_row_is_claimed_as_it_is_sent() -> None:
    """A row waiting behind a slow send is not shown *Interrupted*: its
    claim time is when its own send began."""
    queue([local("10:05"), local("10:10")])
    seen: list[list[str]] = []

    class Watching(FakeAppMailer):
        def send_mail(self, message: AppMessage, trace: Trace = lambda step: None) -> AppReceipt:
            seen.append([r.status for r in rows()])
            return super().send_mail(message, trace)

    run(Watching(), NOW + timedelta(minutes=10))
    assert seen == [["sending", "pending"], ["sent", "sending"]]


def test_an_unconfigured_mailer_fails_the_claimed_rows() -> None:
    queue([local("10:05")])

    def unconfigured() -> AppSender:
        raise AppMailError("not_configured", step="config", missing="NOTIFICATIONS_MAILBOX")

    session = db.new_session()
    try:
        result = service.run_pass(session, unconfigured, NOW + timedelta(minutes=5))
    finally:
        session.close()
    assert result == service.PassResult(1, 0, 1)
    (row,) = rows()
    assert row.status == "failed" and "NOTIFICATIONS_MAILBOX" in (row.error or "")


def test_the_log_holds_no_address_subject_or_body() -> None:
    queue([local("10:05")])
    run(FakeAppMailer(), NOW + timedelta(minutes=5))
    events = log_rows()
    assert [e.event for e in events] == [
        "send.queued",
        "token.cached",
        "mail.send",
        "clock.pass",
    ]
    text = repr([vars(e) for e in events])
    for private in ("ada@example.edu", "ben@example.edu", "Hello", "Body text"):
        assert private not in text
    send = events[2]
    assert (send.status, send.recipients, send.ref) == (202, 2, str(rows()[0].id))


def test_rows_older_than_thirty_days_are_pruned() -> None:
    diaglog.record("mail_poc", "send.queued", "ok", now=NOW - timedelta(days=31))
    diaglog.record("mail_poc", "send.queued", "ok", now=NOW - timedelta(days=29))
    run(FakeAppMailer(), NOW)
    assert len(log_rows()) == 1


def test_writing_a_row_prunes_the_old_ones_with_no_clock() -> None:
    """Finding U5 of 2026-12-23: the token and scope checks write rows
    with the clock off, so a write prunes too."""
    diaglog.record("mail_poc", "check.token", "ok", now=NOW - timedelta(days=31))
    diaglog.record("mail_poc", "check.token", "ok", now=NOW - timedelta(days=29))
    diaglog.record("mail_poc", "check.scope", "ok", now=NOW)
    assert [r.event for r in log_rows()] == ["check.token", "check.scope"]


def test_a_failed_prune_keeps_the_row_just_written(monkeypatch: pytest.MonkeyPatch) -> None:
    def broken(*_: object) -> int:
        raise SQLAlchemyError("no")

    monkeypatch.setattr(diaglog, "prune", broken)
    diaglog.record("mail_poc", "check.token", "ok", now=NOW)
    assert len(log_rows()) == 1


def test_a_row_left_sending_shows_interrupted() -> None:
    row = MailPocSend(status="sending", claimed_at=NOW)
    assert service.state(row, NOW + timedelta(minutes=4)) == "Sending"
    assert service.state(row, NOW + timedelta(minutes=6)) == "Interrupted"


def test_the_first_time_defaults_five_minutes_ahead_in_singapore() -> None:
    assert service.default_time(NOW) == "2026-12-04T10:05"
