"""The emails an exercise sends (segment AD7B): each one queued here, in the
transaction of what caused it, then written and sent by the clock
(`mail_clock`); and the Messages page's rows, with *Try ticked again*.

An email is *waiting*, then *sending* while a server holds it, and ends
*sent*, *may have gone*, *not sent* or *canceled*. Only *may have gone* and
*not sent* are tried again, by an operator: nothing here decides to send a
person something they may already have.
"""

from __future__ import annotations

from collections.abc import Collection, Iterable
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import ColumnElement, Select, and_, func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from applydesk import (
    audit,
    clock,
    db,
    email_store,
    paging,
    panels_store,
    sample_data,
    standing,
    workflow,
)
from applydesk.models import Application, Exercise, Message, Person, RosterEntry

WAITING, SENDING, SENT, MAYBE, NOT_SENT, CANCELED = (
    "waiting",
    "sending",
    "sent",
    "may_have_gone",
    "not_sent",
    "canceled",
)
#: Each state as the page names it, and its chip's tone. One being sent reads
#: as waiting: it is a moment.
STATES: dict[str, tuple[str, str]] = {
    WAITING: ("Waiting", "warn"),
    SENDING: ("Waiting", "warn"),
    SENT: ("Sent", "info"),
    MAYBE: ("May have gone", "warn"),
    NOT_SENT: ("Not sent", "bad"),
    CANCELED: ("Canceled", "mute"),
}
#: The states *Try ticked again* works on.
AGAIN = (MAYBE, NOT_SENT)
KINDS = workflow.KIND_LABELS
#: Why one is where it is, by the key its row keeps.
WHY: dict[str, str] = {
    "": "",
    "no_address": "No address on record",
    "bad_address": "The address on record is not an email address",
    "no_template": "Its wording on Emails is not written",
    "busy": "The mail service was busy, could not be reached or turned Apply Desk away",
    "refused": "The mail service refused it",
    "broke": "The connection broke while it was being handed over. Ask them before trying again.",
    "stopped": "The server stopped while it was being handed over. Ask them before trying again.",
    "failed": "Something went wrong before it was handed over",
    "sample": "A sample exercise emails nobody",
    "withdrawn": "The result was withdrawn first, or the application was",
    "replaced": "A later email about the same result went instead",
    "moot": "The application was no longer a draft, or the form had closed",
    "late": "Its time had passed by over a day before it could go",
    "unconcerned": "It no longer concerned them: withdrawn, taken off or back in draft",
    "gate": "The gate's session had closed, or they were done or no longer paired",
    "taken_down": "It was taken down from the timeline first",
    "archived": "The exercise was archived first",
    "deleted": "The exercise was deleted first",
}
PAGE = 50
#: How many a minute Apply Desk hands over, all exercises and servers
#: together: Microsoft takes 30 a minute from one mailbox, which Cordware's
#: other applications send from too.
A_MINUTE = 25


#: How many times an email is tried, and how long after each try the next
#: is: about an hour in all (R4).
AFTER = (1, 4, 15, 40)
ATTEMPTS = len(AFTER) + 1


def _now() -> datetime:
    return datetime.now(UTC)


# --- Queuing -----------------------------------------------------------------


def queue(session: Session, row: Message) -> bool:
    """Add ``row`` unless its occasion was queued before, by whichever
    server; whether it was added. Flushes."""
    try:
        with session.begin_nested():
            session.add(row)
    except IntegrityError as error:
        if not db.lost_a_race(error):
            raise
        return False
    return True


def receipt(
    session: Session, exercise: Exercise, application: Application, person: Person, number: int
) -> None:
    """A submission's receipt, where Process ticks it: one for each time the
    application is submitted (``number``, its version's). In the submit's
    transaction, so there is none for one that fails."""
    saved = email_store.sends(session, exercise.public_id)
    if workflow.ticked(saved, exercise.public_id, "receipt", workflow.APPLICANTS):
        queue(
            session,
            Message(
                exercise_id=exercise.id,
                person_id=person.id,
                application_id=application.id,
                kind="receipt",
                item="receipt",
                audience=workflow.APPLICANTS,
                occasion=f"receipt:{application.id}:{number}",
            ),
        )


