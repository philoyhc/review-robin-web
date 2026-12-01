"""The Dossiers grid's cells, kept (segment AD2H; AD-58): a dossier's entry
at a gate (``gate_entry``), a gate's finished results for it
(``gate_result_value``), and its value at an outcome (``outcome_decision``),
each with how it was set, by whom and when. A cell with no row is *—* at a
gate and *Pending* at an outcome.

The seed records each sample's cells here once (rung 2), storing its
timeline first, as Process would, so each cell names its gate or outcome by
FK (author, 2026-12-01). The readers move to these rows at rung 3.
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from applydesk import audit, process_store, sample_data, stages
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
    dossier_ids = dict(
        session.execute(
            select(Application.public_id, Dossier.id)
            .join(Dossier, Dossier.application_id == Application.id)
            .where(Application.exercise_id == exercise.id, Dossier.retired_at.is_(None))
        )
        .tuples()
        .all()
    )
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
                found = (("r1", cell.result),) if cell.result is not None else ()
                for result_key, value in (*found, *cell.extra):
                    result = results.get((gate.id, result_key))
                    if result is None:
                        continue
                    number = value if isinstance(value, float) else _number(str(value))
                    session.add(
                        GateResultValue(
                            dossier_id=dossier_id,
                            gate_result_id=result.id,
                            number=number,
                            text="" if number is not None else str(value),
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
