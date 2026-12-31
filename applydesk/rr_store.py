"""A gate's Review Robin life, kept (segment AD2T): its state with when
each step happened (`Gate.rr_state`), each transfer and what it sent
(`GateTransfer`), and each evaluator's progress as the last pull reported
it (`GateProgress`). Review Robin itself is reached only through
`review_robin`."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from applydesk import (
    audit,
    db,
    exercise_lock,
    handoff,
    results_in,
    review_robin,
    sample_data,
    stages,
    standing,
    versions,
    workflow,
)
from applydesk.models import RR_STATES, Exercise, Gate, GateProgress, GateTransfer, Pair, Person

#: Each state's own timestamp, and the steps a gate passed to reach it.
_STEPS: dict[str, tuple[str, ...]] = {
    "set_up": ("set_up_at",),
    "sent": ("sent_at",),
    "opened": ("sent_at", "opened_at"),
    "closed": ("sent_at", "opened_at", "closed_at"),
    "detached": ("sent_at", "opened_at", "detached_at"),
    "results_in": ("sent_at", "opened_at", "closed_at", "concluded_at"),
}
assert tuple(_STEPS) == RR_STATES


@dataclass(frozen=True)
class Kept:
    """A gate's stored Review Robin state (one of `RR_STATES`, or "" for a
    gate never set up or sent) and its progress as last pulled: each
    evaluator's reviews done by casefolded email, and the totals."""

    state: str = ""
    done: dict[str, int] | None = None
    reviewed: int = 0
    pairs: int = 0


def kept(public_id: str, gate_key: str) -> Kept:
    """A gate's stored state and progress, read in a session of its own
    (`workflow`'s readers, which no route hands a session)."""
    from applydesk import db  # a reader's own session

    session = db.new_session()
    try:
        gate = session.scalars(
            select(Gate)
            .join(Exercise, Exercise.id == Gate.exercise_id)
            .where(Exercise.public_id == public_id, Gate.key == gate_key)
        ).first()
        if gate is None or not gate.rr_state:
            return Kept()
        done: dict[str, int] = {}
        reviewed = held = 0
        for email, n, d in session.execute(
            select(Person.email, GateProgress.pairs, GateProgress.done)
            .join(Person, Person.id == GateProgress.person_id)
            .where(GateProgress.gate_id == gate.id)
        ):
            done[(email or "").casefold()] = d
            reviewed += d
            held += n
        return Kept(gate.rr_state, done, reviewed, held)
    finally:
        session.close()


def held_pairs(session: Session, gate_id: int) -> dict[int, int]:
    """Each paired evaluator's pairs at the gate, by person ID."""
    return {
        person_id: n
        for person_id, n in session.execute(
            select(Pair.person_id, func.count())
            .where(Pair.gate_id == gate_id)
            .group_by(Pair.person_id)
        )
    }


def record(session: Session, gate: Gate, report: review_robin.Report, now: datetime) -> None:
    """Record what Review Robin reported: the gate moved to its state,
    each step it passed stamped once, and its progress rows replaced by
    the report's, one per paired evaluator. Flushed, not committed."""
    gate.rr_state = report.state
    for step in _STEPS[report.state]:
        if getattr(gate, step) is None:
            setattr(gate, step, now)
    for row in session.scalars(select(GateProgress).where(GateProgress.gate_id == gate.id)):
        session.delete(row)
    session.flush()
    for person_id, n in held_pairs(session, gate.id).items():
        session.add(
            GateProgress(
                gate_id=gate.id,
                person_id=person_id,
                pairs=n,
                done=min(n, report.done.get(person_id, 0)),
                pulled_at=now,
            )
        )


def seed_samples(session: Session, exercise: Exercise, actor: Person | None) -> int:
    """The sample gates' sessions as Review Robin reports them, recorded
    once: their state and each evaluator's progress, from the pairs the
    seed stored first (segment AD2P). Audited as ``gate.seeded``; the
    number of gates recorded. A gate already holding a state is left."""
    now = datetime.now(UTC)
    seeded = 0
    for gate in session.scalars(
        select(Gate).where(
            Gate.exercise_id == exercise.id, Gate.retired_at.is_(None), Gate.rr_state == ""
        )
    ):
        report = review_robin.pull(exercise.public_id, gate.key, held_pairs(session, gate.id))
        if report is None:
            continue
        record(session, gate, report, now)
        seeded += 1
    if seeded:
        session.flush()
        audit.write_event(
            session,
            event_type="gate.seeded",
            actor=actor,
            exercise=exercise,
            payload=audit.counts(gates=seeded),
        )
    return seeded