def cancel(session: Session, exercise: Exercise, why: str) -> None:
    """What the exercise has waiting will not go: it was archived or
    deleted."""
    stop(session, why, Message.exercise_id == exercise.id)


def stop(session: Session, why: str, *which: ColumnElement[bool]) -> None:
    """The waiting emails ``which`` names will not go, in the caller's
    transaction. One a server holds already goes."""
    session.execute(
        update(Message)
        .where(Message.state == WAITING, *which)
        .values(state=CANCELED, why=why, finished_at=_now())
        .execution_options(synchronize_session=False)
    )


def put_back(session: Session, occasion: str) -> bool:
    """An email canceled before it went waits again; whether it was one."""
    at = _now()
    found = session.execute(
        update(Message)
        .where(Message.occasion == occasion, Message.state == CANCELED)
        .values(state=WAITING, why="", attempts=0, queued_at=at, due_at=at, finished_at=None)
        .returning(Message.id)
        .execution_options(synchronize_session=False)
    ).all()
    return bool(found)


def unwritten() -> ColumnElement[bool]:
    """An email that will still be written from how things then stand:
    waiting, or held by a server that has yet to read them. Asked under the
    exercise's full lock, which the writing waits for."""
    return or_(Message.state == WAITING, and_(Message.state == SENDING, Message.body == ""))


def try_again(session: Session, public_id: str, ids: Iterable[int], actor: Person | None) -> int:
    """*Try ticked again*: each of the exercise's ``ids`` that may have gone
    or was not sent waits once more; how many. Works on a closed exercise,
    not an archived one. Flushes."""
    exercise = panels_store.lock(session, public_id)
    if exercise.archived_at is not None:
        raise email_store.Refused(standing.ARCHIVED.message, key=standing.ARCHIVED.key)
    at = _now()
    found = session.execute(
        update(Message)
        .where(
            Message.exercise_id == exercise.id,
            Message.id.in_(set(ids)),
            Message.state.in_(AGAIN),
        )
        .values(state=WAITING, why="", attempts=0, queued_at=at, due_at=at, finished_at=None)
        .returning(Message.id)
        .execution_options(synchronize_session=False)
    ).all()
    if found:
        audit.write_event(
            session,
            event_type="exercise.emails_retried",
            actor=actor,
            exercise=exercise,
            payload=audit.counts(emails=len(found)),
        )
    session.flush()
    return len(found)


# --- The Messages page --------------------------------------------------------


@dataclass(frozen=True)
class Row:
    """One email as the page lists it. ``subject`` and ``body`` are blank
    until it was written; ``when`` is when it ended, else was queued."""

    id: int
    name: str
    address: str
    kind: str
    subject: str
    body: str
    state: str
    tone: str
    why: str
    when: str
    waiting: bool
    again: bool
    maybe: bool


@dataclass(frozen=True)
class Listing:
    """The page's rows and what it says above them. ``total`` is how many the
    exercise has, whatever the filters show; ``minutes`` how long those
    waiting should take, those of other exercises ahead of them included."""

    rows: tuple[Row, ...]
    page: paging.Page
    total: int
    waiting: int
    minutes: int


def _like(text: str) -> str:
    escaped = text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def names(session: Session, exercise: Exercise, people: Collection[Person]) -> dict[int, str]:
    """What to call each person, by ID: their own name, else the one the
    exercise's Panels table has for them, who may never have signed in, else
    the one a gate's page shows for their address, else the address."""
    unnamed = [p for p in people if not p.display_name]
    if not unnamed:
        return {p.id: p.label for p in people}
    typed = {
        person_id: name
        for person_id, name in session.execute(
            select(RosterEntry.person_id, RosterEntry.name).where(
                RosterEntry.exercise_id == exercise.id,
                RosterEntry.person_id.in_([p.id for p in unnamed]),
            )
        )
    }
    known = sample_data.people_pools(exercise.public_id)["institution"]["members"]
    by_address = {email.casefold(): name for name, email in known}
    return {
        p.id: p.display_name
        or typed.get(p.id)
        or by_address.get((p.email or "").casefold())
        or p.label
        for p in people
    }


