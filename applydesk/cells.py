"""The Dossiers grid's cells, kept (segment AD2H; AD-58): a dossier's entry
at a gate (``gate_entry``), a gate's finished results for it
(``gate_result_value``), and its value at an outcome (``outcome_decision``),
each with how it was set, by whom and when. A cell with no row is *—* at a
gate and *Pending* at an outcome.

The seed records each sample's cells here once (rung 2), storing its
timeline first, as Process would, so each cell names its gate or outcome by
FK (author, 2026-12-01). The Dossiers grid reads them (rung 3, `rows_of`):
a cell's note is derived, an outcome's from its decision (its date, or a
hand change's reason, else its due day), a gate's from its headline
result's text (author, 2026-12-01).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import ColumnElement, CursorResult, select, update
from sqlalchemy.orm import Session

from applydesk import audit, clock, db, exercise_lock, process_store, sample_data, stages, standing
from applydesk.models import (
    Application,
    Dossier,
    Exercise,
    Gate,
    GateEntry,
    GateResult,
    GateResultValue,
    Outcome,
    OutcomeDecision,
    OutcomeRelease,
    OutcomeText,
    OutcomeValue,
    Person,
    ResultChange,
)

#: A hand-set cell's note, as the samples write it: its reason follows.
_HAND = "Set by hand: "
#: How a cell overrides its column's rule, which a rule run leaves be
#: unless told to replace them: by hand, or by a CSV, as the page marks it.
_OVERRIDES = frozenset({"hand", "csv"})


def _number(text: str) -> float | None:
    try:
        return float(text)
    except ValueError:
        return None


def store_sample_timeline(session: Session, exercise: Exercise, actor: Person | None) -> bool:
    """A sample's timeline saved as Process saves one, with its outcomes'
    releases, so its cells can name their gates and outcomes (author,
    2026-12-01); False for one already saved, or not a sample with one."""
    timeline = stages.sample_timeline(exercise.public_id)
    if timeline is None or exercise.process_revision > 0:
        return False
    process_store.save(session, exercise.public_id, timeline, 0, actor)
    outcomes = {
        o.key: o for o in session.scalars(select(Outcome).where(Outcome.exercise_id == exercise.id))
    }
    # A sample's times are wall clock, as its stages' are.
    zone = ZoneInfo(exercise.timezone or clock.DEFAULT_ZONE)
    for column in (c for st in timeline for c in st.columns):
        if not isinstance(column, stages.Outcome) or not column.released:
            continue
        _, _, to = column.released.partition(" · to ")
        when = (
            column.due_at.replace(tzinfo=zone).astimezone(UTC)
            if column.due_at
            else datetime.now(UTC)
        )
        for audience in to.split(" and "):
            session.add(
                OutcomeRelease(
                    outcome_id=outcomes[column.key].id,
                    audience=audience.strip(),
                    released_at=when,
                    notified_at=when,  # a sample's past: nobody is emailed
                    released_by_id=actor.id if actor else None,
                )
            )
    session.flush()
    return True


def record_samples(session: Session, exercise: Exercise, actor: Person | None) -> int:
    """Record a sample's cells once (segment AD2H), from the draw its code
    makes (`stages.sample_cells`), against its stored timeline; how many
    rows were written, audited as one event when any were. An exercise
    holding any cell already is left alone. Flushes."""
    if stages.sample_timeline(exercise.public_id) is None:
        return 0
    dossier_ids = {
        public_id: dossier_id
        for public_id, dossier_id in session.execute(
            select(Application.public_id, Dossier.id)
            .join(Dossier, Dossier.application_id == Application.id)
            .where(Application.exercise_id == exercise.id, Dossier.retired_at.is_(None))
        )
    }
    held = session.scalar(
        select(GateEntry.id).where(GateEntry.dossier_id.in_(set(dossier_ids.values()))).limit(1)
    ) or session.scalar(
        select(OutcomeDecision.id)
        .where(OutcomeDecision.dossier_id.in_(set(dossier_ids.values())))
        .limit(1)
    )
    # Results too: a Lock never writes them, so one whose cells were all
    # cleared still holds them, and is not seeded again (cold read).
    held = held or session.scalar(
        select(GateResultValue.id)
        .where(GateResultValue.dossier_id.in_(set(dossier_ids.values())))
        .limit(1)
    )
    if held is not None or not dossier_ids:
        return 0
    gates = {g.key: g for g in session.scalars(select(Gate).where(Gate.exercise_id == exercise.id))}
    results = {
        (r.gate_id, r.key): r
        for r in session.scalars(
            select(GateResult).where(GateResult.gate_id.in_([g.id for g in gates.values()]))
        )
    }
    outcomes = {
        o.key: o for o in session.scalars(select(Outcome).where(Outcome.exercise_id == exercise.id))
    }
    values = {
        (v.outcome_id, v.label): v
        for v in session.scalars(
            select(OutcomeValue).where(
                OutcomeValue.outcome_id.in_([o.id for o in outcomes.values()])
            )
        )
    }
    due = {
        c.key: c.due_at
        for st in stages.sample_timeline(exercise.public_id) or ()
        for c in st.columns
        if isinstance(c, stages.Outcome)
    }
    now = datetime.now(UTC)
    zone = ZoneInfo(exercise.timezone or clock.DEFAULT_ZONE)
    by = actor.id if actor else None
    entries = scored = decided = 0
    apps = sample_data.sample_applications(exercise.public_id)
    for row in stages.sample_cells(exercise.public_id, apps):
        dossier_id = dossier_ids.get(row.dossier.key)
        if dossier_id is None:
            continue  # a draft has no dossier, so no cells (ruling 32)
        for key, cell in row.cells.items():
            how = "hand" if cell.by_hand else "seed"
            reason = cell.note.removeprefix(_HAND) if cell.note.startswith(_HAND) else ""
            if key in gates and cell.value in ("Entered", "Not entered"):
                gate = gates[key]
                session.add(
                    GateEntry(
                        dossier_id=dossier_id,
                        gate_id=gate.id,
                        entered=cell.value == "Entered",
                        how=how,
                        reason=reason,
                        set_by_id=by,
                        set_at=now,
                    )
                )
                entries += 1
                # The headline result keeps its summary as its text, as
                # Review Robin's pull would send it (author, 2026-12-01).
                found = (("r1", cell.result),) if cell.result is not None else ()
                for result_key, value in (*found, *cell.extra):
                    result = results.get((gate.id, result_key))
                    if result is None:
                        continue
                    number = value if isinstance(value, float) else _number(str(value))
                    if result_key == "r1" and not cell.by_hand:
                        text = cell.note
                    else:
                        text = "" if number is not None else str(value)
                    session.add(
                        GateResultValue(
                            dossier_id=dossier_id,
                            gate_result_id=result.id,
                            number=number,
                            text=text,
                            set_at=now,
                        )
                    )
                    scored += 1
            elif key in outcomes and cell.value not in ("", "Pending"):
                outcome = outcomes[key]
                value_row = values.get((outcome.id, cell.value))
                if value_row is None:
                    continue
                when = due.get(key)
                session.add(
                    OutcomeDecision(
                        dossier_id=dossier_id,
                        outcome_id=outcome.id,
                        value_id=value_row.id,
                        how=how,
                        reason=reason,
                        set_by_id=by,
                        set_at=when.replace(tzinfo=zone).astimezone(UTC) if when else now,
                    )
                )
                decided += 1
    written = entries + scored + decided
    if written:
        session.flush()
        audit.write_event(
            session,
            event_type="cell.seeded",
            actor=actor,
            exercise=exercise,
            payload=audit.counts(entries=entries, results=scored, decisions=decided),
        )
    return written


def _shown(number: float | None, text: str) -> str:
    """A result as the grid's data carries it: its text, else its number
    ("40", not "40.0")."""
    if text or number is None:
        return text
    return f"{number:g}"


def _hand(reason: str) -> str:
    return f"{_HAND}{reason}" if reason else _HAND.removesuffix(": ")


def rows_of(
    exercise_id: str,
    columns: tuple[stages.Gate | stages.Outcome, ...],
    of: tuple[stages.Dossier, ...],
) -> tuple[stages.Row, ...]:
    """Each dossier's row with a cell for every column, read from the store
    in a session of its own (`stages.plan_of`, which no route hands one).

    A stored cell shows as it is. A cell with no row is blank unless the
    dossier reaches its column: enterable, and taken on by every outcome
    before it (`stages.going_on`). A reached cell with no row is *—* at a
    gate and *Pending* at an outcome, due on the outcome's day."""
    session = db.new_session()
    try:
        ids = {
            public_id: dossier_id
            for public_id, dossier_id in session.execute(
                select(Dossier.public_id, Dossier.id)
                .join(Exercise, Exercise.id == Dossier.exercise_id)
                .where(Exercise.public_id == exercise_id)
            )
        }
        mine = Exercise.public_id == exercise_id
        zone = session.scalar(select(Exercise.timezone).where(mine))
        entries = {
            (dossier_id, key): (entered, how, reason)
            for dossier_id, key, entered, how, reason in session.execute(
                select(
                    GateEntry.dossier_id,
                    Gate.key,
                    GateEntry.entered,
                    GateEntry.how,
                    GateEntry.reason,
                )
                .join(Gate, Gate.id == GateEntry.gate_id)
                .join(Exercise, Exercise.id == Gate.exercise_id)
                .where(mine, Gate.retired_at.is_(None))
            )
        }
        results: dict[tuple[int, str], list[tuple[str, float | None, str]]] = {}
        # A headline derived as text (Most common, joined) is its value, not
        # a note: a rule reads it as r1 (segment AD6; Codex on #4446).
        texts: set[tuple[int, str]] = set()
        for dossier_id, key, result_key, number, text, derive in session.execute(
            select(
                GateResultValue.dossier_id,
                Gate.key,
                GateResult.key,
                GateResultValue.number,
                GateResultValue.text,
                GateResult.derive,
            )
            .join(GateResult, GateResult.id == GateResultValue.gate_result_id)
            .join(Gate, Gate.id == GateResult.gate_id)
            .join(Exercise, Exercise.id == Gate.exercise_id)
            .where(mine, Gate.retired_at.is_(None))
            .order_by(GateResult.position)
        ):
            results.setdefault((dossier_id, key), []).append((result_key, number, text))
            if result_key == "r1" and number is None and derive in ("mode", "join"):
                texts.add((dossier_id, key))
        decisions = {
            (dossier_id, key): (label, how, reason, set_at)
            for dossier_id, key, label, how, reason, set_at in session.execute(
                select(
                    OutcomeDecision.dossier_id,
                    Outcome.key,
                    OutcomeValue.label,
                    OutcomeDecision.how,
                    OutcomeDecision.reason,
                    OutcomeDecision.set_at,
                )
                .join(Outcome, Outcome.id == OutcomeDecision.outcome_id)
                .join(OutcomeValue, OutcomeValue.id == OutcomeDecision.value_id)
                .join(Exercise, Exercise.id == Outcome.exercise_id)
                .where(mine, Outcome.retired_at.is_(None))
            )
        }
    finally:
        session.close()
    rows: list[stages.Row] = []
    for d in of:
        dossier_id = ids.get(d.public_id) if d.public_id else None
        going = True
        cells: dict[str, stages.Cell] = {}
        for column in columns:
            if dossier_id is None or not d.enterable:
                cells[column.key] = stages.Cell("")
                continue
            if isinstance(column, stages.Gate):
                entry = entries.get((dossier_id, column.key))
                if entry is None:
                    cells[column.key] = stages.Cell(stages.NO_STATUS if going else "")
                    continue
                entered, how, reason = entry
                held = results.get((dossier_id, column.key), [])
                head = next(((n, t) for k, n, t in held if k == "r1"), None)
                # A hand change's reason, else its headline result's text.
                note = _hand(reason) if how == "hand" and reason else (head[1] if head else "")
                cells[column.key] = stages.Cell(
                    "Entered" if entered else "Not entered",
                    note,
                    head[0] if head else None,
                    by_hand=how in _OVERRIDES,
                    extra=tuple((k, _shown(n, t)) for k, n, t in held if k != "r1"),
                    head=head[1] if head and (dossier_id, column.key) in texts else "",
                )
                continue
            decision = decisions.get((dossier_id, column.key))
            if decision is None:
                due = f"Due {column.due}" if column.due else ""
                cells[column.key] = stages.Cell("Pending", due) if going else stages.Cell("")
                going = False
                continue
            label, how, reason, set_at = decision
            # A hand change's reason, else the day it was decided.
            note = _hand(reason) if how == "hand" and reason else clock.short_at(set_at, zone)
            cells[column.key] = stages.Cell(label, note, by_hand=how in _OVERRIDES)
            going = going and label in stages.going_on(column)
        rows.append(stages.Row(d, cells))
    return tuple(rows)


