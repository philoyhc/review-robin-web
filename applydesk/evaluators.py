"""Which dossiers an evaluator may open, and at which gates (segment AD5;
rulings 9, 27, 79).

An evaluator opens a dossier they are paired with at a gate whose window is
open: from the gate's send until its results are in (author, 2026-12-09).
The pairs are the gate's as the pages read them (``stages.assignments``:
stored once reconciled, filled until then), matched by email against the
signed-in identity's UPN, mail and email, casefolded, as Review Robin
matches its reviewers. The `/me` dossier page, its photo route and the
`/me` exercise page all ask here, so they cannot disagree. Operators open
every dossier; that check is the route's (`gate.operates`).
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from sqlalchemy import select

from applydesk import audit, db, participant, people, rr_store, sample_data, stages
from applydesk.models import Dossier, Exercise, Person
from cordware.identity import Identity

#: A gate's states in which its evaluators read their dossiers: sent, and
#: not yet concluded (author, 2026-12-09). *Results in* closes it.
OPEN_STATES = frozenset({"sent", "opened", "closed", "detached"})


@dataclass(frozen=True)
class Reviewing:
    """One gate in its window, and the dossiers the evaluator is paired
    with there, in the gate's order."""

    gate: stages.Gate
    dossiers: tuple[stages.Dossier, ...]


def addresses(identity: Identity | None) -> frozenset[str]:
    """The identity's addresses a pair may name: its UPN, mail and email,
    casefolded; none for a signed-out request or an identity without one."""
    if identity is None:
        return frozenset()
    found = (people.email_key(a) for a in (identity.upn, identity.mail, identity.email))
    return frozenset(a for a in found if a)


def reviewing(exercise: sample_data.Exercise, identity: Identity | None) -> tuple[Reviewing, ...]:
    """Each of the exercise's gates in its window where the identity is
    paired, with the dossiers it may open there; () for none."""
    return _paired(exercise, identity, OPEN_STATES)


#: A gate's state once its window has closed: its results are in.
PAST_STATES = frozenset({"results_in"})


def _paired(
    exercise: sample_data.Exercise, identity: Identity | None, states: frozenset[str]
) -> tuple[Reviewing, ...]:
    """Each gate in one of ``states`` where the identity is paired, with
    its dossiers; () for none."""
    mine = addresses(identity)
    if exercise.closed_at is not None:
        # Closed: its unfinished gates end for their evaluators; what an
        # outcome released to them stays (segment AD3, R8; ruling 41).
        states -= OPEN_STATES
    if not mine or not states:
        return ()
    out: list[Reviewing] = []
    for column in stages.plan_of(exercise.public_id).columns:
        if not isinstance(column, stages.Gate):
            continue
        if rr_store.kept(exercise.public_id, column.key).state not in states:
            continue
        rows, _ = stages.assignments(exercise.public_id, column)
        seen: dict[str, stages.Dossier] = {}
        for pair in stages.pairs_of(rows):
            dossier = pair.of.dossier
            if not dossier.public_id:
                continue
            if pair.email and pair.email.strip().casefold() in mine:
                seen.setdefault(dossier.public_id, dossier)
        if seen:
            out.append(Reviewing(column, tuple(seen.values())))
    return tuple(out)


def gates_for(
    exercise: sample_data.Exercise, identity: Identity | None, dossier_id: str
) -> tuple[str, ...]:
    """The keys of the gates in their window where the identity is paired
    with the dossier (its Dossier ID); () when none admits it."""
    return tuple(
        r.gate.key
        for r in reviewing(exercise, identity)
        if any(d.public_id == dossier_id for d in r.dossiers)
    )


def past_gates_for(
    exercise: sample_data.Exercise, identity: Identity | None, dossier_id: str
) -> tuple[str, ...]:
    """The keys of the gates whose results are in where the identity was
    paired with the dossier: an outcome's evaluator view may open it to
    them again (segment AD2V, ruling 79)."""
    return tuple(
        r.gate.key
        for r in _paired(exercise, identity, PAST_STATES)
        if any(d.public_id == dossier_id for d in r.dossiers)
    )


def reopened(exercise: sample_data.Exercise, identity: Identity | None) -> tuple[Reviewing, ...]:
    """Each gate whose results are in where the identity was paired and a
    released outcome's evaluator view opens their dossiers to them again,
    read-only (segment AD2V, ruling 79), with those dossiers; () for none.
    What `access` admits to a past evaluator, listed, so the User Lobby
    and the exercise page find what the dossier page opens (Codex on
    cordware#247)."""
    return listed(exercise, identity)[1]


