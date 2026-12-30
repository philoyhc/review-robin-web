"""A gate's pairs, kept (segment AD2P; AD-47, rulings 27, 34 and 82).

The fill (`stages.fill`) proposes a dossier's evaluators once;
`reconcile` keeps what still stands and refills only the dossiers a change
touches:

- a dossier approved (ruling 34) or edited by hand is never changed; when a
  change makes its pairs wrong, `gate_dossier.flagged` says why;
- any other dossier keeps pairs that are still offered by their source,
  never its own candidate, and not short; it is refilled otherwise, with
  the load counted from every pair kept, so the work spreads as the first
  fill spread it;
- a dossier no longer entered loses its pairs, unless approved or edited,
  when it is flagged and kept (author, 2026-12-02);
- an *Assigned by the operator* gate fills nothing;
- a gate whose Review Robin session has opened is never reconciled
  (rulings 29, 82), except by the seed, which records its pairs once.

Everything it reads about the exercise it reads through the caller's
session, so a write reconciles what it has not yet committed. Run twice, it
changes nothing.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from applydesk import (
    applications,
    audit,
    panels_store,
    people,
    process_store,
    sample_data,
    stages,
    workflow,
)
from applydesk import standing as exercise_standing
from applydesk.models import (
    Candidate,
    Dossier,
    Exercise,
    Gate,
    GateDossier,
    GateEntry,
    Pair,
    Person,
    RosterEntry,
)


@dataclass(frozen=True)
class _Entered:
    """A dossier entered at a gate: its row, its key on the pages, the
    candidate's address (never their own evaluator) and its application
    (a nominated source reads it); for a Create dossiers one, the submitted
    application a later Form took for it (segment AD4F), else None."""

    id: int
    key: str
    email: str
    application: sample_data.Application | None


@dataclass(frozen=True)
class Counts:
    """What a reconcile changed: pairs added and removed, dossiers
    flagged and flags cleared, across every gate it reached."""

    added: int = 0
    removed: int = 0
    flagged: int = 0
    cleared: int = 0

    def __add__(self, other: Counts) -> Counts:
        return Counts(
            self.added + other.added,
            self.removed + other.removed,
            self.flagged + other.flagged,
            self.cleared + other.cleared,
        )

    @property
    def changed(self) -> bool:
        return bool(self.added or self.removed or self.flagged or self.cleared)


def _entered(session: Session, exercise: Exercise, gate_id: int) -> list[_Entered]:
    """The gate's entered dossiers in Dossiers' order: applications as they
    came in, then Create dossiers' by when their candidate was added."""
    entered = set(
        session.scalars(
            select(GateEntry.dossier_id).where(
                GateEntry.gate_id == gate_id, GateEntry.entered.is_(True)
            )
        )
    )
    out: list[_Entered] = []
    ids = {
        public_id: dossier_id
        for public_id, dossier_id in session.execute(
            select(Dossier.public_id, Dossier.id).where(
                Dossier.exercise_id == exercise.id, Dossier.retired_at.is_(None)
            )
        )
    }
    apps = applications.in_session(session, exercise.id)
    later = {a.for_dossier: a for a in apps if a.for_dossier and a.state == "Submitted"}
    for app in apps:
        dossier_id = ids.get(app.dossier_id) if app.dossier_id else None
        # Withdrawn or back in draft, it is no longer at the gate (ruling 82).
        if dossier_id in entered and app.state == "Submitted":
            out.append(_Entered(dossier_id, app.public_id, app.email, app))
    for dossier_id, public_id, email in session.execute(
        select(Dossier.id, Dossier.public_id, Person.email)
        .join(Candidate, Candidate.id == Dossier.candidate_id)
        .join(Person, Person.id == Candidate.person_id)
        .where(Dossier.exercise_id == exercise.id, Dossier.retired_at.is_(None))
        .order_by(Candidate.added_at, Candidate.id)
    ):
        if dossier_id in entered:
            out.append(_Entered(dossier_id, public_id, email or "", later.get(public_id)))
    return out


