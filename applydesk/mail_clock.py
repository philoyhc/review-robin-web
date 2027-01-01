"""Apply Desk's mail clock (segment AD7B, R3 and R4): a loop started with the
application that writes and sends what is waiting in ``message``, with nobody
signed in, after Utilities' (`utilityapps/mail_poc/clock.py`). It only sends:
no state of an exercise depends on it.

Off unless ``APPLYDESK_MAIL_CLOCK_SECONDS`` is set. Each server may run one:
an email is claimed by one update before it is sent, so no two send it. One
claimed and not finished in `STRANDED` may have gone, and is never sent again
by itself; nor is one whose connection broke while it was handed over.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from collections import Counter
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

from fastapi import FastAPI
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from applydesk import (
    audit,
    db,
    email_store,
    entries,
    exercise_lock,
    gate_mail,
    messages,
    notices,
    sample_data,
    stages,
    submissions,
    workflow,
)
from applydesk.models import Application, Exercise, Message, Person
from cordware.app_mail import (
    AppMailError,
    AppMessage,
    AppSender,
    FakeAppMailer,
    app_mailer,
    looks_like_address,
)

log = logging.getLogger(__name__)

#: A claimed email not finished by now was on a server that stopped.
STRANDED = timedelta(minutes=10)

NO_REPLY = "Please do not reply to this email: nobody reads replies to it."


class _Stop(Exception):
    """The email is not to go: it cannot be written, or what it says no
    longer holds. ``why`` is its key in `messages.WHY`."""

    def __init__(self, why: str, state: str = messages.NOT_SENT) -> None:
        super().__init__(why)
        self.why, self.state = why, state


def interval() -> float:
    return db.ApplyDeskSettings().mail_clock_seconds


def holding(app: FastAPI) -> str:
    """Why emails wait and do not go from this server, else empty: what
    Messages says."""
    if interval() <= 0:
        return "Sending is off on this server, so emails wait here."
    try:
        # The local stand-in, from which nothing leaves, needs no address.
        ready = isinstance(app_mailer(), FakeAppMailer) or _base(app)
    except AppMailError:
        ready = False
    return "" if ready else "Sending is not set up on this server, so emails wait here."


def _base(app: FastAPI) -> str:
    """Where the application is served from, for a link in an email: a clock
    has no request to read it from."""
    return (getattr(app.state, "public_base_url", None) or "").rstrip("/")


# --- One email ---------------------------------------------------------------


def _claim(session: Session, now: datetime) -> Message | None:
    """The next email due, taken by this server alone; None when none is, or
    when enough went in the last minute."""
    while True:
        gone = session.scalar(
            select(func.count())
            .select_from(Message)
            .where(Message.claimed_at > now - timedelta(minutes=1))
        )
        found = session.scalar(
            select(Message.id)
            .where(Message.state == messages.WAITING, Message.due_at <= now)
            .order_by(Message.due_at, Message.id)
            .limit(1)
        )
        if found is None or (gone or 0) >= messages.A_MINUTE:
            session.rollback()
            return None
        taken = session.execute(
            update(Message)
            .where(Message.id == found, Message.state == messages.WAITING)
            .values(
                state=messages.SENDING,
                claimed_at=now,
                attempts=Message.attempts + 1,
                why="",
                # Blank until written: `messages.unwritten` tells by it.
                subject="",
                body="",
            )
            .returning(Message.id)
            .execution_options(synchronize_session=False)
        ).all()
        session.commit()
        if taken:
            return session.get(Message, found, populate_existing=True)


def _written(session: Session, row: Message, base: str, now: datetime) -> AppMessage:
    """The email, its tags filled from how things stand now, and kept on its
    row as it goes out; `_Stop` where it cannot be. Under the exercise's
    shared lock until the caller commits, and read afresh: a Lock under way
    is waited for, so what it changes is never sent as it was."""
    session.expire_all()
    exercise = session.get_one(Exercise, row.exercise_id)
    exercise_lock.hold(session, exercise, shared=True)
    for at, why in ((exercise.deleted_at, "deleted"), (exercise.archived_at, "archived")):
        if at is not None:
            raise _Stop(why, messages.CANCELED)
    person = session.get_one(Person, row.person_id)
    # Read first: what the email is about may be gone, whatever its address.
    values = _values(session, row, exercise, person, base, now)
    row.address = (person.email or "").strip()
    if not row.address:
        raise _Stop("no_address")
    if not looks_like_address(row.address):
        raise _Stop("bad_address")
    usual_one = row.kind in workflow.USUAL or row.kind in workflow.GATE_MAIL
    pair = (row.kind if row.kind in workflow.USUAL else row.item, row.audience)
    kept = email_store.templates(session, exercise.public_id).get(pair)
    usual = workflow.DEFAULT_TEMPLATES[row.kind]
    if kept is not None:
        subject, body, written = kept.subject, kept.body, kept.written
    else:  # never saved: a sample's may still be written, as its default
        (subject, body), written = (
            usual,
            usual_one or workflow.sample_wrote(exercise.public_id, pair),
        )
    if not written:
        raise _Stop("no_template")
    # A subject is one line, whatever a name holds.
    row.subject = " ".join(workflow.fill(subject, values).split())
    row.body = workflow.fill(body, values, default=body == usual[1])
    reply = (exercise.help_contact or "").strip()
    if not looks_like_address(reply):
        reply = ""
        row.body += f"\n\n{NO_REPLY}"
    return AppMessage((row.address,), row.subject, row.body, reply_to=reply or None)


def _number(public_id: str) -> Callable[[str], int]:
    """A gate's number on the pages, by its key."""
    plan = stages.plan_of(public_id)
    return lambda key: gate.number if (gate := stages.gate_keyed(plan, key)) else 0