class Refused(Exception):
    """A step on the Review Robin card refused, with why and a stable key:
    Review Robin's own codes where it would refuse (`spec/handoffs.md`),
    else Apply Desk's."""

    def __init__(self, message: str, key: str) -> None:
        super().__init__(message)
        self.key = key


#: The card's steps that hand Review Robin a session (ruling 80, segment
#: 23J): *Set up*, *Send rosters* and *Re-send*, each a transfer row.
TRANSFERS = ("set_up", "send", "resend")
#: What each says when refused, as the card has said it.
_NOT = {"set_up": "Not set up", "send": "Not sent", "resend": "Not re-sent"}

#: A transfer the browser has yet to send, or whose answer it has yet to
#: bring back (segment AD6): prepared on the server, sent from the
#: operator's browser (`spec/handoffs.md` §1), recorded when it answers.
PENDING = "pending"
#: Review Robin's answers that made or updated the draft (§5, §6, §6a).
RECEIVED = frozenset({"created", "already_created", "updated", "already_updated"})
#: Answers after which the same transfer is sent again (§7: a 5xx, a
#: network error, an unreadable answer, or the first try still running).
RETRY = frozenset({"transfer_in_progress", "server_error", "network", "unreadable"})


def simulated(public_id: str) -> bool:
    """Whether an exercise's gates answer from the stand-in (`review_robin`)
    rather than the real Review Robin: the seeded samples only (segment
    AD6), so the tests' fixtures and Dossiers' samples stand."""
    return sample_data.is_sample(public_id)


@dataclass(frozen=True)
class Made:
    """A transfer as the card shows it: when, the name and code it went
    with, and the bundle's digest."""

    at: datetime
    name: str
    code: str
    digest: str


def _latest(
    session: Session, gate_id: int, kinds: tuple[str, ...], session_round: int | None = None
) -> GateTransfer | None:
    """A gate's latest transfer of ``kinds`` that Review Robin received,
    of ``session_round`` when given (segment AD6D); one pending, or
    refused, made and updated nothing, so is passed over (AD6)."""
    query = select(GateTransfer).where(
        GateTransfer.gate_id == gate_id,
        GateTransfer.kind.in_(kinds),
        GateTransfer.status.in_(RECEIVED),
    )
    if session_round is not None:
        query = query.where(GateTransfer.session_round == session_round)
    return session.scalars(query.order_by(GateTransfer.id.desc()).limit(1)).first()


def _made(row: GateTransfer | None) -> Made | None:
    if row is None:
        return None
    return Made(row.made_at, row.session_name, row.session_code, row.digest)


@dataclass(frozen=True)
class Card:
    """What the card needs of a gate's transfers: its revision, which a
    step carries back, and its latest set-up and send (a re-send counts
    as a send)."""

    revision: int = 0
    set_up: Made | None = None
    sent: Made | None = None
    # Segment AD6D: the gate's current session round, 1 for the first.
    session_round: int = 1


def card(public_id: str, gate_key: str) -> Card:
    """A gate's card state, read in a session of its own."""
    from applydesk import db  # a reader's own session

    session = db.new_session()
    try:
        gate = session.scalars(
            select(Gate)
            .join(Exercise, Exercise.id == Gate.exercise_id)
            .where(Exercise.public_id == public_id, Gate.key == gate_key)
        ).first()
        if gate is None:
            return Card()
        # The current session's alone (segment AD6D): a detached gate's
        # new set-up starts a card of its own.
        return Card(
            gate.rr_revision,
            _made(_latest(session, gate.id, ("set_up",), gate.rr_round)),
            _made(_latest(session, gate.id, ("send", "resend"), gate.rr_round)),
            gate.rr_round,
        )
    finally:
        session.close()


def _code_of(session: Session, gate: Gate) -> str:
    """The code a gate's session holds: its latest transfer's, else ""."""
    row = _latest(session, gate.id, TRANSFERS)
    return row.session_code if row is not None else ""