def _offers(
    public_id: str,
    sources: tuple[stages.Source, ...],
    panels: dict[str, sample_data.Pool],
    d: _Entered,
) -> tuple[tuple[str, ...], ...]:
    """Who each source can give the dossier, by address: a panel its
    members, a nominated source whom its candidate named (`fill`'s input)."""
    return tuple(
        (sample_data.nominees(public_id, d.application, s.ref) if d.application else ())
        if s.kind == "nominated"
        else tuple(e for _, e in panels.get(s.ref, {"name": "", "members": []})["members"])
        for s in sources
    )


def _why_wrong(
    sources: tuple[stages.Source, ...],
    total: stages.Total,
    offers: tuple[tuple[str, ...], ...],
    candidate: str,
    held: list[tuple[str, int]],
    load: dict[str, int] | None = None,
) -> str:
    """Why a dossier's pairs no longer stand, "" while they do: each held
    as (email, the rank of the source row that gave it, -1 for a row the
    gate no longer has). An evaluator its source no longer offers, its own
    candidate, over a source's or the Total's max, or a short source or
    Total, as `fill` counts them. Sources are told apart by their row, so a
    panel named on two rows counts each row's own (Codex on #4354).
    ``load`` is every other kept pair's, which a refill would see."""
    own = candidate.casefold()
    offered = [{e.casefold() for e in offer} for offer in offers]
    for email, rank in held:
        if email.casefold() == own:
            return "Its candidate is one of its evaluators"
        if not 0 <= rank < len(sources) or email.casefold() not in offered[rank]:
            return f"{email} is no longer offered by its source"
    # Over a maximum the gate has since lowered (Codex on #4354).
    for rank, s in enumerate(sources):
        if sum(1 for _, r in held if r == rank) > s.max:
            return "Over a source's maximum"
    if len(held) > total.max:
        return "Over the Total's maximum"
    # Short counts only where a refill could do better (Codex on #4354): a
    # fresh fill of the same offers, under the load a refill would see,
    # gives more evaluators or leaves fewer sources short. Asked of `fill`
    # itself, whose room-keeping and load-ordering decide it.
    trial = stages.fill(
        sources, total, offers, candidate=candidate, load=dict(load) if load else None
    )
    # The sources short now, counted as `fill` counts them: a source's
    # floor from whom it can still give, those a higher source took left
    # out (two *All* panels sharing a member).
    unmet = 0
    seen = {own}
    for rank, s in enumerate(sources):
        mine = {e.casefold() for e, r in held if r == rank}
        available = offered[rank] - seen
        floor = min(s.min, len(available)) if s.all_members else s.min
        if len(mine) < floor:
            unmet += 1
        seen |= mine
    if len(trial.evaluators) > len(held) or len(trial.unmet) < unmet:
        return "Short of a source's minimum" if unmet else "Short of the Total's minimum"
    return ""


def _person_ids(session: Session, exercise: Exercise, emails: set[str]) -> dict[str, int]:
    """Each evaluator's person (Codex on #4354): a member of the exercise's
    Panels table keeps the person their roster row names; anyone else is
    known by address alone, so the pending person `people.pending` keeps for
    it. A bound person's address is only a snapshot and is never matched."""
    roster = {
        key: person_id
        for person_id, email in session.execute(
            select(Person.id, Person.email)
            .join(RosterEntry, RosterEntry.person_id == Person.id)
            .where(RosterEntry.exercise_id == exercise.id, RosterEntry.retired_at.is_(None))
        )
        if (key := people.email_key(email)) is not None
    }
    out: dict[str, int] = {}
    for email in emails:
        key = people.email_key(email)
        if key is None:
            continue
        found = roster.get(key)
        out[email.casefold()] = (
            found if found is not None else people.pending(session, email, None).id
        )
    return out


def _pools(session: Session, exercise: Exercise) -> dict[str, sample_data.Pool]:
    """The exercise's panels as a gate picks from them, read in ``session``
    (Panels' save reconciles what it has not yet committed; Codex on #4354);
    a sample's own while Panels has never saved it."""
    state = panels_store.load(session, exercise.public_id)
    panels = (
        state.panels
        if state is not None
        else tuple(p for p in sample_data.PANELS if p.exercise_id == exercise.public_id)
    )
    return {
        p.key: {"name": p.name, "members": [(m.name, m.email) for m in p.members]} for p in panels
    }