def _called(session: Session, exercise: Exercise, q: str) -> list[int]:
    """Those emailed who have no name of their own and whom the page calls
    something holding ``q``, casefolded."""
    unnamed = session.scalars(
        select(Person).where(
            Person.display_name.is_(None),
            Person.id.in_(select(Message.person_id).where(Message.exercise_id == exercise.id)),
        )
    ).all()
    found = names(session, exercise, unnamed)
    return [person_id for person_id, name in found.items() if q in name.casefold()]


def _filtered(
    session: Session, exercise: Exercise, q: str, state: str, kind: str
) -> Select[Message, Person]:
    asked = (
        select(Message, Person)
        .join(Person, Person.id == Message.person_id)
        .where(Message.exercise_id == exercise.id)
    )
    if state in STATES:
        asked = asked.where(
            Message.state.in_((WAITING, SENDING)) if state == WAITING else Message.state == state
        )
    if kind in KINDS:
        asked = asked.where(Message.kind == kind)
    if q := q.strip():
        like = _like(q.casefold())
        found: list[ColumnElement[bool]] = [
            Person.display_name_key.like(like, escape="\\"),
            Person.email_key.like(like, escape="\\"),
            Person.id.in_(_called(session, exercise, q.casefold())),
            func.lower(Message.address).like(like, escape="\\"),
            func.lower(Message.subject).like(like, escape="\\"),
        ]
        asked = asked.where(or_(*found))
    return asked


def _row(message: Message, person: Person, name: str, zone: str) -> Row:
    state, tone = STATES[message.state]
    why = WHY[message.why]
    if message.state == WAITING and message.attempts:
        why += f". Tried {message.attempts} of {ATTEMPTS} times; again at "
        why += clock.stamp(message.due_at, zone)
    return Row(
        id=message.id,
        name=name,
        address=message.address or person.email or "",
        kind=KINDS[message.kind],
        subject=message.subject,
        body=message.body,
        state=state,
        tone=tone,
        why=why,
        when=clock.stamp(message.finished_at or message.queued_at, zone),
        waiting=message.state in (WAITING, SENDING),
        again=message.state in AGAIN,
        maybe=message.state == MAYBE,
    )


def listing(
    public_id: str, q: str = "", state: str = "", kind: str = "", offset: int = 0
) -> Listing:
    """The Messages page's table: newest first, ``PAGE`` at a time."""
    session = db.new_session()
    try:
        exercise = session.scalar(select(Exercise).where(Exercise.public_id == public_id))
        if exercise is None:
            return Listing((), paging.page(0, 0, PAGE), 0, 0, 0)
        asked = _filtered(session, exercise, q, state, kind)
        matching = session.scalar(select(func.count()).select_from(asked.subquery())) or 0
        where = paging.page(matching, offset, PAGE)
        rows = session.execute(
            asked.order_by(Message.id.desc()).offset(where.offset).limit(PAGE)
        ).all()
        called = names(session, exercise, [p for _, p in rows])
        mine = Message.exercise_id == exercise.id
        total = session.scalar(select(func.count()).select_from(Message).where(mine)) or 0
        ahead = Message.state.in_((WAITING, SENDING))
        last = session.scalar(select(func.max(Message.id)).where(mine, ahead))
        waiting = session.scalar(select(func.count()).select_from(Message).where(mine, ahead)) or 0
        before = (
            session.scalar(
                select(func.count()).select_from(Message).where(ahead, Message.id <= last)
            )
            or 0
            if last is not None
            else 0
        )
        return Listing(
            tuple(
                _row(m, p, called[p.id], exercise.timezone or clock.DEFAULT_ZONE) for m, p in rows
            ),
            where,
            total,
            waiting,
            -(-before // A_MINUTE),
        )
    finally:
        session.close()


def troubled(public_id: str) -> int:
    """How many of the exercise's emails were not sent or may not have been,
    for Home's line."""
    session = db.new_session()
    try:
        return (
            session.scalar(
                select(func.count())
                .select_from(Message)
                .join(Exercise, Exercise.id == Message.exercise_id)
                .where(Exercise.public_id == public_id, Message.state.in_(AGAIN))
            )
            or 0
        )
    finally:
        session.close()
