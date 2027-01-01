"""The emails to a gate's evaluators (segment AD7B, rung 5): *Invite
evaluators* and *Remind those not done* on its Review Robin card. Review
Robin sends none.

Each is queued when an operator presses it. An invitation goes once to each
person paired, for each session the gate has; someone paired since is invited
by pressing again. A reminder goes each time it is pressed, except to someone
whose last still waits. Flushes, never commits.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import ColumnElement, select
from sqlalchemy.orm import Session

from applydesk import (
    audit,
    clock,
    email_store,
    exercise_lock,
    messages,
    rr_store,
    standing,
    workflow,
)
from applydesk.models import Exercise, Gate, GateProgress, Message, Person

INVITE, REMIND = workflow.INVITE, workflow.REMIND
KINDS = (INVITE, REMIND)


class Refused(Exception):
    """An email that is not sent, said to the operator."""


@dataclass(frozen=True)
class Draft:
    """One press as the card shows it first: whom it goes to, and the first
    one's email. ``mark`` is what had been sent, which the press names."""

    names: tuple[str, ...]
    subject: str
    body: str
    mark: int


@dataclass(frozen=True)
class _To:
    person: Person
    name: str
    pairs: int
    done: int


def _gate(session: Session, exercise: Exercise, key: str) -> Gate | None:
    return session.scalar(
        select(Gate).where(
            Gate.exercise_id == exercise.id, Gate.key == key, Gate.retired_at.is_(None)
        )
    )


def _paired(session: Session, gate: Gate) -> list[_To]:
    """Each person paired at the gate, and how many they have done as last
    pulled."""
    held = rr_store.held_pairs(session, gate.id)
    done = {
        p.person_id: p.done
        for p in session.scalars(select(GateProgress).where(GateProgress.gate_id == gate.id))
    }
    found = session.scalars(select(Person).where(Person.id.in_(held)).order_by(Person.id)).all()
    called = messages.names(session, session.get_one(Exercise, gate.exercise_id), found)
    return [_To(p, called[p.id], held[p.id], min(held[p.id], done.get(p.id, 0))) for p in found]


def _occasion(gate: Gate, kind: str) -> str:
    return f"{kind}:{gate.id}:{gate.rr_round}:"


def _kept(gate: Gate, kind: str) -> ColumnElement[bool]:
    """The gate's emails of a kind for its current session."""
    return Message.occasion.startswith(_occasion(gate, kind), autoescape=True)


def _whom(session: Session, gate: Gate, kind: str) -> list[_To]:
    """Who is emailed now; `Refused` where nobody is."""
    if gate.rr_state not in (("sent", "opened") if kind == INVITE else ("opened",)):
        raise Refused(
            "Not sent: the gate has no session in Review Robin to work in now."
            if kind == INVITE
            else "Not sent: the gate's session is not open."
        )
    paired = _paired(session, gate)
    left = paired if kind == INVITE else [t for t in paired if t.done < t.pairs]
    # One canceled was never told: unpaired for a time, say.
    mine = select(Message.person_id).where(_kept(gate, kind), Message.state != messages.CANCELED)
    if kind == REMIND:
        mine = mine.where(Message.state.in_((messages.WAITING, messages.SENDING)))
    had = set(session.scalars(mine))
    to = [t for t in left if t.person.id not in had]
    if to:
        return to
    if not left:
        raise Refused("Not sent: everyone is done." if paired else "Not sent: nobody is paired.")
    raise Refused(
        "Everyone paired has been invited. Messages says how each email went."
        if kind == INVITE
        else "Everyone not done has a reminder waiting to go."
    )


def _mark(session: Session, gate: Gate, kind: str) -> int:
    last = select(Message.id).where(_kept(gate, kind)).order_by(Message.id.desc()).limit(1)
    return session.scalar(last) or 0


def template(session: Session, public_id: str, kind: str, key: str) -> tuple[str, str]:
    """The email's subject and body as its Emails card keeps them, else its
    default."""
    pair = (workflow.gate_item(kind, key), workflow.EVALUATORS)
    kept = email_store.templates(session, public_id).get(pair)
    return (kept.subject, kept.body) if kept is not None else workflow.DEFAULT_TEMPLATES[kind]


def _values(
    exercise: Exercise, gate: Gate, number: int, to: _To, review_robin: str
) -> dict[str, str]:
    return {
        "evaluator_name": to.name,
        "exercise_name": exercise.name or exercise.public_id,
        "gate_name": gate.label or f"Gate {number}",
        **workflow.reviews(to.pairs, to.done),
        "review_robin_url": review_robin,
        "help_contact": (exercise.help_contact or "").strip(),
    }