#: How a Lock may say a cell was set (``models.CELL_HOW`` less the seed's).
SAVED_HOW = frozenset({"rule", "hand", "csv"})


class Refused(Exception):
    """A Lock that cannot be kept, said to the operator."""


@dataclass(frozen=True)
class Change:
    """One cell a Lock sends: its row (`stages.Dossier.key`), its column's
    key, its value as the grid shows it (*—* or *Pending* for none), and
    how it was set."""

    row: str
    key: str
    value: str
    how: str


@dataclass(frozen=True)
class Release:
    """An outcome's *Released* as a Lock sends it: on, or withdrawn; on at
    once, or at a set time on the exercise's wall clock (segment AD7A).
    ``reason`` is why one people can read is withdrawn, and ``email``
    whether to email those who could (segment AD7B)."""

    key: str
    on: bool
    opens: datetime | None = None
    reason: str = ""
    email: bool = False


#: The longest a note or a next steps text may be, in characters.
TEXT_MAX = 2000


@dataclass(frozen=True)
class Texts:
    """What an applicant reads under a result (segment AD7A, R7)."""

    note: str = ""
    next_steps: str = ""


@dataclass(frozen=True)
class TextChange:
    """An outcome's texts for one row as a Lock sends them, both whole."""

    row: str
    key: str
    texts: Texts