def listed(
    exercise: sample_data.Exercise, identity: Identity | None
) -> tuple[tuple[Reviewing, ...], tuple[Reviewing, ...]]:
    """`reviewing` and `reopened` in one pass over the gates' pairs: the
    gates in their window, and the past ones an outcome reopens."""
    from applydesk import visibility, visibility_grid

    both = _paired(exercise, identity, OPEN_STATES | PAST_STATES)
    if not both:
        return (), ()
    now = tuple(
        r for r in both if rr_store.kept(exercise.public_id, r.gate.key).state in OPEN_STATES
    )
    past = tuple(r for r in both if r not in now)
    if not past:
        return now, ()
    views = visibility.of(exercise.public_id)
    if not views.saved or not visibility_grid.opened_again(
        views, exercise.public_id, (r.gate.key for r in past)
    ):
        return now, ()
    # What `opened_again` asks of a gate, asked once: an outcome released
    # to evaluators comes after it.
    released = visibility_grid.released_to(exercise.public_id, visibility.EVALUATORS)
    latest = released[-1][1] if released else -1
    return now, tuple(
        r for r in past if 0 <= visibility_grid.gate_at(exercise.public_id, r.gate.key) < latest
    )


@dataclass(frozen=True)
class Access:
    """Why a viewer opens a dossier: an operator (neither), the gates in
    their window that admit an evaluator (segment AD5), and the gates
    whose results are in where an outcome released to evaluators opens it
    to them again (segment AD2V, ruling 79)."""

    gates: tuple[str, ...] = ()
    past: tuple[str, ...] = ()


def access(
    exercise: sample_data.Exercise, identity: Identity | None, dossier_id: str
) -> Access | None:
    """An evaluator's access to a dossier, None for none: paired with it at
    a gate in its window, or a past evaluator of it whom a released
    outcome's evaluator view opens it to again (only once the exercise's
    views are saved, and only where the view names something)."""
    from applydesk import visibility, visibility_grid

    gates = gates_for(exercise, identity, dossier_id)
    past = past_gates_for(exercise, identity, dossier_id)
    if past:
        views = visibility.of(exercise.public_id)
        if not (views.saved and visibility_grid.opened_again(views, exercise.public_id, past)):
            past = ()
    if not gates and not past:
        return None
    return Access(gates, past)


@dataclass(frozen=True)
class Count:
    """An exercise's dossiers for the User Lobby: how many, and whether
    any is reviewed now (else they are reopened, read-only)."""

    n: int
    now: bool


def counts(live: Iterable[sample_data.Exercise], identity: Identity | None) -> dict[str, Count]:
    """For the User Lobby (segment AD5): each exercise on `/me` where the
    identity reviews dossiers now, or reads them again as a past evaluator
    (`reopened`), with how many distinct dossiers (one paired at several
    gates counts once) and whether any is reviewed now."""
    live = tuple(live)
    if not addresses(identity):
        return {}
    archived = participant.archived_ids(e.public_id for e in live)
    out: dict[str, Count] = {}
    for e in live:
        if not participant.on_me(e, archived):
            continue
        now, again = listed(e, identity)
        found = now + again
        if found:
            seen = {d.public_id for r in found for d in r.dossiers}
            out[e.public_id] = Count(len(seen), bool(now))
    return out


def record_view(
    person_id: int | None,
    identity: Identity | None,
    exercise_id: str,
    dossier_id: str,
    gates: tuple[str, ...],
) -> None:
    """An evaluator's view of a dossier, audited as ``dossier.viewed`` in
    a session of its own (segment AD5): the dossier, the gates admitting
    it, and the address the pairing matched, so a row names its reader
    even with no person bound. Committed."""
    session = db.new_session()
    try:
        exercise = session.scalar(select(Exercise).where(Exercise.public_id == exercise_id))
        row = (
            session.scalar(
                select(Dossier).where(
                    Dossier.exercise_id == exercise.id, Dossier.public_id == dossier_id
                )
            )
            if exercise is not None
            else None
        )
        audit.write_event(
            session,
            event_type="dossier.viewed",
            actor=session.get(Person, person_id) if person_id is not None else None,
            exercise=exercise,
            refs={"dossier_id": row.id} if row is not None else None,
            context={
                "dossier": dossier_id,
                "gates": ", ".join(gates),
                "by": ", ".join(sorted(addresses(identity))),
            },
        )
        session.commit()
    finally:
        session.close()