def _kept_load(stored: dict[int, list[str]], still: set[int], fixed: set[int]) -> Counter[str]:
    """Each evaluator's count of the pairs that may stay: an entered
    dossier's, and a departed one a hand decided, which keeps its pairs
    (Codex on #4354); a departed one no hand decided lets them go."""
    return Counter(
        e.casefold() for d, emails in stored.items() if d in still or d in fixed for e in emails
    )


def _gate(
    session: Session,
    exercise: Exercise,
    gate: stages.Gate,
    row: Gate,
    now: datetime,
) -> Counts:
    panels = _pools(session, exercise)
    sources, total = stages.sources_of(exercise.public_id, gate, panels)
    entered = _entered(session, exercise, row.id)
    standing = {
        g.dossier_id: g
        for g in session.scalars(select(GateDossier).where(GateDossier.gate_id == row.id))
    }
    stored: dict[int, list[Pair]] = {}
    for p in session.scalars(
        select(Pair).where(Pair.gate_id == row.id).order_by(Pair.dossier_id, Pair.position)
    ):
        stored.setdefault(p.dossier_id, []).append(p)
    emails = {
        pid: email
        for pid, email in session.execute(
            select(Person.id, Person.email).where(
                Person.id.in_({p.person_id for ps in stored.values() for p in ps})
            )
        )
    }

    def held(pairs: list[Pair]) -> list[tuple[str, int]]:
        """Each pair as (email, its source row's rank), -1 where the gate no
        longer has that row as it was: its kind or ref changed."""

        def rank(p: Pair) -> int:
            r = p.source_rank
            fits = 0 <= r < len(sources) and (sources[r].kind, sources[r].ref) == (
                p.source_kind,
                p.source_ref,
            )
            return r if fits else -1

        return [(emails.get(p.person_id) or "", rank(p)) for p in pairs]

    def fixed(dossier_id: int) -> bool:
        g = standing.get(dossier_id)
        return g is not None and (g.approved_at is not None or g.edited_at is not None)

    def flag(dossier_id: int, why: str) -> tuple[int, int]:
        """(flagged, cleared): a flag raised or changed, or one cleared, each
        a change the gate's revision and the audit count (Codex on #4354)."""
        g = standing.get(dossier_id)
        if g is None or g.flagged == why:
            return 0, 0
        g.flagged = why
        return (1, 0) if why else (0, 1)

    added = removed = flagged = cleared = 0
    filling = gate.mode != "assigned" and bool(sources)
    still = {d.id for d in entered}

    def mine(dossier_id: int) -> Counter[str]:
        return Counter(
            (emails.get(p.person_id) or "").casefold() for p in stored.get(dossier_id, [])
        )

    # The load: every pair that may stay, less each refilled one below.
    load = _kept_load(
        {d: [(emails.get(p.person_id) or "") for p in ps] for d, ps in stored.items()},
        still,
        {d for d in stored if fixed(d)},
    )
    plan: list[tuple[_Entered, tuple[tuple[str, ...], ...]]] = []
    for d in entered:
        offers = _offers(exercise.public_id, sources, panels, d)
        pairs = stored.get(d.id, [])
        own = mine(d.id)
        others = dict(load - own)  # the load a refill of this dossier sees
        why = _why_wrong(sources, total, offers, d.email, held(pairs), others)
        if fixed(d.id):
            raised, gone = flag(d.id, why)
            flagged, cleared = flagged + raised, cleared + gone
        elif filling and pairs and not why:
            pass  # untouched: it keeps its pairs
        else:
            for p in pairs:
                session.delete(p)
                removed += 1
            stored[d.id] = []
            load -= own
            if filling:
                plan.append((d, offers))
    # Those no longer entered: let go, or flagged when a hand decided them.
    # A hand decision with no pairs left counts too (Codex on #4354): every
    # dossier the gate holds a standing for, as well as every one with pairs.
    for dossier_id in sorted((set(stored) | set(standing)) - still):
        pairs = stored.get(dossier_id, [])
        if fixed(dossier_id):
            raised, gone = flag(dossier_id, "No longer entered at this gate")
            flagged, cleared = flagged + raised, cleared + gone
            continue
        for p in pairs:
            session.delete(p)
            removed += 1
    # The touched ones refilled, in Dossiers' order, as the first fill.
    counted = dict(load)
    made: list[tuple[_Entered, stages.Filling]] = [
        (d, stages.fill(sources, total, offers, candidate=d.email, load=counted))
        for d, offers in plan
    ]
    ids = _person_ids(session, exercise, {e for _, got in made for e, _ in got.evaluators})
    for d, got in made:
        for position, (email, rank) in enumerate(got.evaluators):
            source = sources[rank]
            session.add(
                Pair(
                    gate_id=row.id,
                    dossier_id=d.id,
                    person_id=ids[email.casefold()],
                    source_kind=source.kind,
                    source_ref=source.ref,
                    source_rank=rank,
                    position=position,
                    made_by="fill",
                    made_at=now,
                )
            )
            added += 1
    counts = Counts(added, removed, flagged, cleared)
    if counts.changed:
        # In SQL, as `cells.save` moves its revision (the cumulative read):
        # two writers reconciling the gate at once each move it, where a
        # read-modify-write would let the second overwrite the first.
        session.execute(
            update(Gate)
            .where(Gate.id == row.id)
            .values(pairs_revision=Gate.pairs_revision + 1)
            .execution_options(synchronize_session=False)
        )
        session.expire(row, ["pairs_revision"])
    return counts