def _tidy(text: str) -> str:
    """A text as it is kept: its line breaks alike, no space around it."""
    return text.replace("\r\n", "\n").replace("\r", "\n").strip()


def texts_of(exercise_id: str, dossier: str = "") -> dict[tuple[str, str], Texts]:
    """Every text of an exercise's live outcomes, by Dossier ID and the
    outcome's key: for operators, and the applicant's own (`results.mine`,
    which names its ``dossier``). Kept off `stages.Cell`, which evaluators'
    pages read too."""
    session = db.new_session()
    try:
        where = Exercise.public_id == exercise_id
        return _texts(session, where & (Dossier.public_id == dossier) if dossier else where)
    finally:
        session.close()


def _texts(session: Session, where: ColumnElement[bool]) -> dict[tuple[str, str], Texts]:
    return {
        (dossier, key): Texts(note, next_steps)
        for dossier, key, note, next_steps in session.execute(
            select(Dossier.public_id, Outcome.key, OutcomeText.note, OutcomeText.next_steps)
            .join(Dossier, Dossier.id == OutcomeText.dossier_id)
            .join(Outcome, Outcome.id == OutcomeText.outcome_id)
            .join(Exercise, Exercise.id == Outcome.exercise_id)
            .where(where, Outcome.retired_at.is_(None))
        )
    }