def _review_robin(base: str) -> str:
    """Review Robin's ``/me``, beside Apply Desk on the host (as
    `routes_operator._rr_me`)."""
    return f"{base.removesuffix('/applydesk')}/reviewrobin/me"


def _values(
    session: Session, row: Message, exercise: Exercise, person: Person, base: str, now: datetime
) -> dict[str, str]:
    """What the email's tags say, as things stand ``now``; `_Stop` where
    there is no longer anything to say."""
    application = session.get(Application, row.application_id) if row.application_id else None
    public_id, kind = exercise.public_id, row.kind
    if kind in workflow.GATE_MAIL:
        found = gate_mail.values(session, row, _number(public_id), _review_robin(base))
        if found is None:
            raise _Stop("gate", messages.CANCELED)
        return dict(found)
    outcome = change = stage = lines = ""
    added = {"title": "", "text": "", "date": ""}
    if kind == "reminder":
        if (
            application is None
            or application.state != "draft"
            or not submissions.is_open(session, exercise, now)
        ):
            raise _Stop("moot", messages.CANCELED)
        if notices.too_late(session, public_id, row.queued_at, now):
            raise _Stop("late", messages.CANCELED)
    elif kind == "change":
        lines = notices.changes_for(session, exercise, int(row.item), row.person_id)
        if not lines:
            raise _Stop("unconcerned", messages.CANCELED)
    elif kind == entries.KIND:
        says = entries.values(session, row)
        if isinstance(says, str):
            raise _Stop(says, messages.CANCELED)
        added = says
    elif kind != "receipt":
        plan = stages.plan_of(public_id)
        column = next((c for c in plan.columns if c.key == row.item), None)
        if kind == "outcome-evaluators":
            if not isinstance(column, stages.Outcome) or not notices.open_to_evaluators(
                session, exercise, row.item, now
            ):
                raise _Stop("withdrawn", messages.CANCELED)
            outcome = stages.counts(plan, column)
        else:
            outcome = notices.showing(session, exercise, row.item, row.application_id or 0, now)
            if kind == "correction":
                if application is None or application.state != "submitted":
                    raise _Stop("withdrawn", messages.CANCELED)
                change = "corrected" if outcome else "withdrawn"
                outcome = outcome or "none"
            elif not outcome:
                raise _Stop("withdrawn", messages.CANCELED)
        stage = notices.stage_name(session, exercise, plan, row.item)
    return {
        "applicant_name": person.label,
        "evaluator_name": messages.names(session, exercise, [person])[person.id],
        "closes": stages.closes_text(public_id) if kind == "reminder" else "",
        "stage_name": stage,
        "outcome": outcome,
        "change": change,
        "changes": lines,
        **added,
        "exercise_name": exercise.name or exercise.public_id,
        "application_id": application.public_id if application is not None else "",
        "exercise_url": f"{base}/me/exercises/{exercise.public_id}",
        "help_contact": (exercise.help_contact or "").strip(),
    }


def _end(session: Session, row: Message, state: str, why: str = "") -> str:
    row.state, row.why, row.finished_at = state, why, datetime.now(UTC)
    session.commit()
    return state