def reconcile(
    session: Session,
    exercise: Exercise,
    actor: Person | None,
    *,
    seeding: bool = False,
    only: str | None = None,
) -> Counts:
    """Every live gate of the exercise's stored timeline reconciled (the
    module's rules); what changed, audited as one ``pair.reconciled`` (the
    seed's as ``pair.seeded``) when anything did. ``seeding`` reaches a gate
    whose session has opened too, which holds no pairs yet. Flushes."""
    stored = process_store.load(session, exercise.public_id)
    if stored is None:
        return Counts()
    rows = {
        g.key: g
        for g in session.scalars(
            select(Gate).where(Gate.exercise_id == exercise.id, Gate.retired_at.is_(None))
        )
    }
    now = datetime.now(UTC)
    total = Counts()
    for gate in (c for st in stored.stages for c in st.columns if isinstance(c, stages.Gate)):
        if only is not None and gate.key != only:
            continue  # the gate page's first save reconciles its own gate alone
        row = rows.get(gate.key)
        if row is None:
            continue
        opened = workflow.gate_opened(*workflow.gate_sent(exercise.public_id, gate.key))
        if opened and not (seeding and not _holds_pairs(session, row.id)):
            continue
        total += _gate(session, exercise, gate, row, now)
    if total.changed:
        session.flush()
        payload = audit.counts(
            added=total.added, removed=total.removed, flagged=total.flagged, cleared=total.cleared
        )
        if seeding:
            audit.write_event(
                session, event_type="pair.seeded", actor=actor, exercise=exercise, payload=payload
            )
        else:
            audit.write_event(
                session,
                event_type="pair.reconciled",
                actor=actor,
                exercise=exercise,
                payload=payload,
            )
    return total


def _holds_pairs(session: Session, gate_id: int) -> bool:
    return session.scalar(select(Pair.id).where(Pair.gate_id == gate_id).limit(1)) is not None


@dataclass(frozen=True)
class Stored:
    """A gate's stored pairs (segment AD2P) as its readers take them:
    ``pairs`` by Dossier ID, each (email, source kind, source ref, source
    rank) in order; the Dossier IDs approved there (ruling 34); each
    flagged one's reason (ruling 82); and the gate's revision, which the
    gate page's saves carry (rung 5)."""

    pairs: dict[str, list[tuple[str, str, str, int]]]
    approved: frozenset[str]
    flagged: dict[str, str]
    revision: int