def revision(public_id: str) -> int:
    """How many times the Dossiers grid has been saved: a page sends the
    one it opened at, and a Lock from an older one is refused (`save`)."""
    session = db.new_session()
    try:
        held = session.scalar(
            select(Exercise.dossiers_revision).where(Exercise.public_id == public_id)
        )
    finally:
        session.close()
    return held or 0


def _reached(
    columns: tuple[stages.Gate | stages.Outcome, ...], cells: dict[str, stages.Cell]
) -> frozenset[str]:
    """The columns an enterable dossier reaches with these cells: every
    one up to and including the first outcome that does not take it on."""
    out: set[str] = set()
    for column in columns:
        out.add(column.key)
        if isinstance(column, stages.Outcome):
            value = cells.get(column.key, stages.Cell("")).value
            if value not in stages.going_on(column):
                break
    return frozenset(out)


@dataclass(frozen=True)
class _Replaced:
    """A result people can read before a Lock: its dossier's ID, its
    outcome's key, its value and texts, and those the Lock leaves there."""

    dossier: str
    key: str
    was: str
    now: str
    texts: Texts
    new_texts: Texts

    @property
    def differs(self) -> bool:
        return (self.was, self.texts) != (self.now, self.new_texts)


def _open_releases(
    session: Session, exercise: Exercise, now: datetime
) -> dict[str, dict[str, datetime]]:
    """Each outcome with a release open at ``now``, by key: when it opened
    to each audience."""
    out: dict[str, dict[str, datetime]] = {}
    for r, key in session.execute(
        select(OutcomeRelease, Outcome.key)
        .join(Outcome, Outcome.id == OutcomeRelease.outcome_id)
        .where(
            Outcome.exercise_id == exercise.id,
            Outcome.retired_at.is_(None),
            OutcomeRelease.withdrawn_at.is_(None),
        )
    ):
        if not process_store.is_waiting(r, now):
            out.setdefault(key, {})[r.audience] = clock.aware(r.opens_at or r.released_at)
    return out


