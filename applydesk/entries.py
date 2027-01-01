"""What an operator adds to an exercise's timeline from Messages (segment
AD7B, R8): with a coming day a milestone, without one an announcement on the
day it is posted. It is never edited: taken down, and posted again.

Those it is for see it on their exercise page, as things stand when they look;
the email, where asked for, goes to those it is for when it is posted.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from applydesk import (
    audit,
    changes,
    clock,
    db,
    email_store,
    messages,
    panels_store,
    sample_data,
    standing,
    timeline,
    workflow,
)
from applydesk.models import Application, Exercise, Message, Person, TimelineEntry

EVERYONE, SUBMITTED = "everyone", "submitted"
#: Whom an entry is for, as the form offers it.
AUDIENCES: dict[str, str] = {
    EVERYONE: "Everyone applying, invited or named",
    SUBMITTED: "Only those who have submitted",
}
#: The kind of its email, and its template on Emails.
KIND = "timeline"
TITLE_MAX, TEXT_MAX = 200, 2000
_ID_MAX = 2**31 - 1


class Refused(Exception):
    """An entry not posted, said to the operator beside what they typed."""


@dataclass(frozen=True)
class Draft:
    """The form as sent, kept in it when refused."""

    title: str = ""
    text: str = ""
    day: str = ""
    audience: str = EVERYONE
    email: bool = False


@dataclass(frozen=True)
class Posted:
    """One entry as Messages lists it."""

    id: int
    title: str
    text: str
    day: str  # "" for an announcement
    posted: str
    audience: str
    emailed: int
    waiting: int  # its emails not gone yet
    down: str  # when and by whom it was taken down; "" while it is up


@dataclass(frozen=True)
class Card:
    """Messages' two cards. ``mark`` is the last entry they list, which a
    post names; ``reaches``, how many each audience is now."""

    posted: tuple[Posted, ...]
    mark: int
    reaches: dict[str, int]


def _day(at: date) -> str:
    return f"{clock.short(at)} {at.year}"


def _zone(exercise: Exercise) -> str:
    return exercise.timezone or clock.DEFAULT_ZONE


def reached(session: Session, exercise: Exercise, audience: str) -> set[int]:
    """Whom an entry is for now: those with an application submitted, or
    also those with a draft and those invited or named, but not one who has
    only withdrawn."""
    held = select(Application.person_id).where(Application.exercise_id == exercise.id)
    if audience == SUBMITTED:
        return set(session.scalars(held.where(Application.state == "submitted")))
    live = held.where(Application.state.in_(("submitted", "draft")))
    return set(session.scalars(live)) | changes.named(session, exercise)


def _last(session: Session, exercise: Exercise) -> int:
    return (
        session.scalar(
            select(func.max(TimelineEntry.id)).where(TimelineEntry.exercise_id == exercise.id)
        )
        or 0
    )


def _open(session: Session, public_id: str) -> Exercise:
    """The exercise, locked; refused where archived. A closed one takes
    both: there may be more to say after it."""
    exercise = panels_store.lock(session, public_id)
    if exercise.archived_at is not None:
        raise email_store.Refused(standing.ARCHIVED.message, key=standing.ARCHIVED.key)
    return exercise


def _checked(exercise: Exercise, sent: Draft) -> tuple[str, str, date | None]:
    title = " ".join(sent.title.split())
    text = sent.text.replace("\r\n", "\n").strip()
    if not title or not text:
        raise Refused("Not posted: give it a title and a text.")
    if len(title) > TITLE_MAX or len(text) > TEXT_MAX:
        raise Refused(
            f"Not posted: a title is at most {TITLE_MAX} characters, and a text {TEXT_MAX}."
        )
    if sent.audience not in AUDIENCES:
        raise Refused("Not posted: choose who sees it.")
    if not sent.day.strip():
        return title, text, None
    try:
        day = date.fromisoformat(sent.day.strip())
    except ValueError:
        raise Refused("Not posted: the date is not a date.") from None
    if day < clock.today(_zone(exercise), sample=sample_data.is_sample(exercise.public_id)):
        raise Refused("Not posted: the date has passed. Leave it empty for an announcement.")
    return title, text, day


def post(
    session: Session, public_id: str, sent: Draft, mark: str, actor: Person | None
) -> TimelineEntry:
    """*Post*, from a page whose list ended at ``mark``, so one pressed twice
    posts once. Flushes."""
    exercise = _open(session, public_id)
    title, text, day = _checked(exercise, sent)
    if mark != str(_last(session, exercise)):
        raise Refused(
            "Not posted: something was posted since this page opened."
            " Look at Posted below, then post this if it is still needed."
        )
    entry = TimelineEntry(
        exercise_id=exercise.id,
        title=title,
        text=text,
        on_day=day,
        audience=sent.audience,
        posted_at=clock.moment(_zone(exercise), sample=sample_data.is_sample(public_id)),
        posted_by_id=actor.id if actor is not None else None,
        emailed=0,
    )
    session.add(entry)
    session.flush()
    if sent.email:
        entry.emailed = sum(
            messages.queue(
                session,
                Message(
                    exercise_id=exercise.id,
                    person_id=person_id,
                    kind=KIND,
                    item=str(entry.id),
                    audience=workflow.APPLICANTS,
                    occasion=f"timeline:{entry.id}:{person_id}",
                ),
            )
            for person_id in sorted(reached(session, exercise, sent.audience))
        )
    audit.write_event(
        session,
        event_type="exercise.timeline_posted",
        actor=actor,
        exercise=exercise,
        payload=audit.counts(emails=entry.emailed),
        refs={"timeline_entry_id": entry.id},
        context={"audience": entry.audience, "on_day": day.isoformat() if day else ""},
    )
    session.flush()
    return entry


def take_down(session: Session, public_id: str, entry_id: int, actor: Person | None) -> bool:
    """*Take down*: it leaves the timeline, and its emails not gone yet are
    canceled. False where it was down already. Flushes."""
    exercise = _open(session, public_id)
    if entry_id > _ID_MAX:  # which Postgres will not compare
        return False
    entry = session.scalar(
        select(TimelineEntry).where(
            TimelineEntry.id == entry_id,
            TimelineEntry.exercise_id == exercise.id,
            TimelineEntry.taken_down_at.is_(None),
        )
    )
    if entry is None:
        return False
    entry.taken_down_at = clock.moment(_zone(exercise), sample=sample_data.is_sample(public_id))
    entry.taken_down_by_id = actor.id if actor is not None else None
    messages.stop(session, "taken_down", Message.kind == KIND, Message.item == str(entry.id))
    audit.write_event(
        session,
        event_type="exercise.timeline_taken_down",
        actor=actor,
        exercise=exercise,
        refs={"timeline_entry_id": entry.id},
    )
    session.flush()
    return True


def values(session: Session, row: Message) -> dict[str, str] | str:
    """What its email's own tags say; where it is not to go, its key in
    `messages.WHY`."""
    entry = session.get(TimelineEntry, int(row.item))
    if entry is None or entry.taken_down_at is not None:
        return "taken_down"
    exercise = session.get_one(Exercise, row.exercise_id)
    if row.person_id not in reached(session, exercise, entry.audience):
        return "unconcerned"
    return {
        "title": entry.title,
        "text": entry.text,
        "date": _day(entry.on_day) if entry.on_day is not None else "",
    }


def _up(session: Session, exercise: Exercise) -> list[TimelineEntry]:
    return list(
        session.scalars(
            select(TimelineEntry)
            .where(TimelineEntry.exercise_id == exercise.id, TimelineEntry.taken_down_at.is_(None))
            .order_by(TimelineEntry.id)
        )
    )


def _placed(exercise: Exercise, entry: TimelineEntry, whom: bool) -> timeline.Added:
    day = entry.on_day
    what = "Milestone" if day else "Announcement"
    if day is None:
        day = clock.wall(_zone(exercise), at=clock.aware(entry.posted_at)).date()
    kicker = f"{what} · {_day(day)}"
    if whom and entry.audience == SUBMITTED:
        kicker += " · only those who have submitted"
    return timeline.Added(day, timeline.Item(what.lower(), kicker, entry.text, entry.title))


def on_timeline(public_id: str, person_id: int | None = None) -> tuple[timeline.Added, ...]:
    """What the timeline carries: on Home every entry, each saying where only
    some see it; for a person, those for them."""
    session = db.new_session()
    try:
        exercise = session.scalar(select(Exercise).where(Exercise.public_id == public_id))
        if exercise is None or not (found := _up(session, exercise)):
            return ()
        if person_id is None:
            return tuple(_placed(exercise, e, True) for e in found)
        mine = {a for a in AUDIENCES if person_id in reached(session, exercise, a)}
        return tuple(_placed(exercise, e, False) for e in found if e.audience in mine)
    finally:
        session.close()


def card(public_id: str) -> Card:
    """Messages' form and its list, newest first."""
    session = db.new_session()
    try:
        exercise = session.scalar(select(Exercise).where(Exercise.public_id == public_id))
        if exercise is None:
            return Card((), 0, dict.fromkeys(AUDIENCES, 0))
        zone = _zone(exercise)
        rows = session.scalars(
            select(TimelineEntry)
            .where(TimelineEntry.exercise_id == exercise.id)
            .order_by(TimelineEntry.id.desc())
        ).all()
        waiting: dict[str, int] = {
            item: n
            for item, n in session.execute(
                select(Message.item, func.count())
                .where(
                    Message.exercise_id == exercise.id,
                    Message.kind == KIND,
                    Message.state == messages.WAITING,
                )
                .group_by(Message.item)
            ).all()
        }

        def by(person_id: int | None) -> str:
            who = session.get(Person, person_id) if person_id is not None else None
            return f" by {who.label}" if who is not None else ""

        return Card(
            tuple(
                Posted(
                    e.id,
                    e.title,
                    e.text,
                    _day(e.on_day) if e.on_day is not None else "",
                    clock.stamp(e.posted_at, zone) + by(e.posted_by_id),
                    AUDIENCES[e.audience],
                    e.emailed,
                    waiting.get(str(e.id), 0),
                    clock.stamp(e.taken_down_at, zone) + by(e.taken_down_by_id)
                    if e.taken_down_at is not None
                    else "",
                )
                for e in rows
            ),
            max((e.id for e in rows), default=0),
            {a: len(reached(session, exercise, a)) for a in AUDIENCES},
        )
    finally:
        session.close()