def stored(public_id: str, gate_key: str) -> Stored | None:
    """A gate's stored pairs, read in a session of its own
    (`stages.assignments`, which no route hands a session); None for a gate
    never reconciled (its ``pairs_revision`` 0), which `assignments` still
    fills (rung 3)."""
    from applydesk import db  # a reader's own session

    session = db.new_session()
    try:
        gate = session.scalars(
            select(Gate)
            .join(Exercise, Exercise.id == Gate.exercise_id)
            .where(Exercise.public_id == public_id, Gate.key == gate_key)
        ).first()
        if gate is None or gate.pairs_revision == 0:
            return None
        out: dict[str, list[tuple[str, str, str, int]]] = {}
        for dossier_key, email, kind, ref, rank in session.execute(
            select(
                Dossier.public_id, Person.email, Pair.source_kind, Pair.source_ref, Pair.source_rank
            )
            .join(Dossier, Dossier.id == Pair.dossier_id)
            .join(Person, Person.id == Pair.person_id)
            .where(Pair.gate_id == gate.id)
            .order_by(Pair.dossier_id, Pair.position)
        ):
            out.setdefault(dossier_key, []).append((email or "", kind, ref, rank))
        approved: set[str] = set()
        flagged: dict[str, str] = {}
        for dossier_key, at, why in session.execute(
            select(Dossier.public_id, GateDossier.approved_at, GateDossier.flagged)
            .join(Dossier, Dossier.id == GateDossier.dossier_id)
            .where(GateDossier.gate_id == gate.id)
        ):
            if at is not None:
                approved.add(dossier_key)
            if why:
                flagged[dossier_key] = why
        return Stored(out, frozenset(approved), flagged, gate.pairs_revision)
    finally:
        session.close()


def revision(public_id: str, gate_key: str) -> int:
    """The gate's pairs revision, 0 for one never reconciled: what the gate
    page's saves carry (rung 5)."""
    kept = stored(public_id, gate_key)
    return kept.revision if kept is not None else 0


# --- The gate page's saves (rung 5) ----------------------------------------


class Refused(Exception):
    """A gate page's change refused, with why and a stable key."""

    def __init__(self, message: str, key: str) -> None:
        super().__init__(message)
        self.key = key


#: The gate page's operations: *+Pair*, *Remove*, *Approve* clicked on or
#: off (ruling 34; *Approve all* approves the dossiers it names, else every
#: one entered), and *Release*, which lets a dossier no longer entered give
#: up the pairs a hand decision kept (ruling 82).
OPS = ("add", "remove", "approve", "unapprove", "release")