def draft(
    session: Session, public_id: str, key: str, number: int, kind: str, review_robin: str
) -> Draft:
    """What pressing the button would send. Changes nothing."""
    exercise = session.scalar(select(Exercise).where(Exercise.public_id == public_id))
    gate = _gate(session, exercise, key) if exercise is not None else None
    if exercise is None or gate is None:
        raise Refused("That gate is no longer on record.")
    if (no := standing.read_only(exercise)) is not None:
        raise Refused(no.message)
    to = _whom(session, gate, kind)
    subject, body = template(session, public_id, kind, key)
    values = _values(exercise, gate, number, to[0], review_robin)
    return Draft(
        tuple(t.name for t in to),
        workflow.fill(subject, values),
        workflow.fill(body, values, default=body == workflow.DEFAULT_TEMPLATES[kind][1]),
        _mark(session, gate, kind),
    )


def send(
    session: Session, public_id: str, key: str, kind: str, mark: int, actor: Person | None
) -> int:
    """Queue it to everyone it concerns now; how many. Refused where another
    press came after the one shown (``mark``)."""
    exercise = exercise_lock.take(session, public_id)
    if exercise is None:
        raise Refused("That exercise is no longer on record.")
    if (no := standing.read_only(exercise)) is not None:
        raise Refused(no.message)
    gate = _gate(session, exercise, key)
    if gate is None:
        raise Refused("That gate is no longer on record.")
    if _mark(session, gate, kind) != mark:
        raise Refused("Not sent: someone else has just sent these. Reload to see it.")
    to, now = _whom(session, gate, kind), datetime.now(UTC)
    for t in to:
        again = "" if kind == INVITE else f":{mark}"
        row = Message(
            exercise_id=exercise.id,
            person_id=t.person.id,
            kind=kind,
            item=workflow.gate_item(kind, key),
            audience=workflow.EVALUATORS,
            occasion=f"{_occasion(gate, kind)}{t.person.id}{again}",
            queued_at=now,
            due_at=now,
        )
        if not messages.queue(session, row):  # an invitation canceled before
            messages.put_back(session, row.occasion)
    audit.write_event(
        session,
        event_type="gate.evaluators_emailed",
        actor=actor,
        exercise=exercise,
        payload=audit.counts(emails=len(to)),
        refs={"gate_id": gate.id},
        context={"gate": key, "kind": kind},
    )
    session.flush()
    return len(to)


def lines(session: Session, public_id: str, key: str) -> dict[str, str]:
    """The card's *Invited* and *Reminded*: how many, and when last; "" for
    none this session."""
    exercise = session.scalar(select(Exercise).where(Exercise.public_id == public_id))
    gate = _gate(session, exercise, key) if exercise is not None else None
    out: dict[str, str] = dict.fromkeys(KINDS, "")
    if exercise is None or gate is None:
        return out
    for kind in KINDS:
        rows = session.execute(
            select(Message.person_id, Message.queued_at).where(
                _kept(gate, kind), Message.state != messages.CANCELED
            )
        ).all()
        if not rows:
            continue
        last = max(at for _, at in rows)
        n = len({p for p, at in rows if kind == INVITE or at == last})
        when = clock.stamp(last, exercise.timezone or clock.DEFAULT_ZONE)
        out[kind] = f"{n} {'evaluator' if n == 1 else 'evaluators'}, last on {when}"
    return out


def values(
    session: Session, row: Message, number: Callable[[str], int], review_robin: str
) -> Mapping[str, str] | None:
    """What a queued one's tags say as it is written; None once it no longer
    applies: the session closed or was unlinked, or the person is no longer
    paired or is done."""
    exercise = session.get_one(Exercise, row.exercise_id)
    key = row.item.removeprefix(f"{row.kind}-")
    gate = _gate(session, exercise, key)
    if gate is None or not row.occasion.startswith(_occasion(gate, row.kind)):
        return None
    if gate.rr_state not in (("sent", "opened") if row.kind == INVITE else ("opened",)):
        return None
    to = next((t for t in _paired(session, gate) if t.person.id == row.person_id), None)
    if to is None or (row.kind == REMIND and to.done >= to.pairs):
        return None
    return _values(exercise, gate, number(key), to, review_robin)