def _later(session: Session, row: Message, now: datetime) -> str:
    """Nothing was handed over: wait and try again, up to `messages.ATTEMPTS`."""
    if row.attempts >= messages.ATTEMPTS:
        return _end(session, row, messages.NOT_SENT, "busy")
    row.state, row.why = messages.WAITING, "busy"
    row.due_at = now + timedelta(minutes=messages.AFTER[row.attempts - 1])
    session.commit()
    return messages.WAITING


def _send(session: Session, row: Message, mailer: AppSender, base: str, now: datetime) -> str:
    """Write and send a claimed email; the state it ends in."""
    public_id = session.get_one(Exercise, row.exercise_id).public_id
    if sample_data.is_sample(public_id) and not isinstance(mailer, FakeAppMailer):
        return _end(session, row, messages.CANCELED, "sample")
    try:
        message = _written(session, row, base, now)
        session.commit()  # what is about to go, before it goes
    except _Stop as stop:
        return _end(session, row, stop.state, stop.why)
    except Exception:
        log.exception("an email could not be written", extra={"event": "applydesk.mail_unwritten"})
        session.rollback()
        return _end(session, row, messages.NOT_SENT, "failed")
    try:
        mailer.send_mail(message)
    except AppMailError as error:
        # Turned away whole, mailbox and all, or for now: not this email.
        if error.step != "send" or error.kind in ("throttled", "unauthorized", "forbidden"):
            return _later(session, row, now)
        if error.kind in ("network", "server"):
            return _end(session, row, messages.MAYBE, "broke")
        return _end(session, row, messages.NOT_SENT, "refused")
    except Exception:
        log.exception("an email's send raised", extra={"event": "applydesk.mail_raised"})
        session.rollback()
        return _end(session, row, messages.MAYBE, "broke")
    return _end(session, row, messages.SENT)


# --- One pass ----------------------------------------------------------------


def run_pass(
    session: Session,
    sender: Callable[[], AppSender],
    base: str,
    clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    stopping: Callable[[], bool] = lambda: False,
) -> Counter[str]:
    """Queue what the time alone causes (`notices.due`), then send what is
    due, as many as the minute allows; how each ended. Ends
    early when the mail service is busy, as the rest would only be refused too,
    or when the server is ``stopping``.
    Nothing is claimed while the mail service is not set up, so nothing
    fails for it."""
    now = clock()
    session.execute(
        update(Message)
        .where(Message.state == messages.SENDING, Message.claimed_at < now - STRANDED)
        .values(state=messages.MAYBE, why="stopped", finished_at=now)
        .execution_options(synchronize_session=False)
    )
    session.commit()
    notices.due(session, now)
    now = clock()  # what was just queued is due
    due = select(Message.id).where(Message.state == messages.WAITING, Message.due_at <= now)
    if session.scalar(due.limit(1)) is None:
        session.rollback()
        return Counter()
    session.rollback()
    mailer = sender()  # raises, logged by the host, where it is not set up
    ended: Counter[tuple[int, str]] = Counter()
    while not stopping() and (row := _claim(session, clock())) is not None:
        exercise_id = row.exercise_id
        state = _send(session, row, mailer, base, clock())
        ended[exercise_id, state] += 1
        if state == messages.WAITING:
            break
    for exercise_id in {e for e, _ in ended}:
        counts = {s: n for (e, s), n in ended.items() if e == exercise_id}
        audit.write_event(
            session,
            event_type="exercise.emails_sent",
            actor=None,
            exercise=session.get_one(Exercise, exercise_id),
            payload=audit.counts(**counts),
        )
    session.commit()
    return Counter({s: sum(n for (_, t), n in ended.items() if t == s) for _, s in ended})


def one_pass(app: FastAPI, stopping: Callable[[], bool] = lambda: False) -> Counter[str]:
    if holding(app):
        return Counter()
    session = db.new_session()
    try:
        return run_pass(session, app_mailer, _base(app), stopping=stopping)
    finally:
        session.close()


async def run_forever(app: FastAPI, every: float, stop: asyncio.Event) -> None:
    """A pass every ``every`` seconds, in a worker thread. One that raises is
    logged and the loop goes on: a database not yet migrated, or briefly
    down, must not stop Apply Desk."""
    while not stop.is_set():
        try:
            ended = await asyncio.to_thread(one_pass, app, stop.is_set)
            if ended:
                log.info(
                    "mail clock pass", extra={"event": "applydesk.mail_pass", "ended": dict(ended)}
                )
        except Exception:
            log.exception("mail clock pass failed", extra={"event": "applydesk.mail_pass_failed"})
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(stop.wait(), timeout=every)