def edit(
    session: Session,
    exercise_id: str,
    gate_key: str,
    revision: int,
    op: str,
    actor: Person | None,
    *,
    dossiers: tuple[str, ...] = (),
    evaluator: str = "",
) -> int:
    """One of the gate page's operations (rung 5), saved at once: ``op``
    over ``dossiers`` (their keys on the page), its evaluator by address
    for *+Pair* and *Remove*. Refused once the gate's session has opened,
    when the page's ``revision`` is not the gate's (another change won),
    and for a change the gate's rules forbid. A dossier acted on is hand
    decided from then on, its flag cleared (ruling 82). The gate's new
    revision; audited as ``pair.edited``. Under the exercise's lock,
    refused whole when it is archived or gone, as Dossiers' writes. Flushes."""
    if op not in OPS:
        raise Refused("That is not something the gate page does.", "bad_op")
    exercise = session.scalar(
        select(Exercise)
        .where(Exercise.public_id == exercise_id, Exercise.deleted_at.is_(None))
        .with_for_update()
    )
    if exercise is None:
        raise Refused("That exercise is no longer on record.", "gone")
    if (no := exercise_standing.read_only(exercise)) is not None:
        raise Refused(no.message, no.key)
    row = session.scalar(
        select(Gate)
        .where(Gate.exercise_id == exercise.id, Gate.key == gate_key, Gate.retired_at.is_(None))
        .with_for_update()
    )
    timeline = process_store.load(session, exercise.public_id)
    gate = next(
        (
            c
            for st in (timeline.stages if timeline is not None else ())
            for c in st.columns
            if isinstance(c, stages.Gate) and c.key == gate_key
        ),
        None,
    )
    if row is None or gate is None:
        raise Refused("That gate is no longer on record.", "gone")
    if workflow.gate_opened(*workflow.gate_sent(exercise.public_id, gate_key)):
        raise Refused("Its session has opened: its pairs are Review Robin's to change.", "opened")
    if revision != row.pairs_revision:
        raise Refused(
            "Not saved: the pairs have changed since the page opened. Reload to see them.",
            "stale",
        )
    if row.pairs_revision == 0:
        # Never reconciled, so the page showed the fill: stored first, so
        # the change is made to what the page showed; this gate alone, so
        # no other gate's open page goes stale.
        reconcile(session, exercise, actor, only=gate_key)
    if op == "release":
        return _release(session, exercise, row, dossiers, actor)
    if op in ("approve", "unapprove") and gate.mode != "suggested":
        raise Refused("Only a *Suggested, then approved* gate has approvals.", "no_approvals")
    entered = {d.key: d for d in _entered(session, exercise, row.id)}
    if op in ("add", "remove") and len(dossiers) != 1:
        raise Refused("Choose one dossier.", "one_dossier")
    wanted = dossiers or (tuple(entered) if op == "approve" else ())
    if not wanted:
        raise Refused("Choose a dossier.", "one_dossier")
    missing = [k for k in wanted if k not in entered]
    if missing:
        raise Refused("Not saved: a dossier is no longer entered here. Reload.", "not_entered")
    targets = [entered[k] for k in dict.fromkeys(wanted)]
    now = datetime.now(UTC)
    added = removed = approved = unapproved = 0
    if op == "add":
        added = _add(session, exercise, gate, row, targets[0], evaluator, now)
    elif op == "remove":
        removed = _remove(session, row, targets[0], evaluator)
    standing = {
        g.dossier_id: g
        for g in session.scalars(
            select(GateDossier).where(
                GateDossier.gate_id == row.id,
                GateDossier.dossier_id.in_([d.id for d in targets]),
            )
        )
    }
    for d in targets:
        g = standing.get(d.id)
        if op in ("add", "remove"):
            if g is None:
                g = GateDossier(gate_id=row.id, dossier_id=d.id)
                session.add(g)
            g.edited_at, g.flagged = now, ""
            if op == "add" and g.approved_at is not None:
                # A pair added later waits for its own approval, which is
                # the dossier's (ruling 34): its approval is taken back.
                g.approved_at, g.approved_by_id = None, None
                unapproved += 1
        elif op == "approve" and (g is None or g.approved_at is None):
            if g is None:
                g = GateDossier(gate_id=row.id, dossier_id=d.id)
                session.add(g)
            g.approved_at, g.approved_by_id = now, actor.id if actor else None
            g.flagged = ""  # acted on: the operator has seen why
            approved += 1
        elif op == "unapprove" and g is not None and g.approved_at is not None:
            g.approved_at, g.approved_by_id, g.flagged = None, None, ""
            unapproved += 1
    if not (added or removed or approved or unapproved):
        return row.pairs_revision  # already as asked: nothing to record
    row.pairs_revision += 1
    session.flush()
    audit.write_event(
        session,
        event_type="pair.edited",
        actor=actor,
        exercise=exercise,
        payload=audit.counts(
            added=added, removed=removed, approved=approved, unapproved=unapproved
        ),
        refs={"gate_id": row.id},
        context={"op": op, "revision": row.pairs_revision},
    )
    return row.pairs_revision


def _release(
    session: Session,
    exercise: Exercise,
    row: Gate,
    dossiers: tuple[str, ...],
    actor: Person | None,
) -> int:
    """*Release*: a dossier no longer entered at the gate, by its Dossier
    ID, gives up the pairs a hand decision kept, and its standing there."""
    if len(dossiers) != 1:
        raise Refused("Choose one dossier.", "one_dossier")
    dossier_id = session.scalar(
        select(Dossier.id).where(
            Dossier.exercise_id == exercise.id, Dossier.public_id == dossiers[0]
        )
    )
    if dossier_id is None or dossier_id in {d.id for d in _entered(session, exercise, row.id)}:
        raise Refused("Not released: it is entered at this gate. Reload.", "entered")
    gone = list(
        session.scalars(select(Pair).where(Pair.gate_id == row.id, Pair.dossier_id == dossier_id))
    )
    standing = session.scalar(
        select(GateDossier).where(
            GateDossier.gate_id == row.id, GateDossier.dossier_id == dossier_id
        )
    )
    if not gone and standing is None:
        raise Refused("Not released: it holds nothing here. Reload.", "no_pair")
    for p in gone:
        session.delete(p)
    if standing is not None:
        session.delete(standing)
    row.pairs_revision += 1
    session.flush()
    audit.write_event(
        session,
        event_type="pair.edited",
        actor=actor,
        exercise=exercise,
        payload=audit.counts(added=0, removed=len(gone), approved=0, unapproved=0),
        refs={"gate_id": row.id, "dossier_id": dossier_id},
        context={"op": "release", "revision": row.pairs_revision},
    )
    return row.pairs_revision