def _replaced(
    columns: dict[str, stages.Gate | stages.Outcome],
    rows: dict[str, stages.Row],
    after: dict[str, dict[str, stages.Cell]],
    open_now: dict[str, dict[str, datetime]],
    texts: dict[tuple[str, str], Texts],
    new_texts: dict[tuple[str, str], Texts],
) -> list[_Replaced]:
    """Every result showing in an outcome of ``open_now``, with what the
    Lock leaves in its place. Texts are applicants' to read, so changing one
    on a release that does not reach them corrects nothing."""
    out: list[_Replaced] = []
    for key in sorted(open_now):
        column = columns.get(key)
        if not isinstance(column, stages.Outcome):
            continue
        for row_key, row in rows.items():
            was = row.cells.get(key, stages.Cell("")).value
            if was in column.values and row.dossier.public_id:
                pair = (row.dossier.public_id, key)
                before = texts.get(pair, Texts())
                now = after[row_key][key].value
                read = "applicants" in open_now[key]
                then = new_texts.get(pair, before) if read else before
                out.append(_Replaced(*pair, was, now, before, then))
    return out


def _keep_replaced(
    session: Session,
    replaced: list[_Replaced],
    open_now: dict[str, dict[str, datetime]],
    gone: dict[str, str],
    reason: str,
    outcome_ids: dict[str, int],
    dossier_ids: dict[str, int],
    now: datetime,
    by: int | None,
) -> list[tuple[_Replaced, ResultChange]]:
    """Each result that stops showing, kept as it read (R4, R5), before the
    decision it is read from changes; each with its row."""
    kept: list[tuple[_Replaced, ResultChange]] = []
    if not replaced:
        return kept
    held = {
        (d.dossier_id, d.outcome_id): d
        for d in session.scalars(
            select(OutcomeDecision).where(
                OutcomeDecision.outcome_id.in_({outcome_ids[r.key] for r in replaced})
            )
        )
    }
    for r in replaced:
        decision = held.get((dossier_ids[r.dossier], outcome_ids[r.key]))
        if decision is None:
            continue
        opened = open_now[r.key]
        since = opened.get("applicants") or min(opened.values())
        withdrawn = r.key in gone or r.now == "Pending"
        row = ResultChange(
            dossier_id=decision.dossier_id,
            outcome_id=decision.outcome_id,
            value_id=decision.value_id,
            label=r.was,
            note=r.texts.note,
            next_steps=r.texts.next_steps,
            to_applicant="applicants" in opened,
            shown_from=max(since, clock.aware(decision.result_at or since)),
            shown_until=now,
            kind="withdrawn" if withdrawn else "corrected",
            reason=gone.get(r.key, reason),
            changed_by_id=by,
        )
        session.add(row)
        kept.append((r, row))
    return kept


def _keep_texts(
    session: Session, dossier_id: int, outcome_id: int, text: Texts, now: datetime, by: int | None
) -> None:
    """One outcome's texts for one dossier. The result they stand under
    became what it is ``now`` (`results.mine`), when they change."""
    held = session.scalar(
        select(OutcomeText).where(
            OutcomeText.dossier_id == dossier_id, OutcomeText.outcome_id == outcome_id
        )
    )
    if text == (Texts(held.note, held.next_steps) if held else Texts()):
        return
    if held is None:
        session.add(
            OutcomeText(
                dossier_id=dossier_id,
                outcome_id=outcome_id,
                note=text.note,
                next_steps=text.next_steps,
                set_by_id=by,
                set_at=now,
            )
        )
    elif text == Texts():
        session.delete(held)
    else:
        held.note, held.next_steps, held.set_by_id, held.set_at = (
            text.note,
            text.next_steps,
            by,
            now,
        )
    session.execute(
        update(OutcomeDecision)
        .where(OutcomeDecision.dossier_id == dossier_id, OutcomeDecision.outcome_id == outcome_id)
        .values(result_at=now)
    )