def _locked(
    session: Session, sample: sample_data.Exercise, gate_key: str, revision: int, no: str
) -> tuple[Exercise, Gate, stages.Gate]:
    """The exercise's row and the gate's, locked in that order (as every
    save on the exercise takes them), and the gate as planned; refused if
    either is gone, the exercise archived, or the card's ``revision`` is
    not the gate's."""
    exercise = exercise_lock.take(session, sample.public_id)
    if exercise is None:
        raise Refused("That exercise is no longer on record.", "gone")
    if (held := standing.read_only(exercise)) is not None:
        raise Refused(held.message, held.key)
    gate = session.scalar(
        select(Gate)
        .where(Gate.exercise_id == exercise.id, Gate.key == gate_key, Gate.retired_at.is_(None))
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    planned = stages.gate_keyed(stages.plan_of(sample.public_id), gate_key)
    if gate is None or planned is None:
        raise Refused("That gate is no longer on record.", "gone")
    if revision != gate.rr_revision:
        raise Refused(
            f"{no}: the gate's Review Robin card has changed since the page opened."
            " Reload to see it.",
            "stale",
        )
    return exercise, gate, planned


def step(
    session: Session,
    sample: sample_data.Exercise,
    gate_key: str,
    revision: int,
    kind: str,
    name: str,
    code: str,
    make_bundle: Callable[[], handoff.Bundle],
    actor: Person | None,
) -> GateTransfer:
    """*Set up*, *Send rosters* or *Re-send* (``kind``), saved: the gate's
    session handed to Review Robin with ``bundle``'s files under ``name``
    and ``code``, recorded as a transfer, the gate moved to *set up* or
    *sent*. Under the exercise's lock and the gate's, guarded by the page's
    ``revision``; refused as Review Robin would refuse it (§5, §6a) and
    when the gate's state does not allow the step. The bundle is built by
    ``make_bundle`` once both locks are held, so a pairs or Process save,
    which takes the exercise's lock too, cannot land between the files it
    reads and the send that records them (Codex on #4362). Audited as
    ``gate.set_up`` or ``gate.sent``. Flushed, not committed."""
    if kind not in TRANSFERS:
        raise Refused("That is not something the card does.", "bad_step")
    no = _NOT[kind]
    exercise, gate, planned = _locked(session, sample, gate_key, revision, no)
    # A step pressed again while its transfer is pending sends that one
    # again, byte for byte, as §6 asks of a retry; another step waits for
    # its answer (segment AD6).
    held = _pending(session, gate.id)
    if (
        held is not None
        and kind == "set_up"
        and gate.rr_state == "detached"
        and held.session_round == gate.rr_round
    ):
        # The unlinked session's own transfer, left pending: no answer to it
        # can matter now, and its button is gone, so a new session's set-up
        # closes it (segment AD6D; the cumulative read).
        _expire(session, exercise, gate, held, actor)
        held = None
    if held is not None and not simulated(sample.public_id) and _stale(held):
        # Author's ruling, 2026-12-09: a transfer pending past
        # ``PENDING_FOR`` closes as expired on the next press, so an answer
        # that never reads cannot hold the gate's other steps for ever.
        _expire(session, exercise, gate, held, actor)
        held = None
    if held is not None and not simulated(sample.public_id):
        if held.kind != kind:
            raise Refused(
                f"{no}: a {held.kind.replace('_', ' ')} is still waiting for Review Robin's"
                " answer. Press it again, or reload.",
                "pending",
            )
        return held
    # Segment AD6D (ruling 58 amended): a gate unlinked in Review Robin
    # may set up a new session, the next round.
    again = kind == "set_up" and gate.rr_state == "detached"
    if gate.rr_state not in ("", "set_up", "sent") and not again:
        raise Refused(f"{no}: its session has opened; it is Review Robin's now.", "opened")
    if kind == "set_up" and gate.rr_state and not again:
        raise Refused(f"{no}: its session is in Review Robin.", "made")
    session_round = gate.rr_round + 1 if again else gate.rr_round
    if kind == "send" and gate.rr_state == "sent":
        raise Refused(f"{no}: it is sent; its changes are re-sent.", "sent")
    if kind == "resend" and gate.rr_state != "sent":
        raise Refused(f"{no}: it is not sent yet.", "not_sent")
    name, code = name.strip(), code.strip()
    if not name or len(name) > 255:
        raise Refused(
            f"{no} (invalid_package): the session name must be 1 to 255 characters.",
            "invalid_package",
        )
    if not code or len(code) > 64:
        raise Refused(
            f"{no} (invalid_package): the session code must be 1 to 64 characters.",
            "invalid_package",
        )
    plan = stages.plan_of(sample.public_id)
    rows = {
        g.key: g
        for g in session.scalars(
            select(Gate).where(Gate.exercise_id == exercise.id, Gate.retired_at.is_(None))
        )
    }
    for other in plan.columns:
        if not isinstance(other, stages.Gate) or other.key == gate_key:
            continue
        theirs = (_code_of(session, rows[other.key]) if other.key in rows else "") or (
            handoff.session_code(sample, other)
        )
        if theirs.casefold() == code.casefold():
            raise Refused(
                f"{no} (session_code_conflict): {code} is Gate {other.number}'s session code."
                " Choose another.",
                "session_code_conflict",
            )
    problems = tuple(stages.field_problems(planned))
    if problems:
        raise Refused(f"{no} (invalid_setup): {problems[0]}.", "invalid_setup")
    if kind == "send":
        state, why = workflow.gate_state(sample.public_id, gate_key)
        if state != "Ready":
            raise Refused(
                f"{no} (invalid_setup): {why or 'the gate is not ready'}.", "invalid_setup"
            )
    if kind == "resend" and (why := workflow.gate_unready(sample.public_id, gate_key)):
        raise Refused(f"{no} (invalid_setup): {why}.", "invalid_setup")
    bundle = make_bundle()
    digest = bundle.digest()
    if kind == "resend":
        last = _latest(session, gate.id, ("send", "resend"), gate.rr_round)
        if last is not None and (last.digest, last.session_name, last.session_code) == (
            digest,
            name,
            code,
        ):
            raise Refused(f"{no}: nothing has changed since it was sent.", "unchanged")
    # The transfer that created the draft, which an update names (§6a):
    # its first set-up or send, never a later update (the cumulative read).
    creator = _creator(session, gate, session_round)
    transfer_id = str(uuid.uuid4())
    # A set-up sends the gate's settings alone, its rosters following
    # (§4: a linked sender may omit them). An update carries only the
    # settings the profile owns (§6a).
    files = {"settings": bundle.files["settings"]} if kind == "set_up" else dict(bundle.files)
    if creator:
        # §6a writes name and code on an update (not only when blank), so
        # the name and code the card shows go with it (Codex on #4444).
        files["settings"] = handoff.named(handoff.owned_settings(files["settings"]), name, code)
    now = datetime.now(UTC)
    if simulated(sample.public_id):
        status = review_robin.transfer(kind, transfer_id, creator, name, code, files).status
    else:
        status = PENDING
    row = GateTransfer(
        gate_id=gate.id,
        transfer_id=transfer_id,
        kind=kind,
        session_name=name,
        session_code=code,
        digest=digest,
        reviewers_csv=files.get("reviewers", ""),
        reviewees_csv=files.get("reviewees", ""),
        relationships_csv=files.get("relationships", ""),
        settings_csv=files["settings"],
        status=status,
        session_home_url=f"/operator/sessions/by-code/{code}" if status != PENDING else "",
        made_by_id=actor.id if actor is not None else None,
        made_at=now,
        session_round=session_round,
        versions=None if kind == "set_up" else versions.entered(session, bundle.applications),
    )
    session.add(row)
    if status == PENDING:
        session.flush()
        return row
    _received(session, exercise, gate, row, actor, now)
    return row


def _creator(session: Session, gate: Gate, session_round: int | None = None) -> str:
    """The transfer that created the gate's draft, which an update names
    (§6a): its first received set-up or send, never a later update (the
    cumulative read), of ``session_round`` (the gate's current one unless
    given; segment AD6D); "" for a gate with no draft in that round."""
    if not gate.rr_state:
        return ""
    creating = session.scalars(
        select(GateTransfer)
        .where(
            GateTransfer.gate_id == gate.id,
            GateTransfer.kind.in_(("set_up", "send")),
            GateTransfer.status.in_(RECEIVED),
            GateTransfer.session_round
            == (gate.rr_round if session_round is None else session_round),
        )
        .order_by(GateTransfer.id)
        .limit(1)
    ).first()
    return creating.transfer_id if creating is not None else ""


#: How long a transfer may wait for Review Robin's answer before the next
#: press closes it as expired (author's ruling, 2026-12-09).
PENDING_FOR = timedelta(minutes=15)


def _stale(row: GateTransfer, now: datetime | None = None) -> bool:
    """Whether a pending transfer has waited past ``PENDING_FOR``."""
    made = row.made_at if row.made_at.tzinfo else row.made_at.replace(tzinfo=UTC)
    return (now or datetime.now(UTC)) - made > PENDING_FOR


def awaiting(public_id: str) -> frozenset[str]:
    """The keys of the exercise's gates with a transfer still waiting for
    Review Robin's answer, one past ``PENDING_FOR`` left out."""
    session = db.new_session()
    try:
        rows = session.execute(
            select(Gate.key, GateTransfer)
            .join(GateTransfer, GateTransfer.gate_id == Gate.id)
            .join(Exercise, Exercise.id == Gate.exercise_id)
            .where(
                Exercise.public_id == public_id,
                Gate.retired_at.is_(None),
                GateTransfer.status == PENDING,
            )
        )
        return frozenset(key for key, row in rows if not _stale(row))
    finally:
        session.close()


def sending(session: Session, exercise_id: int) -> frozenset[int]:
    """The gates (row IDs) of an exercise whose send in the current session
    still waits for Review Robin's answer, one past ``PENDING_FOR`` left
    out: their rosters are out, though the gate does not read *Sent* yet."""
    rows = session.scalars(
        select(GateTransfer)
        .join(Gate, Gate.id == GateTransfer.gate_id)
        .where(
            Gate.exercise_id == exercise_id,
            GateTransfer.kind == "send",
            GateTransfer.status == PENDING,
            GateTransfer.session_round == Gate.rr_round,
        )
    )
    return frozenset(row.gate_id for row in rows if not _stale(row))


def _expire(
    session: Session, exercise: Exercise, gate: Gate, row: GateTransfer, actor: Person | None
) -> None:
    """A pending transfer closed as ``expired``, audited as a refusal is.
    If Review Robin did act on it, a fresh create may meet its code
    (``session_code_conflict``), which the card says. Flushed."""
    row.status = "expired"
    session.flush()
    audit.write_event(
        session,
        event_type="gate.refused",
        actor=actor,
        exercise=exercise,
        payload=audit.changes({"status": [PENDING, "expired"]}),
        refs={"gate_id": gate.id},
        context={"gate": gate.key, "kind": row.kind, "transfer_id": row.transfer_id},
    )


def _pending(session: Session, gate_id: int) -> GateTransfer | None:
    """The gate's transfer awaiting Review Robin's answer, if any."""
    return session.scalars(
        select(GateTransfer)
        .where(GateTransfer.gate_id == gate_id, GateTransfer.status == PENDING)
        .order_by(GateTransfer.id.desc())
        .limit(1)
    ).first()


def _received(
    session: Session,
    exercise: Exercise,
    gate: Gate,
    row: GateTransfer,
    actor: Person | None,
    now: datetime,
) -> None:
    """A transfer Review Robin received, recorded on the gate: *set up* or
    *sent*, the card's revision raised, audited as ``gate.set_up`` or
    ``gate.sent``. Flushes."""
    kind, gate_key, code = row.kind, gate.key, row.session_code
    files = [row.reviewers_csv, row.reviewees_csv, row.relationships_csv, row.settings_csv]
    again = row.session_round > gate.rr_round
    if again:
        # A detached gate's new session (segment AD6D): the old one's steps
        # and progress go; its pairs, entries and pulled results stay.
        gate.rr_round = row.session_round
        gate.sent_at = gate.opened_at = gate.closed_at = None
        gate.detached_at = gate.concluded_at = None
        for old in session.scalars(select(GateProgress).where(GateProgress.gate_id == gate.id)):
            session.delete(old)
    if kind == "set_up":
        gate.rr_state, gate.set_up_at = "set_up", now
    elif kind == "send":
        gate.rr_state, gate.sent_at = "sent", now
    gate.rr_revision += 1
    session.flush()
    payload = audit.counts(files=len([f for f in files if f]))
    refs = {"gate_id": gate.id, "transfer_id": row.id}
    context: dict[str, str | int | bool] = {"gate": gate_key, "kind": kind, "code": code}
    if again:
        context["round"] = row.session_round
    if kind == "set_up":
        audit.write_event(
            session,
            event_type="gate.set_up",
            actor=actor,
            exercise=exercise,
            payload=payload,
            refs=refs,
            context=context,
        )
    else:
        audit.write_event(
            session,
            event_type="gate.sent",
            actor=actor,
            exercise=exercise,
            payload=payload,
            refs=refs,
            context=context,
        )


@dataclass(frozen=True)
class Envelope:
    """A pending transfer as the browser sends it: the path under Review
    Robin's ``/operator/handoffs/`` and the JSON body (`spec/handoffs.md`
    §4, §6a), and whether it creates a draft (the tab opens for a create)."""

    path: str
    body: dict[str, object]
    creates: bool


def envelope(session: Session, row: GateTransfer) -> Envelope:
    """The body a pending transfer sends, built from what it stored, so a
    retry sends the same bytes (§6)."""
    gate = session.get(Gate, row.gate_id)
    creator = _creator(session, gate, row.session_round) if gate is not None else ""
    files = {"settings": row.settings_csv}
    if row.kind != "set_up":
        files["reviewers"], files["reviewees"] = row.reviewers_csv, row.reviewees_csv
        if row.relationships_csv:
            files["relationships"] = row.relationships_csv
    body: dict[str, object] = {
        "protocol": handoff.PROTOCOL,
        "protocol_version": 1,
        "transfer_id": row.transfer_id,
        "source_app": handoff.SOURCE_APP,
        "files": files,
    }
    if creator:
        body["operation"] = "reviewrobin.update_draft_session"
        return Envelope(f"{creator}/update", body, creates=False)
    body["operation"] = "reviewrobin.create_draft_session"
    body["session_suggestion"] = {"name": row.session_name, "code": row.session_code}
    return Envelope("sessions", body, creates=True)


def set_up_only(session: Session, public_id: str) -> dict[int, str]:
    """A real exercise's live gates set up in Review Robin, rosters not
    sent (ruling 80), each to the transfer that created its draft, which a
    discard names (§6b). Read before Process saves, so a gate it removes
    can have its empty draft discarded (segment AD6 rung 5b)."""
    if simulated(public_id):
        return {}
    gates = session.scalars(
        select(Gate)
        .join(Exercise, Exercise.id == Gate.exercise_id)
        .where(
            Exercise.public_id == public_id,
            Gate.retired_at.is_(None),
            Gate.rr_state == "set_up",
        )
    ).all()
    held = {g.id: _creator(session, g) for g in gates}
    return {gate_id: creator for gate_id, creator in held.items() if creator}


def discards(session: Session, held: dict[int, str]) -> list[dict[str, object]]:
    """For each gate in ``held`` that Process's save just removed, the
    discard of its empty draft (§6b) for the page to send: the path under
    Review Robin's handoff routes, the envelope with its own new transfer,
    and the session's code to name it by. Flushed state is read."""
    out: list[dict[str, object]] = []
    for gate_id, creator in held.items():
        gate = session.get(Gate, gate_id)
        if gate is None or gate.retired_at is None:
            continue
        out.append(
            {
                "path": f"{creator}/discard",
                "code": _code_of(session, gate),
                "body": {
                    "protocol": handoff.PROTOCOL,
                    "protocol_version": 1,
                    "transfer_id": str(uuid.uuid4()),
                    "source_app": handoff.SOURCE_APP,
                    "operation": "reviewrobin.discard_draft_session",
                },
            }
        )
    return out


#: What the card says of each refusal Review Robin may answer (§5–§7).
REFUSED_SAID = {
    "not_authorized": "Review Robin refused: you are not an operator there. Ask for operator"
    " rights in Review Robin, then send it again.",
    "duplicate_conflict": "Review Robin refused it as another sender's transfer. Send it again.",
    "session_discarded": "Review Robin refused: its draft was discarded there.",
    "transfer_incomplete": "Review Robin holds an unfinished draft from this transfer, under"
    " its code: delete that draft in Review Robin, then send it again.",
    "session_code_conflict": "Review Robin refused: another of its sessions has that code."
    " Choose another, then send it again.",
    "invalid_setup": "Review Robin refused the files as they stand: fix what it names on"
    " Process or the gate, then send it again.",
    "invalid_package": "Review Robin refused the name or code: change it, then send it again.",
    "not_linked": "Review Robin refused: the session is no longer linked to Apply Desk.",
    "session_opened": "Review Robin refused: the session has opened; it is Review Robin's now.",
    "session_has_responses": "Review Robin refused: the session already has responses.",
}


def receive(
    session: Session,
    sample: sample_data.Exercise,
    gate_key: str,
    transfer_id: str,
    answer: str,
    actor: Person | None,
) -> tuple[str, str]:
    """Review Robin's answer to a pending transfer, as the browser brings it
    back (segment AD6): received, the gate moves (`_received`); to be
    retried, the transfer stays pending and is sent again unchanged;
    refused, it is closed with the answer and the gate is left. Refused
    (``stale``) for a transfer that is not pending. Returns the answer as
    recorded and the transfer's kind. Flushes."""
    exercise = exercise_lock.take(session, sample.public_id)
    if exercise is not None and (held := standing.read_only(exercise)) is not None:
        # Closed or archived since the page's check: the transfer stays
        # pending, to be sent again unchanged once it is reopened.
        raise Refused(held.message, held.key)
    gate = (
        session.scalar(
            select(Gate)
            .where(Gate.exercise_id == exercise.id, Gate.key == gate_key)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if exercise is not None
        else None
    )
    row = (
        session.scalar(
            select(GateTransfer).where(
                GateTransfer.gate_id == gate.id, GateTransfer.transfer_id == transfer_id
            )
        )
        if gate is not None
        else None
    )
    if exercise is None or gate is None or row is None or row.status != PENDING:
        raise Refused("That transfer is no longer waiting for an answer. Reload.", "stale")
    if gate.retired_at is not None:
        # Removed on Process while its answer was on its way: nothing is
        # recorded on it, and a draft Review Robin made is the operator's
        # to delete there (the cumulative read).
        raise Refused(
            "Its gate was removed on Process meanwhile; if Review Robin made a draft"
            f" ({row.session_code}), delete it there.",
            "stale",
        )
    if answer in RETRY:
        return answer, row.kind
    if answer in RECEIVED:
        row.status = answer
        row.session_home_url = f"/operator/sessions/by-code/{row.session_code}"
        _received(session, exercise, gate, row, actor, datetime.now(UTC))
        return answer, row.kind
    # Refused: the transfer is closed with Review Robin's word for it, kept
    # to 32 characters of a code; the next press prepares a new one (§7).
    row.status = "".join(c for c in answer if c.isalnum() or c == "_")[:32] or "refused"
    gate.rr_revision += 1
    session.flush()
    audit.write_event(
        session,
        event_type="gate.refused",
        actor=actor,
        exercise=exercise,
        payload=audit.changes({"status": [PENDING, row.status]}),
        refs={"gate_id": gate.id},
        context={"gate": gate_key, "kind": row.kind, "transfer_id": row.transfer_id},
    )
    return row.status, row.kind


#: Review Robin's lifecycle states (`app/services/session_lifecycle.py`)
#: as a gate reads them (segment AD6): a draft, validated or not, is still
#: *sent*; *Activated* (``ready``) is *opened*; ended or filed is *closed*.
LIFECYCLE = {
    "draft": "sent",
    "validated": "sent",
    "ready": "opened",
    "expired": "closed",
    "archived": "closed",
}


@dataclass(frozen=True)
class Reported:
    """What the browser read of a real gate's session (segment AD6): its
    lifecycle ``state``, each reviewer's completed assignments by
    casefolded email (§10's reviewer table), or ``not_linked`` when Review
    Robin answered 404 ``not_linked`` (unlinked there)."""

    state: str = ""
    completed: dict[str, int] | None = None
    not_linked: bool = False
    # At *Pull final results*, ``results.csv``'s submitted answers (rung 5).
    results: tuple[results_in.Answer, ...] | None = None


def creating(public_id: str, gate_key: str) -> str:
    """The transfer that created a gate's draft, which its reads name
    (§10); "" for none. Read in a session of its own."""
    from applydesk import db  # a reader's own session

    session = db.new_session()
    try:
        gate = session.scalars(
            select(Gate)
            .join(Exercise, Exercise.id == Gate.exercise_id)
            .where(Exercise.public_id == public_id, Gate.key == gate_key)
        ).first()
        return _creator(session, gate) if gate is not None else ""
    finally:
        session.close()


def _report_of(
    session: Session, gate: Gate, was: str, reported: Reported, no: str
) -> review_robin.Report:
    """A real gate's report from what the browser read (segment AD6): the
    gate's state from the session's lifecycle, each paired evaluator's
    done from the reviewer table by email; unlinked after it opened is
    *detached*. Refused for a reading it cannot place."""
    held = held_pairs(session, gate.id)
    if reported.not_linked:
        # Unlinked in Review Robin is *detached* whenever it happens: before
        # it opened too (author's ruling, 2026-12-09), so the gate can be
        # marked concluded by hand rather than left with no way forward.
        kept_done = {
            r.person_id: r.done
            for r in session.scalars(select(GateProgress).where(GateProgress.gate_id == gate.id))
        }
        return review_robin.Report(state="detached", done=kept_done)
    state = LIFECYCLE.get(reported.state)
    if state is None:
        raise Refused(f"{no}: Review Robin's answer could not be read. Try again.", "unreadable")
    emails = {
        pid: (email or "").casefold()
        for pid, email in session.execute(
            select(Person.id, Person.email).where(Person.id.in_(list(held)))
        )
    }
    completed = reported.completed or {}
    return review_robin.Report(
        state=state, done={pid: completed.get(emails.get(pid, ""), 0) for pid in held}
    )


def pull(
    session: Session,
    sample: sample_data.Exercise,
    gate_key: str,
    revision: int,
    actor: Person | None,
    reported: Reported | None = None,
) -> tuple[str, str, results_in.Filled | None]:
    """*Pull results*, saved: what Review Robin reports of a sent gate's
    session recorded (`record`), so the gate learns it has opened, closed
    or been reverted to draft (ruling 48), and each evaluator's progress
    is replaced by the report's. Once its session has closed, the pull is
    *Pull final results* (ruling 57) and the gate's results are in. A
    session Review Robin does not know keeps the gate's state, its
    evaluators reported with none done. Refused for a gate never sent, a
    detached one (concluded by hand, ruling 58) and one whose results are
    in. A real gate's final pull derives its results from the answers read
    (`results_in.fill`), and needs them; it is refused ``unmatched`` when
    there are answers and none is for a dossier here, since a gate's results
    come in once. Audited as ``gate.pulled``. Returns the gate's state
    before and after, and what a real final pull brought in. Flushed, not
    committed."""
    no = "Not pulled"
    exercise, gate, _ = _locked(session, sample, gate_key, revision, no)
    if gate.rr_state in ("", "set_up"):
        raise Refused(f"{no}: it is not sent yet.", "not_sent")
    if gate.rr_state == "detached":
        raise Refused(
            f"{no}: it was unlinked in Review Robin; mark it concluded instead.", "detached"
        )
    if gate.rr_state == "results_in":
        raise Refused(f"{no}: its results are in.", "results_in")
    was = gate.rr_state
    if not simulated(sample.public_id):
        if reported is None:
            raise Refused(f"{no}: Review Robin was not read. Try again.", "unreadable")
        report = _report_of(session, gate, was, reported, no)
        if was == "closed" and report.state == "closed" and reported.results is None:
            raise Refused(f"{no}: Review Robin's results were not read. Try again.", "unreadable")
    else:
        report = review_robin.pull(
            sample.public_id, gate_key, held_pairs(session, gate.id), gate.rr_round
        )
    if report is None:
        # A session Review Robin does not know: the gate keeps its state
        # and what was last pulled (the cumulative read), and an
        # evaluator never pulled reads none done.
        report = review_robin.Report(
            state=was,
            done={
                r.person_id: r.done
                for r in session.scalars(
                    select(GateProgress).where(GateProgress.gate_id == gate.id)
                )
            },
        )
    now = datetime.now(UTC)
    record(session, gate, report, now)
    # Final only if Review Robin still reports it closed: a closed
    # session reverted to draft (ruling 48) is recorded as reported
    # (Codex on #4364).
    filled: results_in.Filled | None = None
    if was == "closed" and report.state in ("closed", "results_in"):
        gate.rr_state, gate.concluded_at = "results_in", now
        if reported is not None and reported.results is not None:
            # Results come back now, never before (ruling 24, segment AD6).
            filled = results_in.fill(session, gate, reported.results, now)
            if filled.unmatched and not filled.matched:
                raise Refused(
                    f"{no}: none of Review Robin's answers is for a dossier in this exercise,"
                    " so nothing was changed. If its dossiers are gone, unlink the session in"
                    " Review Robin, pull again, then mark the gate concluded.",
                    "unmatched",
                )
    gate.rr_revision += 1
    session.flush()
    rows = session.scalars(select(GateProgress).where(GateProgress.gate_id == gate.id)).all()
    counted = {"evaluators": len(rows), "done": sum(r.done for r in rows)}
    context = {"gate": gate_key, "from": was, "to": gate.rr_state}
    if filled is not None and filled.written:
        counted["results"] = filled.written  # a real gate's final pull (rung 5)
    if filled is not None and filled.unmatched:
        counted["unmatched"] = len(filled.unmatched)
    if filled is not None and filled.missing:
        context["missing"] = ", ".join(filled.missing)
    audit.write_event(
        session,
        event_type="gate.pulled",
        actor=actor,
        exercise=exercise,
        payload=audit.counts(**counted),
        refs={"gate_id": gate.id},
        context=context,
    )
    return was, gate.rr_state, filled


def conclude(
    session: Session,
    sample: sample_data.Exercise,
    gate_key: str,
    revision: int,
    actor: Person | None,
) -> None:
    """*Mark concluded*, saved (ruling 58): a gate unlinked in Review
    Robin never reaches *Results in* by a pull, so the operator concludes
    it here; its progress stays as last pulled. Refused for any other
    state. Audited as ``gate.concluded``. Flushed, not committed."""
    no = "Not concluded"
    exercise, gate, _ = _locked(session, sample, gate_key, revision, no)
    if gate.rr_state != "detached":
        raise Refused(
            f"{no}: only a gate unlinked in Review Robin is concluded by hand.", "not_detached"
        )
    # A new session's set-up awaiting Review Robin's answer (segment AD6D)
    # would undo a conclusion when it lands (Codex on #4476): it is
    # answered, or expires, first.
    held = _pending(session, gate.id)
    if held is not None and _stale(held):
        _expire(session, exercise, gate, held, actor)
    elif held is not None:
        raise Refused(
            f"{no}: a transfer is still waiting for Review Robin's answer."
            " Reload once it has answered.",
            "pending",
        )
    gate.rr_state, gate.concluded_at = "results_in", datetime.now(UTC)
    gate.rr_revision += 1
    session.flush()
    audit.write_event(
        session,
        event_type="gate.concluded",
        actor=actor,
        exercise=exercise,
        payload=audit.changes({"rr_state": ["detached", "results_in"]}),
        refs={"gate_id": gate.id},
        context={"gate": gate_key},
    )