def departed(public_id: str, gate_key: str) -> tuple[tuple[str, str, int], ...]:
    """The dossiers a gate still holds pairs or a standing for though they
    are no longer entered there (ruling 82: a hand decision keeps them,
    flagged): each (Dossier ID, its flag, its pairs), for the gate page,
    read in a session of its own."""
    from applydesk import db  # a reader's own session

    session = db.new_session()
    try:
        exercise = session.scalar(select(Exercise).where(Exercise.public_id == public_id))
        gate = (
            session.scalar(
                select(Gate).where(Gate.exercise_id == exercise.id, Gate.key == gate_key)
            )
            if exercise is not None
            else None
        )
        if exercise is None or gate is None or gate.pairs_revision == 0:
            return ()
        still = {d.id for d in _entered(session, exercise, gate.id)}
        held = Counter(session.scalars(select(Pair.dossier_id).where(Pair.gate_id == gate.id)))
        flags = {
            g.dossier_id: g.flagged
            for g in session.scalars(select(GateDossier).where(GateDossier.gate_id == gate.id))
        }
        ids = sorted((set(held) | {d for d, f in flags.items() if f}) - still)
        names = {
            dossier_id: public_id
            for dossier_id, public_id in session.execute(
                select(Dossier.id, Dossier.public_id).where(Dossier.id.in_(ids))
            )
        }
        return tuple((names[d], flags.get(d, ""), held.get(d, 0)) for d in ids if d in names)
    finally:
        session.close()


def _add(
    session: Session,
    exercise: Exercise,
    gate: stages.Gate,
    row: Gate,
    d: _Entered,
    evaluator: str,
    now: datetime,
) -> int:
    """*+Pair*: an evaluator one of the gate's sources offers the dossier,
    from the first that does, never its candidate, within the Total's max
    and that source's."""
    panels = _pools(session, exercise)
    sources, total = stages.sources_of(exercise.public_id, gate, panels)
    offers = _offers(exercise.public_id, sources, panels, d)
    wanted = evaluator.strip().casefold()
    rank, email = next(
        ((r, e) for r, people_ in enumerate(offers) for e in people_ if e.casefold() == wanted),
        (-1, ""),
    )
    if rank < 0:
        raise Refused("Not added: no source of this gate offers that evaluator.", "not_offered")
    if wanted == d.email.casefold():
        raise Refused("Not added: no one evaluates their own dossier.", "own_dossier")
    held = list(
        session.execute(
            select(Pair.position, Pair.source_rank, Person.email)
            .join(Person, Person.id == Pair.person_id)
            .where(Pair.gate_id == row.id, Pair.dossier_id == d.id)
        )
    )
    if any((e or "").casefold() == wanted for _, _, e in held):
        raise Refused("Not added: they are already on this dossier.", "already_on")
    if len(held) >= total.max:
        raise Refused(f"Not added: it already has {total.max} evaluators, the most.", "max")
    if sum(1 for _, r, _ in held if r == rank) >= sources[rank].max:
        raise Refused(
            f"Not added: the dossier already has the most from that source, {sources[rank].max}.",
            "source_max",
        )
    source = sources[rank]
    session.add(
        Pair(
            gate_id=row.id,
            dossier_id=d.id,
            person_id=_person_ids(session, exercise, {email})[email.casefold()],
            source_kind=source.kind,
            source_ref=source.ref,
            source_rank=rank,
            position=max((p for p, _, _ in held), default=-1) + 1,
            made_by="hand",
            made_at=now,
        )
    )
    return 1


def _remove(session: Session, row: Gate, d: _Entered, evaluator: str) -> int:
    """*Remove*: the dossier's pair with that evaluator."""
    wanted = evaluator.strip().casefold()
    for p, email in session.execute(
        select(Pair, Person.email)
        .join(Person, Person.id == Pair.person_id)
        .where(Pair.gate_id == row.id, Pair.dossier_id == d.id)
    ):
        if (email or "").casefold() == wanted:
            session.delete(p)
            return 1
    raise Refused("Not removed: that pair is no longer there. Reload.", "no_pair")