def save(
    session: Session,
    public_id: str,
    sent: int,
    changes: tuple[Change, ...],
    actor: Person | None,
    fixed: Callable[[stages.Gate], bool],
    at: datetime,
    releases: tuple[Release, ...] = (),
    release_fixed: Callable[[stages.Outcome], str] = lambda o: "",
    waiting: frozenset[str] = frozenset(),
    reason: str = "",
    texts: tuple[TextChange, ...] = (),
    email: bool = False,
) -> int:
    """A Lock's changed cells, kept in one go (segment AD2H rung 4): each
    refused, and nothing written, for a page opened before the grid's last
    save, a row or column the grid does not hold, a value its column does
    not offer, a gate ``fixed`` says is fixed, or a cell its dossier does
    not reach once the changes are made. *—* and *Pending* clear a cell.
    Each cell is dated ``at``, the one clock's day (AD-40), as the page
    dates it.

    Its ``releases`` too (rung 5): one on records a release to each of
    the audiences the outcome ``reaches``, refused while ``release_fixed``
    gives a reason or for a set time not after ``at``; one off marks them
    withdrawn, deleting nothing.
    ``waiting`` names the outcomes whose release was still to open on the
    page: one open by now is refused any change (segment AD7A).

    Its ``texts``, the note and next steps under a result (R7), are kept
    whatever the cell holds, reached or not; both blank clears them.

    A result people can already read, its texts included, is not changed or
    hidden without a reason (R4, R5): ``reason`` for the values changed, a release's own for
    its withdrawal. Each is kept as it read (`ResultChange`).

    What it emails is queued with it (segment AD7B, `notices`): a release
    opened at once, a result first decided in one already open, and, where
    ``email`` (or a withdrawal's own) asks, each applicant whose result
    changed. Audited as one
    ``cell.saved``; the new revision. Flushes."""
    now = clock.aware(at)
    # Before the table is read: a gate opened, or the exercise closed,
    # between a check below and the save would be missed.
    exercise = exercise_lock.take(session, public_id)
    if exercise is None:
        raise Refused("Not saved: that exercise is no longer on record.")
    if (no := standing.read_only(exercise)) is not None:
        raise Refused(f"Not saved. {no.message}")
    zone = exercise.timezone or clock.DEFAULT_ZONE
    plan = stages.plan_of(public_id)
    rows = {r.dossier.key: r for r in plan.rows}
    columns = {c.key: c for c in plan.columns}
    order = tuple(plan.columns)
    after = {key: dict(r.cells) for key, r in rows.items()}
    # An outcome's *—* on the page (no value) clears it, as *Pending* does
    # (cold read): the store keeps one "nothing".
    changes = tuple(
        Change(c.row, c.key, "Pending", c.how)
        if c.value == "" and isinstance(columns.get(c.key), stages.Outcome)
        else c
        for c in changes
    )
    for change in changes:
        row, column = rows.get(change.row), columns.get(change.key)
        if row is None or column is None or change.how not in SAVED_HOW:
            raise Refused("Not saved: the table has moved on. Reload to see it.")
        if not row.dossier.enterable or not row.dossier.public_id:
            raise Refused(f"Not saved: {change.row} cannot be set.")
        if isinstance(column, stages.Gate):
            if change.value not in stages.ADMITTANCE:
                raise Refused(f"Not saved: “{change.value}” is not a value of {column.label}.")
            if fixed(column):
                raise Refused(
                    f"Not saved: {column.label} is fixed, its Review Robin session has opened."
                )
        elif change.value != "Pending" and change.value not in column.values:
            raise Refused(f"Not saved: “{change.value}” is not a value of {column.label}.")
        was = after[change.row].get(change.key, stages.Cell(""))
        after[change.row][change.key] = stages.Cell(change.value, was.note, was.result)
    new_texts: dict[tuple[str, str], Texts] = {}
    for text in texts:
        row, column = rows.get(text.row), columns.get(text.key)
        if row is None or not isinstance(column, stages.Outcome):
            raise Refused("Not saved: the table has moved on. Reload to see it.")
        if not row.dossier.enterable or not row.dossier.public_id:
            raise Refused(f"Not saved: {text.row} cannot be set.")
        tidy = Texts(_tidy(text.texts.note), _tidy(text.texts.next_steps))
        if max(len(tidy.note), len(tidy.next_steps)) > TEXT_MAX:
            raise Refused(
                f"Not saved: a text of {column.label} for {text.row} is longer than"
                f" {TEXT_MAX:,} characters."
            )
        new_texts[(row.dossier.public_id, text.key)] = tidy
    for release in releases:
        outcome = columns.get(release.key)
        if not isinstance(outcome, stages.Outcome):
            raise Refused("Not saved: the table has moved on. Reload to see it.")
        why = release_fixed(outcome) if release.on else ""
        if why:
            raise Refused(f"Not saved: {outcome.label} cannot be released yet. {why}.")
        if release.on and release.opens is not None and clock.skipped(release.opens, zone):
            raise Refused(
                f"Not saved: clocks go forward over the time set for {outcome.label}, so there"
                " is no such time that day. Set another."
            )
        if release.on and release.opens is not None and clock.at_wall(release.opens, zone) <= now:
            raise Refused(
                f"Not saved: the time set for {outcome.label} has passed. Set a later one,"
                " or release it now."
            )
    for key in sorted({c.key for c in (*changes, *releases, *texts)}):
        outcome = columns[key]
        if key in waiting and isinstance(outcome, stages.Outcome) and outcome.released:
            raise Refused(
                f"Not saved: {outcome.label} has just been released, at the time set for it."
                " Reload to see the table as it is now."
            )
    open_now = _open_releases(session, exercise, now)
    gone = {
        r.key: r.reason.strip() for r in releases if r.key in open_now and (not r.on or r.opens)
    }
    for key, why in gone.items():
        if not why:
            raise Refused(
                f"Not saved: give a reason for withdrawing {columns[key].label}. Its results"
                " are released."
            )
    held_texts = _texts(session, Exercise.id == exercise.id) if open_now else {}
    replaced = _replaced(columns, rows, after, open_now, held_texts, new_texts)
    corrected = [r for r in replaced if r.key not in gone and r.differs]
    if corrected and not reason.strip():
        n = len(corrected)
        raise Refused(
            f"Not saved: this changes {n} released {'result' if n == 1 else 'results'}, which"
            " needs a reason. Reload to see the table as it is now."
        )
    for change in changes:
        if change.value in (stages.NO_STATUS, "Pending"):
            continue  # clearing never needs reaching
        if change.key not in _reached(order, after[change.row]):
            raise Refused(f"Not saved: {change.row} does not reach {columns[change.key].label}.")
    moved: CursorResult[Any] = session.execute(  # pyright: ignore[reportAssignmentType]  -- a DML result
        update(Exercise)
        .where(Exercise.id == exercise.id, Exercise.dossiers_revision == sent)
        .values(dossiers_revision=Exercise.dossiers_revision + 1)
    )
    if moved.rowcount != 1:
        raise Refused("Not saved: the table was saved since this page opened. Reload to see it.")
    gates = {
        g.key: g
        for g in session.scalars(
            select(Gate).where(Gate.exercise_id == exercise.id, Gate.retired_at.is_(None))
        )
    }
    outcomes = {
        o.key: o
        for o in session.scalars(
            select(Outcome).where(Outcome.exercise_id == exercise.id, Outcome.retired_at.is_(None))
        )
    }
    dossier_ids = {
        public_id: dossier_id
        for public_id, dossier_id in session.execute(
            select(Dossier.public_id, Dossier.id).where(Dossier.exercise_id == exercise.id)
        )
    }
    by = actor.id if actor else None
    kept_rows = _keep_replaced(
        session,
        [r for r in replaced if r.key in gone] + corrected,
        open_now,
        gone,
        reason.strip(),
        {k: o.id for k, o in outcomes.items()},
        dossier_ids,
        now,
        by,
    )
    gate_n = outcome_n = 0
    for change in changes:
        dossier_id = dossier_ids[rows[change.row].dossier.public_id]
        if change.key not in gates and change.key not in outcomes:
            # Retired on Process since the grid was read (cold read).
            raise Refused("Not saved: the table has moved on. Reload to see it.")
        if change.key in gates:
            gate_row = gates[change.key]
            entry = session.scalar(
                select(GateEntry).where(
                    GateEntry.dossier_id == dossier_id, GateEntry.gate_id == gate_row.id
                )
            )
            if change.value == stages.NO_STATUS:
                if entry is not None:
                    session.delete(entry)
            elif entry is None:
                session.add(
                    GateEntry(
                        dossier_id=dossier_id,
                        gate_id=gate_row.id,
                        entered=change.value == "Entered",
                        how=change.how,
                        reason="",
                        set_by_id=by,
                        set_at=now,
                    )
                )
            else:
                entry.entered = change.value == "Entered"
                entry.how, entry.reason, entry.set_by_id, entry.set_at = change.how, "", by, now
            gate_n += 1
            continue
        outcome_row = outcomes[change.key]
        decision = session.scalar(
            select(OutcomeDecision).where(
                OutcomeDecision.dossier_id == dossier_id,
                OutcomeDecision.outcome_id == outcome_row.id,
            )
        )
        if change.value == "Pending":
            if decision is not None:
                session.delete(decision)
            outcome_n += 1
            continue
        value_id = session.scalar(
            select(OutcomeValue.id).where(
                OutcomeValue.outcome_id == outcome_row.id,
                OutcomeValue.label == change.value,
                OutcomeValue.retired_at.is_(None),
            )
        )
        if value_id is None:
            raise Refused(f"Not saved: “{change.value}” is not a value of {outcome_row.label}.")
        if decision is None:
            session.add(
                OutcomeDecision(
                    dossier_id=dossier_id,
                    outcome_id=outcome_row.id,
                    value_id=value_id,
                    how=change.how,
                    reason="",
                    set_by_id=by,
                    set_at=now,
                    result_at=now,
                )
            )
        else:
            if decision.value_id != value_id:
                decision.result_at = now
            decision.value_id = value_id
            decision.how, decision.reason, decision.set_by_id, decision.set_at = (
                change.how,
                "",
                by,
                now,
            )
        outcome_n += 1
    session.flush()  # a decision made above is dated below too
    for (dossier, key), text in new_texts.items():
        if key not in outcomes:
            raise Refused("Not saved: the table has moved on. Reload to see it.")
        _keep_texts(session, dossier_ids[dossier], outcomes[key].id, text, now, by)
    released = withdrawn = 0
    for release in releases:
        outcome_row = outcomes.get(release.key)
        if outcome_row is None:
            raise Refused("Not saved: the table has moved on. Reload to see it.")
        held = {
            r.audience: r
            for r in session.scalars(
                select(OutcomeRelease).where(
                    OutcomeRelease.outcome_id == outcome_row.id,
                    OutcomeRelease.withdrawn_at.is_(None),
                )
            )
        }
        if not release.on:
            for r in held.values():
                r.withdrawn_at, r.reason = now, gone.get(release.key, "")
            withdrawn += bool(held)
            continue
        opens = clock.at_wall(release.opens, zone) if release.opens else None
        column = columns[release.key]
        assert isinstance(column, stages.Outcome)
        opened = False
        if opens is not None and any(not process_store.is_waiting(r, now) for r in held.values()):
            # One open, taken off and set to a time in the same Lock: hidden
            # again until then. Flushed first, as one row a pair may be live.
            for r in held.values():
                r.withdrawn_at, r.reason = now, gone.get(release.key, "")
            held = {}
            withdrawn += 1
            session.flush()
        reached = [process_store.RELEASE_AUDIENCE[a] for a in column.reaches]
        # One still waiting for an audience Process has since unticked.
        for audience in held.keys() - set(reached):
            if process_store.is_waiting(held[audience], now):
                held.pop(audience).withdrawn_at = now
        for audience in reached:
            r = held.get(audience)
            if r is None:
                opened = True
                session.add(
                    OutcomeRelease(
                        outcome_id=outcome_row.id,
                        audience=audience,
                        released_at=now,
                        released_by_id=by,
                        opens_at=opens,
                    )
                )
        # One still waiting takes its new time, every audience the same; one
        # open is left as it is.
        for r in held.values():
            if process_store.is_waiting(r, now):
                r.opens_at, r.released_at, r.released_by_id = opens, now, by
                r.notified_at = None  # set again, it emails as its prompt said
                opened = True
        released += opened
    session.flush()
    from applydesk import notices  # it reads the process store, as this does

    for key in gone:
        notices.withdrawn(session, exercise, key)
    asked = {r.key for r in releases if r.email}
    queued = notices.changed(
        session,
        exercise,
        [
            notices.Changed(
                row,
                r.key,
                showing=row.kind == "corrected",
                email=r.key in asked if r.key in gone else email,
            )
            for r, row in kept_rows
        ],
    )
    first: dict[int, set[int]] = {}
    for change in changes:
        column = columns[change.key]
        if change.key in open_now and change.key not in gone and isinstance(column, stages.Outcome):
            was = rows[change.row].cells.get(change.key, stages.Cell("")).value
            if was not in column.values and change.value in column.values:
                dossier_id = dossier_ids[rows[change.row].dossier.public_id]
                first.setdefault(outcomes[change.key].id, set()).add(dossier_id)
    queued += notices.decided(session, exercise, first)
    queued += notices.opened(session, exercise, now)
    audit.write_event(
        session,
        event_type="cell.saved",
        actor=actor,
        exercise=exercise,
        payload=audit.counts(
            gates=gate_n,
            outcomes=outcome_n,
            released=released,
            withdrawn=withdrawn,
            corrected=len(corrected),
            texts=len(new_texts),
            emails=queued,
        ),
    )
    if gate_n:
        # Segment AD2P (ruling 82): a dossier entered or taken off a gate
        # touches its pairs, refilled in this transaction.
        from applydesk import pairs  # it reads this module's entries

        pairs.reconcile(session, exercise, actor)
    return sent + 1
