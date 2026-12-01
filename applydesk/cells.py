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

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from applydesk import audit, clock, db, process_store, sample_data, stages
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
    OutcomeValue,
    Person,
)

#: A hand-set cell's note, as the samples write it: its reason follows.
_HAND = "Set by hand: "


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
    for column in (c for st in timeline for c in st.columns):
        if not isinstance(column, stages.Outcome) or not column.released:
            continue
        _, _, to = column.released.partition(" · to ")
        when = column.due_at.replace(tzinfo=UTC) if column.due_at else datetime.now(UTC)
        for audience in to.split(" and "):
            session.add(
                OutcomeRelease(
                    outcome_id=outcomes[column.key].id,
                    audience=audience.strip(),
                    released_at=when,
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
                        set_at=when.replace(tzinfo=UTC) if when else now,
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
        for dossier_id, key, result_key, number, text in session.execute(
            select(
                GateResultValue.dossier_id,
                Gate.key,
                GateResult.key,
                GateResultValue.number,
                GateResultValue.text,
            )
            .join(GateResult, GateResult.id == GateResultValue.gate_result_id)
            .join(Gate, Gate.id == GateResult.gate_id)
            .join(Exercise, Exercise.id == Gate.exercise_id)
            .where(mine, Gate.retired_at.is_(None))
            .order_by(GateResult.position)
        ):
            results.setdefault((dossier_id, key), []).append((result_key, number, text))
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
                note = _hand(reason) if how == "hand" else (head[1] if head else "")
                cells[column.key] = stages.Cell(
                    "Entered" if entered else "Not entered",
                    note,
                    head[0] if head else None,
                    by_hand=how == "hand",
                    extra=tuple((k, _shown(n, t)) for k, n, t in held if k != "r1"),
                )
                continue
            decision = decisions.get((dossier_id, column.key))
            if decision is None:
                due = f"Due {column.due}" if column.due else ""
                cells[column.key] = stages.Cell("Pending", due) if going else stages.Cell("")
                going = False
                continue
            label, how, reason, set_at = decision
            note = _hand(reason) if how == "hand" else clock.short(set_at)
            cells[column.key] = stages.Cell(label, note, by_hand=how == "hand")
            going = going and label in stages.going_on(column)
        rows.append(stages.Row(d, cells))
    return tuple(rows)
