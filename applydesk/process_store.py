"""An exercise's timeline in the database (segment AD2C): loaded into the
dataclasses the pages read (`applydesk/stages.py`), and saved whole from
them, replacing the draft (ruling 23).

A save runs under the exercise's row lock, guarded by
``exercise.process_revision`` (ruling 74, as Details is): a page opened
before another save is refused, never merged. Gates, outcomes and stages
keep their keys across saves (ruling 37); a key the snapshot drops is
retired with its row, never reused. A rule naming a gate, result or
outcome the snapshot drops is refused, the rule and the target named
(AD-62), as is a gate's rule reading a gate. What the Outline flags
instead (a value not among a list's options, an outcome read before it
is decided) is saved as left, and flagged again (``stages.rule_problems``).

Outcome values are rows keyed per outcome (AD-57): rules store their
keys, and a value keeps its key while its label stands. The Process page
edits an outcome's values as one list of labels, so a renamed label is a
new value (a new key) and the old one is retired; a rule still naming the
old label is flagged until edited (``stages.rule_problems``). Carrying a
value's key through a rename waits on a values editor that holds keys
(Codex on #4154). The pages keep reading labels, which load and save
translate. A sample gate's fields and sources, read by
``stages.fields_of`` and ``stages.sources_of`` until edited, are saved as
rows of their own.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any, cast
from zoneinfo import ZoneInfo

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from applydesk import (
    audit,
    changes,
    clock,
    db,
    dossiers,
    exercise_lock,
    form_store,
    sample_data,
    stages,
    standing,
)

if TYPE_CHECKING:
    from applydesk.dossier_fields import Field as DossierField
from applydesk.models import (
    RR_OPENED,
    Exercise,
    GateField,
    GateResult,
    GateSource,
    Outcome,
    OutcomeRelease,
    OutcomeValue,
    OutcomeWeight,
    Person,
)
from applydesk.models import Gate as GateRow
from applydesk.models import Stage as StageRow

#: Rule conditions that read a gate: an outcome's alone (a gate never
#: reads a gate, ruling 13).
GATE_READS = frozenset({"res", "ent", "comb", "top"})


class Refused(Exception):
    """A save that cannot be kept, said to the operator; ``key`` names it."""

    def __init__(self, message: str, key: str = "refused") -> None:
        super().__init__(message)
        self.key = key


def _now() -> datetime:
    return datetime.now(UTC)


def _exercise(session: Session, public_id: str, *, lock: bool = False) -> Exercise:
    found = (
        exercise_lock.take(session, public_id)
        if lock
        else session.scalar(
            select(Exercise).where(Exercise.public_id == public_id, Exercise.deleted_at.is_(None))
        )
    )
    if found is None:
        raise Refused("That exercise is no longer on record.", key="gone")
    return found


# --- Rules as JSON (AD-62) -------------------------------------------------

Cond = tuple[str, str, str, str]


def _value_in(value: str, keys: dict[str, str]) -> Any:
    """An outcome value as stored: its key where it is one of the
    outcome's values, else the text as left (the Outline flags it)."""
    return {"value": keys[value]} if value in keys else value


def _value_out(stored: Any, labels: dict[str, str]) -> str:
    if isinstance(stored, dict):
        return labels.get(str(cast(dict[str, Any], stored).get("value", "")), "")
    return str(stored)


def rule_json(
    rule: stages.Rule | None,
    own: dict[str, str],
    values: dict[str, dict[str, str]],
) -> dict[str, Any] | None:
    """``rule`` as stored: each branch's conditions and value, and the
    value otherwise. ``own`` maps the column's own values (an outcome's)
    label to key; ``values`` every outcome's, for an ``out`` condition."""
    if rule is None:
        return None

    def cond(c: Cond) -> list[Any]:
        kind, key, op, value = c
        if kind == "out":
            return [kind, key, op, _value_in(value, values.get(key, {}))]
        return [kind, key, op, value]

    return {
        "branches": [
            {"when": [cond(c) for c in when], "then": _value_in(then, own)}
            for when, then in rule.branches
        ],
        "otherwise": _value_in(rule.otherwise, own),
    }


def rule_of(
    data: dict[str, Any] | None,
    own: dict[str, str],
    values: dict[str, dict[str, str]],
) -> stages.Rule | None:
    """The stored rule as the pages read it: values back to labels."""
    if not data:
        return None

    def cond(c: list[Any]) -> Cond:
        kind, key, op, value = (c + ["", "", "", ""])[:4]
        if kind == "out":
            return (str(kind), str(key), str(op), _value_out(value, values.get(str(key), {})))
        return (str(kind), str(key), str(op), str(value))

    branches = [
        (tuple(cond(list(c)) for c in b.get("when", [])), _value_out(b.get("then", ""), own))
        for b in cast(list[dict[str, Any]], data.get("branches", []))
    ]
    if not branches:
        return None
    first_when, first_then = branches[0]
    return stages.Rule(
        first_when, first_then, _value_out(data.get("otherwise", ""), own), tuple(branches[1:])
    )


def check_references(
    built: tuple[stages.Stage, ...], questions: dict[str, sample_data.ListQuestion]
) -> None:
    """Refuse a rule naming what the snapshot does not hold (AD-62), a
    question the form no longer asks as a List question (``questions``,
    by key: segment AD2D), or a gate's rule reading a gate; other
    problems are the Outline's."""
    plan = stages.Plan(built, ())
    cols = {c.key: c for c in plan.columns}
    for column in plan.columns:
        rule = column.rule
        name = column.label or ("Gate" if isinstance(column, stages.Gate) else "Outcome")
        # An outcome's weights are checked whether or not it has a rule
        # (Codex on #4154).
        for when, _ in rule.branches if rule else ():
            for kind, key, _op, _value in when:
                if kind in GATE_READS and isinstance(column, stages.Gate):
                    raise Refused(
                        f"{name}'s rule reads a gate: a gate's rule may not.", key="rule_scope"
                    )
                if kind == "form" and key not in questions and key.startswith("d"):
                    raise Refused(
                        f"{name}'s rule reads a dossier field no longer kept as a"
                        " choose-one List field.",
                        key="rule_target",
                    )
                if kind == "form" and key not in questions:
                    raise Refused(
                        f"{name}'s rule reads a question the form no longer asks as a"
                        " choose-one List question.",
                        key="rule_target",
                    )
                if kind == "out" and not isinstance(cols.get(key), stages.Outcome):
                    raise Refused(
                        f"{name}'s rule reads an outcome no longer in the process.",
                        key="rule_target",
                    )
                if kind in ("res", "top", "ent"):
                    gate, result = (
                        stages.result_of(plan, key) if kind != "ent" else (cols.get(key), None)
                    )
                    if not isinstance(gate, stages.Gate):
                        raise Refused(
                            f"{name}'s rule reads a gate no longer in the process.",
                            key="rule_target",
                        )
                    if kind != "ent" and result is None:
                        raise Refused(
                            f"{name}'s rule reads a result no longer on {gate.label}.",
                            key="rule_target",
                        )
        if isinstance(column, stages.Outcome):
            for key, _weight in column.weights:
                gate, result = stages.result_of(plan, key)
                if gate is None:
                    raise Refused(
                        f"{name} weighs a gate no longer in the process.", key="rule_target"
                    )
                if result is None:
                    raise Refused(
                        f"{name} weighs a result no longer on {gate.label}.", key="rule_target"
                    )


# --- Load ------------------------------------------------------------------


@dataclass(frozen=True)
class Stored:
    """An exercise's saved timeline, as the pages read it, and the
    revision a save names."""

    stages: tuple[stages.Stage, ...]
    revision: int


def _live[T](rows: list[T]) -> list[T]:
    return [r for r in rows if getattr(r, "retired_at", None) is None]


def load(session: Session, public_id: str) -> Stored | None:
    """The timeline Process last saved, else None (never saved: the pages
    keep the sample's, or a new exercise's single stage)."""
    exercise = session.scalar(select(Exercise).where(Exercise.public_id == public_id))
    if exercise is None or exercise.process_revision < 1:
        return None
    rows = _live(
        list(
            session.scalars(
                select(StageRow)
                .where(StageRow.exercise_id == exercise.id)
                .order_by(StageRow.position)
            )
        )
    )
    gates = _live(
        list(
            session.scalars(
                select(GateRow).where(GateRow.exercise_id == exercise.id).order_by(GateRow.position)
            )
        )
    )
    outcomes = _live(
        list(session.scalars(select(Outcome).where(Outcome.exercise_id == exercise.id)))
    )
    gate_ids = [g.id for g in gates]
    outcome_ids = [o.id for o in outcomes]
    fields = _live(
        list(
            session.scalars(
                select(GateField)
                .where(GateField.gate_id.in_(gate_ids))
                .order_by(GateField.position)
            )
        )
    )
    results = _live(
        list(
            session.scalars(
                select(GateResult)
                .where(GateResult.gate_id.in_(gate_ids))
                .order_by(GateResult.position)
            )
        )
    )
    sources = list(
        session.scalars(
            select(GateSource).where(GateSource.gate_id.in_(gate_ids)).order_by(GateSource.rank)
        )
    )
    values = _live(
        list(
            session.scalars(
                select(OutcomeValue)
                .where(OutcomeValue.outcome_id.in_(outcome_ids))
                .order_by(OutcomeValue.position)
            )
        )
    )
    weights = list(
        session.scalars(select(OutcomeWeight).where(OutcomeWeight.outcome_id.in_(outcome_ids)))
    )
    released, waiting = _releases(session, outcome_ids, exercise)
    gate_key = {g.id: g.key for g in gates}
    value_labels: dict[int, dict[str, str]] = {}
    for v in values:
        value_labels.setdefault(v.outcome_id, {})[v.key] = v.label
    by_outcome_key = {o.key: value_labels.get(o.id, {}) for o in outcomes}
    field_by_id = {f.id: f for f in fields}

    def field_def(f: GateField) -> stages.Field:
        return stages.Field(f.type, f.min, f.max, f.step, f.options, f.scale, f.scale_labels)

    def gate_of(g: GateRow, number: int) -> stages.Gate:
        own_fields = tuple(
            stages.ResponseField(f.key, f.label, field_def(f), f.required, f.help)
            for f in fields
            if f.gate_id == g.id
        )
        own_results: list[stages.GateResult] = []
        for r in (r for r in results if r.gate_id == g.id):
            src = field_by_id.get(r.field_id) if r.field_id is not None else None
            own_results.append(
                stages.GateResult(
                    r.key,
                    r.name,
                    field_def(src) if src else stages.Field(),
                    r.derive,
                    r.value,
                    r.at_least,
                    src.key if src else "",
                    r.ignore_zero,
                )
            )
        total = (
            stages.Total(g.total_min or 0, g.total_max or 0)
            if g.total_min is not None or g.total_max is not None
            else None
        )
        return stages.Gate(
            g.key,
            number,
            g.label,
            g.via,
            tuple(own_results),
            rule_of(g.rule, {}, by_outcome_key),
            sources=tuple(
                stages.Source(s.kind, s.ref, s.min, s.max, s.all_members)
                for s in sources
                if s.gate_id == g.id
            ),
            total=total,
            mode=g.mode,
            description=g.description,
            confidential=g.confidential,
            fields=own_fields,
            when=_dates(g.review_from, g.review_to),
            shown=g.shown,
            own_fields=True,
        )

    def outcome_of(o: Outcome, number: int, on: datetime | None) -> stages.Outcome:
        own = value_labels.get(o.id, {})
        return stages.Outcome(
            o.key,
            number,
            o.label,
            tuple(own.values()),
            # Its one date is its stage's (segment AD2Z).
            _naive(on),
            released.get(o.id, ""),
            tuple(
                (gate_key[w.gate_id] + (f".{w.result_key}" if w.result_key else ""), w.weight)
                for w in weights
                if w.outcome_id == o.id
            ),
            rule_of(o.rule, own, by_outcome_key),
            value_keys=tuple(own.keys()),
            opens=clock.day_and_time(waiting[o.id], exercise.timezone) if o.id in waiting else "",
            opens_at=(clock.wall(zone, at=waiting[o.id]) if o.id in waiting else None),
            reaches=("Applicants",) * o.reaches_applicants + ("Evaluators",) * o.reaches_evaluators,
        )

    zone = exercise.timezone or sample_data.DEFAULT_TIMEZONE
    built: list[stages.Stage] = []
    gates_n = outcomes_n = 0
    for st in rows:
        columns: list[stages.Gate | stages.Outcome] = []
        for g in (g for g in gates if g.stage_id == st.id):
            gates_n += 1
            columns.append(gate_of(g, gates_n))
        for o in (o for o in outcomes if o.stage_id == st.id):
            outcomes_n += 1
            columns.append(outcome_of(o, outcomes_n, st.ends_at))
        # Segment AD2Z: an outcome's stage is a milestone on its one date;
        # Create dossiers' has none.
        if st.kind == "outcome":
            ends = _naive(st.ends_at)
            when = stages.on(ends) if ends else None
        elif st.kind == "candidates":
            when = None
        else:
            when = _dates(st.starts_at, st.ends_at)
        built.append(
            stages.Stage(
                st.position,
                st.name or "",
                when,
                tuple(columns),
                st.kind == "form",
                "Published" if st.status == "published" else "Draft",
                st.shown,
                key=st.key,
                candidates=st.kind == "candidates",
            )
        )
    return Stored(tuple(built), exercise.process_revision)


def _naive(at: datetime | None) -> datetime | None:
    """A stored time as the pages hold it: the exercise's wall clock,
    without a zone (``stages.StageDates``, segment AD1K)."""
    # Read back in UTC first: a timestamptz comes back in the database
    # session's zone (the cold read on rungs 2-5).
    if at is None:
        return None
    return at.astimezone(UTC).replace(tzinfo=None) if at.tzinfo else at


def _stored(at: datetime | None) -> datetime | None:
    return at.replace(tzinfo=UTC) if at is not None and at.tzinfo is None else at


def _dates(start: datetime | None, end: datetime | None) -> stages.StageDates | None:
    if start is None or end is None:
        return None
    return stages.StageDates(_naive(start) or start, _naive(end) or end)


def stored_stages(public_id: str) -> tuple[stages.Stage, ...] | None:
    """The stages Process last saved for the exercise, read in a session of
    its own (``stages.plan_of``, which no route hands a session); None if
    never saved."""
    session = db.new_session()
    try:
        found = load(session, public_id)
    finally:
        session.close()
    return found.stages if found is not None else None


def revision(public_id: str) -> int:
    """How many times Process has saved the exercise: a page sends the one
    it opened at, and a save from an older one is refused (``save``)."""
    session = db.new_session()
    try:
        held = session.scalar(
            select(Exercise.process_revision).where(Exercise.public_id == public_id)
        )
    finally:
        session.close()
    return held or 0


# --- Save ------------------------------------------------------------------


def taken_keys(session: Session, public_id: str) -> frozenset[str]:
    """Every gate, outcome and stage key the exercise has ever held, retired
    ones too, and a sample's own (its cells are keyed by them until AD2F
    stores cells, so a new gate must not take one): a new key is minted
    past them (ruling 37)."""
    keys: set[str] = set(stages.sample_keys(public_id))
    exercise = session.scalar(select(Exercise).where(Exercise.public_id == public_id))
    if exercise is None:
        return frozenset(keys)
    for model in (StageRow, GateRow, Outcome):
        keys |= set(session.scalars(select(model.key).where(model.exercise_id == exercise.id)))
    return frozenset(keys)


def _normalized(public_id: str, gate: stages.Gate) -> stages.Gate:
    """A gate as stored: its fields and sources its own (a sample gate's,
    read by ``fields_of`` and ``sources_of``, become rows), each result
    naming its field by key."""
    fields = stages.fields_of(gate)
    results: list[stages.GateResult] = []
    for r in gate.results:
        source = stages.source_field(gate, r)
        results.append(
            stages.GateResult(
                r.key,
                r.name,
                r.field,
                r.derive,
                r.value,
                r.at_least,
                source.key if source else "",
                r.ignore_zero,
            )
        )
    sources, total = stages.sources_of(public_id, gate)
    if not gate.sources:
        # A sample gate naming only a panel reads it whole (ruling 62).
        sources = tuple(
            stages.Source(s.kind, s.ref, s.min, s.max, s.all_members or s.kind == "panel")
            for s in sources
        )
    return stages.Gate(
        gate.key,
        gate.number,
        gate.label,
        gate.via,
        tuple(results),
        gate.rule,
        sources=gate.sources or sources,
        total=gate.total or (total if sources else None),
        mode=gate.mode,
        description=gate.description,
        confidential=gate.confidential,
        fields=fields,
        when=gate.when,
        shown=gate.shown,
        own_fields=True,
    )


def _check(built: tuple[stages.Stage, ...], questions: dict[str, sample_data.ListQuestion]) -> None:
    if not built:
        raise Refused("A process has at least one stage.", key="no_stage")
    shape = stages.problems(built)
    if shape:
        raise Refused(shape[0], key="shape")
    for st in built:
        spans = [st.when] + [c.when for c in st.columns if isinstance(c, stages.Gate)]
        if any(s is not None and not s.valid for s in spans):
            raise Refused(f"{st.label} has dates ending before they start.", key="dates")
    keys = [c.key for st in built for c in st.columns]
    if len(set(keys)) < len(keys):
        raise Refused("Two gates or outcomes share a key.", key="keys")
    stage_keys = [st.key for st in built if st.key]
    if len(set(stage_keys)) < len(stage_keys):
        raise Refused("Two stages share a key.", key="keys")
    # A value is keyed by its label (AD-57): two alike would be one row
    # (Codex on #4154).
    for c in (c for st in built for c in st.columns if isinstance(c, stages.Outcome)):
        twice = next((v for i, v in enumerate(c.values) if v in c.values[:i]), None)
        if twice is not None:
            name = c.label or "An outcome"
            raise Refused(f"{name} has two values called \u201c{twice}\u201d.", key="values")
    check_references(built, questions)


def _changed_locked(row: StageRow, st: stages.Stage, gate_rows: dict[str, GateRow]) -> bool:
    """Whether what the page locks on a published stage differs in the
    snapshot: its name, its start and whether candidates see it, or one of
    its gates (Codex on #4321). Its end stays editable, an extension keeping
    it open (ruling 35). An outcome's stage and Create dossiers' store no
    start (segment AD2Z)."""
    dated = st.kind not in ("outcome", "candidates")
    starts = _stored(st.when.start) if st.when and dated else None
    gates_shown = any(
        held.shown != c.shown
        for c in st.columns
        if isinstance(c, stages.Gate)
        and (held := gate_rows.get(c.key)) is not None
        and held.stage_id == row.id
    )
    return (
        (row.name or "") != (st.name or "")
        # A stage whose kind changes is refused as such (`_refuse_fixed`).
        or (row.kind == st.kind and _naive(row.starts_at) != _naive(starts))
        or row.shown != (st.shown and st.kind != "candidates")  # never shown (AD2Z)
        or gates_shown
    )


def _adds_to(
    row: StageRow,
    st: stages.Stage,
    gate_rows: dict[str, GateRow],
    outcome_rows: dict[str, Outcome],
) -> bool:
    """Whether the snapshot puts on a published stage a gate, an outcome or
    the form it did not hold: the page disables its adds (ruling 35)."""
    if st.form and row.kind != "form":
        return True
    for c in st.columns:
        held = gate_rows.get(c.key) if isinstance(c, stages.Gate) else outcome_rows.get(c.key)
        if held is not None and held.retired_at is not None:
            continue  # a retired key brought back: refused as such below
        if held is None or held.stage_id != row.id:
            return True
    return False


def _reorders(row: StageRow, st: stages.Stage, gate_rows: dict[str, GateRow]) -> bool:
    """Whether the snapshot reorders the gates a published stage holds: the
    page keeps its items in place (ruling 84, segment AD2I)."""
    held = sorted(
        (g for g in gate_rows.values() if g.stage_id == row.id and g.retired_at is None),
        key=lambda g: g.position,
    )
    kept = {g.key for g in held}
    sent = [c.key for c in st.columns if isinstance(c, stages.Gate) and c.key in kept]
    return sent != [g.key for g in held if g.key in sent]


@dataclass(frozen=True)
class _Settings:
    """How one timeline's gates and outcomes read, for `_refuse_fixed`: its
    plan, each outcome's value keys by label, and the exercise's panels."""

    public_id: str
    plan: stages.Plan
    values: dict[str, dict[str, str]]
    pools: dict[str, sample_data.Pool]

    def of(self, c: stages.Gate | stages.Outcome) -> tuple[object, ...]:
        """What the page fixes on ``c`` once its stage is published: all but
        its dates (`_start_changed`), whether candidates see it and its place, each read as the
        page draws it, so a save changing none of it compares equal: a
        value by its key, a field by its type's own settings, a source and
        the Total as the panels give them, the weights in scope."""
        rule = rule_json(c.rule, self.values.get(c.key, {}), self.values)
        if isinstance(c, stages.Outcome):
            keys = self.values.get(c.key, {})
            rows = stages.weight_rows(self.plan, c)
            # Weighed ones, in any order: a gate's place is not its weight.
            weighed = tuple(sorted(r for r in rows if r[1])) if len(rows) > 1 else ()
            return (
                c.label,
                tuple((keys.get(v, ""), v) for v in c.values),
                weighed,  # one result alone is not weighed
                rule,
                c.reaches,
            )
        gate = _normalized(self.public_id, c)
        return (
            gate.label,
            gate.via,
            gate.description,
            gate.confidential,
            gate.mode,
            tuple((f.key, f.label, _typed(f.field), f.required, f.help) for f in gate.fields),
            tuple(
                (
                    r.key,
                    r.name,
                    r.source,
                    r.derive if r.source else "",
                    r.value if r.source and r.derive == "share" else "",
                    r.at_least,
                    r.ignore_zero,
                )
                for r in gate.results
            ),
            stages.sources_of(self.public_id, gate, self.pools),
            rule,
        )


def _start_changed(
    was: stages.Gate, now: stages.Gate, st: stages.Stage, after: stages.Stage, *, opened: bool
) -> bool:
    """Whether a gate's start is not the one it had: its own, or its
    stage's where it has none. An ``opened`` gate in a draft stage is asked
    only where it has its own before and after: left alone in its stage it
    takes the stage's dates, which stay open there."""
    old = was.when.start if was.when else None
    new = now.when.start if now.when else None
    if opened:
        return old is not None and new is not None and old != new
    return (old or (st.when.start if st.when else None)) != (
        new or (after.when.start if after.when else None)
    )


def _typed(f: stages.Field) -> tuple[str, ...]:
    """A field's definition, its type's own settings alone."""
    if f.type in ("integer", "decimal"):
        scale = f.scale_labels if f.scale else ""
        return (f.type, f.min, f.max, f.step, str(f.scale), scale)
    return (f.type, f.max if f.type == "string" else f.options)


def _refuse_live_values(
    session: Session,
    exercise: Exercise,
    built: tuple[stages.Stage, ...],
    outcome_keys: dict[str, dict[str, str]],
) -> None:
    """Refuse ``built`` where an outcome released, or waiting to open, loses,
    renames or reorders a value, or is itself removed (segment AD7A, R6):
    what people read is not changed from a setup page. One may be added
    after those it has."""
    held: dict[str, list[tuple[str, str]]] = {}
    names: dict[str, str] = {}
    for key, name, value_key, label in session.execute(
        select(Outcome.key, Outcome.label, OutcomeValue.key, OutcomeValue.label)
        .join(OutcomeValue, OutcomeValue.outcome_id == Outcome.id)
        .where(
            Outcome.exercise_id == exercise.id,
            Outcome.retired_at.is_(None),
            OutcomeValue.retired_at.is_(None),
            select(OutcomeRelease.id)
            .where(OutcomeRelease.outcome_id == Outcome.id, OutcomeRelease.withdrawn_at.is_(None))
            .exists(),
        )
        .order_by(OutcomeValue.position)
    ):
        held.setdefault(key, []).append((value_key, label))
        names[key] = name or "An outcome"
    sent = {c.key: c for st in built for c in st.columns if isinstance(c, stages.Outcome)}
    for key, values in held.items():
        after = sent.get(key)
        if after is None:
            raise Refused(
                f"{names[key]} is released: withdraw its release on Dossiers before removing it.",
                key="released",
            )
        kept = [(outcome_keys[key][v], v) for v in after.values]
        if kept[: len(values)] != values:
            raise Refused(
                f"{names[key]} is released: withdraw its release on Dossiers before renaming,"
                " removing or reordering its values.",
                key="released",
            )


def _refuse_fixed(
    public_id: str,
    held: tuple[stages.Stage, ...],
    built: tuple[stages.Stage, ...],
    outcome_keys: dict[str, dict[str, str]],
    opened: set[str],
) -> None:
    """Refuse ``built`` where it takes an item off a stage published before
    and after it, or changes a setting the page fixes there (ruling 35;
    FA2). A gate in ``opened`` keeps its settings whatever its stage's
    status (ruling 29). ``held`` is the timeline as stored."""
    before = {st.key: st for st in held}
    published = {
        st.key
        for st in built
        if st.status == "Published" and st.key in before and before[st.key].status == "Published"
    }
    if not published and not opened:
        return
    pools = sample_data.panel_pools(public_id)
    # Labels and keys as a save would keep them (`form_keyed`).
    was = _Settings(
        public_id,
        stages.Plan(stages.form_keyed(held, public_id), ()),
        {
            # A value the save removes reads as its label, as the rules
            # naming it then do on both sides.
            c.key: {
                v: k
                for v, k in zip(c.values, c.value_keys, strict=True)
                if k in outcome_keys.get(c.key, {}).values()
            }
            for st in held
            for c in st.columns
            if isinstance(c, stages.Outcome)
        },
        pools,
    )
    now = _Settings(public_id, stages.Plan(built, ()), outcome_keys, pools)
    sent = {c.key: c for c in now.plan.columns}
    for st in was.plan.stages:
        after = next((s for s in built if s.key == st.key), None)
        fixed = st.key in published
        if (
            fixed
            and after is not None
            and (st.form, st.candidates) != (after.form, after.candidates)
        ):
            raise Refused(
                f"{st.label} is published: revert it to draft and save before changing its kind.",
                key="published",
            )
        kept = {c.key for c in after.columns} if after else set[str]()
        for c in st.columns:
            name = c.label or ("A gate" if isinstance(c, stages.Gate) else "An outcome")
            if fixed and c.key not in kept:
                raise Refused(
                    f"{st.label} is published: revert it to draft and save before removing {name}.",
                    key="published",
                )
            if c.key not in sent or not (fixed or c.key in opened):
                continue
            held_in = next(s for s in built if any(x.key == c.key for x in s.columns))
            other = sent[c.key]
            changed = was.of(c) != now.of(other) or (
                isinstance(c, stages.Gate)
                and isinstance(other, stages.Gate)
                and _start_changed(c, other, st, held_in, opened=not fixed)
            )
            if changed and c.key in opened:
                raise Refused(
                    f"{name}'s Review Robin session has opened: its settings stay as they were"
                    " sent.",
                    key="opened",
                )
            if changed:
                raise Refused(
                    f"{st.label} is published: revert it to draft and save before changing"
                    f" {name}'s settings.",
                    key="published",
                )


def _refuse_fixed_sends(
    session: Session,
    public_id: str,
    held: tuple[stages.Stage, ...],
    built: tuple[stages.Stage, ...],
    sends: frozenset[tuple[str, str]],
) -> None:
    """Refuse a change to the emails a published stage's form or outcome
    sends: the page fixes their ticks too (ruling 35; FA2)."""
    from applydesk import email_store, workflow  # workflow reads this module

    kept = email_store.sends(session, public_id)
    before = {st.key: st for st in held}
    for st in built:
        old = before.get(st.key)
        if old is None or "Draft" in (old.status, st.status):
            continue
        items = {c.key for c in st.columns if isinstance(c, stages.Outcome)}
        if st.form:
            items |= {"receipt", "reminder"}
        was = {
            (item, to)
            for item in items
            for to in (workflow.APPLICANTS, workflow.EVALUATORS)
            if ((item, to) in kept if kept is not None else workflow.sends(public_id, item, to))
        }
        if was != {pair for pair in sends if pair[0] in items}:
            raise Refused(
                f"{st.label} is published: revert it to draft and save before changing the"
                " emails it sends.",
                key="published",
            )


def _upsert[R: (StageRow, GateRow, Outcome, GateField, GateResult, OutcomeValue)](
    session: Session,
    existing: dict[str, R],
    key: str,
    make: type[R],
    *,
    revive: bool = False,
    **values: Any,
) -> R:
    """The row under ``key``, made or updated. A stage's, gate's or
    outcome's key is never given again (ruling 37: a link to it must not
    reach something new), so a retired one is refused. A gate's field or
    result is part of its gate: nothing outside the snapshot names it, the
    rules and weights that do are checked at save, and the page mints the
    lowest free key, so a retired one is revived (the cold read on rungs
    2-5: refusing it left Process unsaveable)."""
    row = existing.get(key)
    if row is None:
        row = make(key=key, **values)
        session.add(row)
    else:
        if row.retired_at is not None:
            if not revive:
                raise Refused(f"The key {key} belonged to something removed.", key="keys")
            row.retired_at = None
        for name, value in values.items():
            setattr(row, name, value)
    return row


def _retire_missing[R: (StageRow, GateRow, Outcome, GateField, GateResult, OutcomeValue)](
    existing: dict[str, R], kept: set[str], at: datetime
) -> int:
    gone = 0
    for key, row in existing.items():
        if key not in kept and row.retired_at is None:
            row.retired_at = at
            gone += 1
    return gone


#: The audiences a release names, in the order a line says them.
_AUDIENCES = ("applicants", "reviewers")

#: Process's audiences (``workflow.APPLICANTS`` / ``EVALUATORS``) as a
#: release row names them.
RELEASE_AUDIENCE = {"Applicants": "applicants", "Evaluators": "reviewers"}


def is_waiting(release: OutcomeRelease, now: datetime) -> bool:
    """Whether a release has yet to open at ``now`` (segment AD7A)."""
    return release.opens_at is not None and clock.aware(release.opens_at) > now


def _releases(
    session: Session, outcome_ids: list[int], exercise: Exercise
) -> tuple[dict[int, str], dict[int, datetime]]:
    """Each released outcome's line, "6 Nov · to applicants", from its live
    releases (segment AD2H): the first day, then each audience; one
    withdrawn is not read. And when each still to open will (segment AD7A),
    asked of the clock at each read, so nothing runs at that time."""
    rows = session.scalars(
        select(OutcomeRelease).where(
            OutcomeRelease.outcome_id.in_(outcome_ids), OutcomeRelease.withdrawn_at.is_(None)
        )
    )
    zone = exercise.timezone
    now = clock.moment(
        zone or sample_data.DEFAULT_TIMEZONE, sample=sample_data.is_sample(exercise.public_id)
    )
    first: dict[int, datetime] = {}
    to: dict[int, set[str]] = {}
    waiting: dict[int, datetime] = {}
    for r in rows:
        when = clock.aware(r.opens_at or r.released_at)
        if is_waiting(r, now):
            waiting[r.outcome_id] = min(when, waiting.get(r.outcome_id, when))
            continue
        first[r.outcome_id] = min(when, first.get(r.outcome_id, when))
        to.setdefault(r.outcome_id, set()).add(r.audience)
    lines = {
        o: f"{clock.short_at(when, zone)} · to {' and '.join(a for a in _AUDIENCES if a in to[o])}"
        for o, when in first.items()
    }
    return lines, {o: when for o, when in waiting.items() if o not in lines}


def _follow_ticks(
    session: Session, exercise: Exercise, outcome: Outcome, reaches: tuple[str, ...]
) -> None:
    """A release still to open, made to reach whom Process now ticks (segment
    AD7A, R3, R8): an audience unticked never sees it open, and one ticked
    has it at the same time. With none left it is taken off. One already open
    is left as it is, until it is next released."""
    now = clock.moment(
        exercise.timezone or sample_data.DEFAULT_TIMEZONE,
        sample=sample_data.is_sample(exercise.public_id),
    )
    live = {
        r.audience: r
        for r in session.scalars(
            select(OutcomeRelease).where(
                OutcomeRelease.outcome_id == outcome.id, OutcomeRelease.withdrawn_at.is_(None)
            )
        )
    }
    waiting = [r for r in live.values() if is_waiting(r, now)]
    if not waiting:
        return
    ticked = {RELEASE_AUDIENCE[a] for a in reaches}
    for r in waiting:
        if r.audience not in ticked:
            r.withdrawn_at = now
    for audience in sorted(ticked - set(live)):
        session.add(
            OutcomeRelease(
                outcome_id=outcome.id,
                audience=audience,
                released_at=waiting[0].released_at,
                released_by_id=waiting[0].released_by_id,
                opens_at=waiting[0].opens_at,
                notified_at=waiting[0].notified_at,
            )
        )
    session.flush()


def move_releases(session: Session, exercise: Exercise, timezone: str | None) -> str:
    """The exercise's releases still to open, kept at the same time on the
    wall in its new ``timezone`` (segment AD7A, R2), as a closing date is;
    one already open never moves. Why not, with nothing moved, where that
    would bring one into the past or to a time clocks go forward over, else
    "". The caller holds the exercise's lock."""
    old, new = (z or sample_data.DEFAULT_TIMEZONE for z in (exercise.timezone, timezone))
    now = clock.moment(old, sample=sample_data.is_sample(exercise.public_id))
    moved: list[tuple[OutcomeRelease, datetime]] = []
    for r, label in session.execute(
        select(OutcomeRelease, Outcome.label)
        .join(Outcome, Outcome.id == OutcomeRelease.outcome_id)
        .where(
            Outcome.exercise_id == exercise.id,
            Outcome.retired_at.is_(None),
            OutcomeRelease.withdrawn_at.is_(None),
            OutcomeRelease.opens_at.is_not(None),
        )
        .order_by(OutcomeRelease.id)
    ):
        if r.opens_at is None or not is_waiting(r, now):
            continue
        there = clock.wall(old, at=clock.aware(r.opens_at))
        opens = clock.at_wall(there, new)
        time = f"In that timezone, the time {label or 'an outcome'} is set to be released"
        if clock.skipped(there, new):
            return f"{time} does not exist, as clocks go forward over it."
        if opens <= now:
            return f"{time} has already passed."
        moved.append((r, opens))
    for r, opens in moved:
        r.opens_at = opens
    session.flush()
    return ""


def recheck_rules(session: Session, public_id: str, built: tuple[stages.Stage, ...]) -> None:
    """``built``'s rules checked again against the dossier fields as they
    now stand in ``session``: for a save whose fields were saved after the
    stages (segment AD4G; Codex on #4338). Refused as `save` refuses."""
    from applydesk import dossier_fields  # it reads the form through `submissions`

    exercise = _exercise(session, public_id)
    questions = sample_data.rule_lists(public_id, dossier_fields.listing(session, exercise))
    check_references(stages.form_keyed(built, public_id), questions)


def precheck(session: Session, public_id: str, opened: int) -> Exercise:
    """The exercise, locked, unless archived or saved since ``opened``:
    `save`'s first refusals, which a caller writing before it (the dossier
    fields, segment AD4G) takes first so they are the ones said."""
    exercise = _exercise(session, public_id, lock=True)
    if (no := standing.read_only(exercise)) is not None:
        raise Refused(no.message, key=no.key)
    if opened != exercise.process_revision:
        raise Refused(
            "Not saved: Process was saved since this page opened. Reload to see it.",
            key="stale",
        )
    return exercise


def save(
    session: Session,
    public_id: str,
    built: tuple[stages.Stage, ...],
    opened: int,
    actor: Person | None,
    *,
    fields: Sequence[DossierField] | None = None,
    sends: frozenset[tuple[str, str]] | None = None,
) -> int:
    """Keep ``built`` as the exercise's timeline, replacing the draft, if
    no save came between (``opened``, the revision the page loaded); the
    new revision. Flushed, not committed: the caller's transaction holds
    the change and its audit. ``fields`` are the dossier fields the same
    save will keep after the stages, its rules read against those (Codex
    on #4338); else against the fields as they stand. ``sends`` are the
    emails the same save will tick (`email_store.save_sends`), refused here
    where a published stage fixes them."""
    exercise = precheck(session, public_id, opened)
    # A form condition is stored by its question's key (segment AD2D): a
    # page opened before keys names a label, kept as the key it maps to.
    from applydesk import dossier_fields  # it reads the form through `submissions`

    proposed = None if fields is None else [f for f in fields if f.key]
    questions = sample_data.rule_lists(
        public_id, dossier_fields.listing(session, exercise) if proposed is None else proposed
    )
    built = stages.form_keyed(built, public_id)
    _check(built, questions)
    closing_was = _closing_was(session, exercise)
    at = _now()
    stage_rows = {
        r.key: r
        for r in session.scalars(select(StageRow).where(StageRow.exercise_id == exercise.id))
    }
    gate_rows = {
        r.key: r for r in session.scalars(select(GateRow).where(GateRow.exercise_id == exercise.id))
    }
    outcome_rows = {
        r.key: r for r in session.scalars(select(Outcome).where(Outcome.exercise_id == exercise.id))
    }
    published_gone = [
        r
        for k, r in stage_rows.items()
        if r.retired_at is None and r.status == "published" and k not in {s.key for s in built}
    ]
    if published_gone:
        raise Refused(
            f"{published_gone[0].name or 'A published stage'} is published: revert it to draft "
            "before removing it.",
            key="published",
        )
    taken = set(stage_rows)
    minted = 0

    def stage_key(st: stages.Stage) -> str:
        nonlocal minted
        if st.key:
            return st.key
        while True:
            minted += 1
            candidate = f"s{minted}"
            if candidate not in taken:
                taken.add(candidate)
                return candidate

    # Outcome values first: rules everywhere name them by key.
    outcome_keys: dict[str, dict[str, str]] = {}
    for st in built:
        for c in st.columns:
            if isinstance(c, stages.Outcome):
                row = outcome_rows.get(c.key)
                had = (
                    {
                        v.label: v.key
                        for v in session.scalars(
                            select(OutcomeValue).where(
                                OutcomeValue.outcome_id == row.id,
                                OutcomeValue.retired_at.is_(None),
                            )
                        )
                    }
                    if row is not None
                    else {}
                )
                used: set[str] = (
                    set(
                        session.scalars(
                            select(OutcomeValue.key).where(OutcomeValue.outcome_id == row.id)
                        )
                    )
                    if row is not None
                    else set[str]()
                )
                keys: dict[str, str] = {}
                n = 0
                # Each label takes, in turn: the live key the page carried
                # beside it (a value renamed keeps its key), else its own
                # label's key if no other label carried it, else a new one.
                # Carried keys go first, so a row's order cannot hand its
                # key to another (AD-57).
                live = set(had.values())
                for label, carried in zip(c.values, c.value_keys, strict=False):
                    if carried in live and carried not in keys.values():
                        keys[label] = carried
                for label in c.values:
                    if label in keys:
                        continue
                    if label in had and had[label] not in keys.values():
                        keys[label] = had[label]
                        continue
                    while True:
                        n += 1
                        if f"v{n}" not in used:
                            break
                    used.add(f"v{n}")
                    keys[label] = f"v{n}"
                outcome_keys[c.key] = keys

    _refuse_live_values(session, exercise, built, outcome_keys)

    # Ruling 35: what the page locks on a published stage, the save refuses
    # too; reverting it to draft is its own audited move.
    for st in built:
        row = stage_rows.get(st.key)
        if row is None or row.status != "published" or st.status != "Published":
            continue
        if _changed_locked(row, st, gate_rows):
            raise Refused(
                f"{st.label} is published: revert it to draft to change its name, "
                "start or who sees it.",
                key="published",
            )
        if _adds_to(row, st, gate_rows, outcome_rows):
            raise Refused(
                f"{st.label} is published: revert it to draft to add to it.",
                key="published",
            )
        if _reorders(row, st, gate_rows):
            raise Refused(
                f"{st.label} is published: revert it to draft to reorder its gates.",
                key="published",
            )
    stored = load(session, public_id)
    if stored is not None:
        opened_gates = {
            g.key for g in gate_rows.values() if g.retired_at is None and g.rr_state in RR_OPENED
        }
        _refuse_fixed(public_id, stored.stages, built, outcome_keys, opened_gates)
        if sends is not None:
            _refuse_fixed_sends(session, public_id, stored.stages, built, sends)

    kept_stages: set[str] = set()
    kept_gates: set[str] = set()
    kept_outcomes: set[str] = set()
    counts = {"stages": 0, "gates": 0, "outcomes": 0}
    reverted: list[tuple[StageRow, str]] = []
    # The form's state, and when it opened and closed, go with it to
    # another stage (the cold read; Codex on #4161): a move is not a
    # reopening. A form removed in one save and added back in a later one
    # takes the state its last holder recorded, retired or not. Only that
    # one keeps its record: a form can reopen (segment AD3), so an earlier
    # stage's may be further along and out of date (Codex on #4548).
    recorded = [r for r in stage_rows.values() if r.form_state]
    holder = [r for r in recorded if r.kind == "form" and r.retired_at is None]
    last = holder or sorted(recorded, key=lambda r: _FORM_ORDER.get(r.form_state or "", 0))[-1:]
    form_was = (
        (last[0].form_state, last[0].form_opened_at, last[0].form_closed_at) if last else None
    )
    for r in recorded:
        if r is not last[0]:
            r.form_state = r.form_opened_at = r.form_closed_at = None
    form_was, stays = _kept_closed(exercise, last, form_was, built, gate_rows)
    for position, st in enumerate(built, 1):
        key = stage_key(st)
        kept_stages.add(key)
        counts["stages"] += 1
        before = stage_rows.get(key)
        if before is not None and before.status == "published" and st.status != "Published":
            reverted.append((before, st.revert_reason))
        # A single-item stage's dates are its item's (segment AD2Z): an
        # outcome's one date its end, no start; Create dossiers undated.
        due = next((c.due_at for c in st.columns if isinstance(c, stages.Outcome)), None)
        if st.kind == "outcome":
            starts, ends = None, _stored(due)
        elif st.kind == "candidates":
            starts = ends = None
        else:
            starts = _stored(st.when.start) if st.when else None
            ends = _stored(st.when.end) if st.when else None
        srow = _upsert(
            session,
            stage_rows,
            key,
            StageRow,
            exercise_id=exercise.id,
            position=position,
            name=st.name or None,
            starts_at=starts,
            ends_at=ends,
            status="published" if st.status == "Published" else "draft",
            # Create dossiers is never shown to participants (AD2Z).
            shown=st.shown and st.kind != "candidates",
            kind=st.kind,
        )
        if st.form and form_was is not None:
            srow.form_state, srow.form_opened_at, srow.form_closed_at = form_was
        elif st.form:
            srow.form_state = srow.form_state or _form_seed(public_id)
        session.flush()
        gate_position = 0
        for c in st.columns:
            if isinstance(c, stages.Gate):
                gate_position += 1
                counts["gates"] += 1
                kept_gates.add(c.key)
                _save_gate(
                    session,
                    exercise,
                    srow,
                    gate_rows,
                    _normalized(public_id, c),
                    gate_position,
                    outcome_keys,
                    at,
                )
            else:
                counts["outcomes"] += 1
                kept_outcomes.add(c.key)
                orow = _upsert(
                    session,
                    outcome_rows,
                    c.key,
                    Outcome,
                    exercise_id=exercise.id,
                    stage_id=srow.id,
                    label=c.label,
                    rule=rule_json(c.rule, outcome_keys.get(c.key, {}), outcome_keys),
                    reaches_applicants="Applicants" in c.reaches,
                    reaches_evaluators="Evaluators" in c.reaches,
                )
                session.flush()
                _save_values(session, orow, c, outcome_keys.get(c.key, {}), at)
                _follow_ticks(session, exercise, orow, c.reaches)
    session.flush()
    # Weights last: they name gates saved above.
    gate_ids = {
        r.key: r.id
        for r in session.scalars(select(GateRow).where(GateRow.exercise_id == exercise.id))
    }
    for st in built:
        for c in st.columns:
            if isinstance(c, stages.Outcome):
                orow = outcome_rows.get(c.key) or session.scalar(
                    select(Outcome).where(Outcome.exercise_id == exercise.id, Outcome.key == c.key)
                )
                assert orow is not None
                session.execute(delete(OutcomeWeight).where(OutcomeWeight.outcome_id == orow.id))
                merged: dict[tuple[int, str], float] = {}
                for wkey, weight in c.weights:
                    gate_part, _, result_part = wkey.partition(".")
                    merged[(gate_ids[gate_part], result_part)] = weight
                for (gid, result_key), weight in merged.items():
                    session.add(
                        OutcomeWeight(
                            outcome_id=orow.id, gate_id=gid, result_key=result_key, weight=weight
                        )
                    )
    # Ruling 29: an opened gate stays, its stage reverted to draft or not.
    # Dropped, blind review would come free with it (`locks.blind_lock`).
    if any(
        g.retired_at is None and g.key not in kept_gates and g.rr_state in RR_OPENED
        for g in gate_rows.values()
    ):
        raise Refused(
            "A gate whose Review Robin session has opened stays, and so does its stage.",
            "opened",
        )
    retired = (
        _retire_missing(stage_rows, kept_stages, at)
        + _retire_missing(gate_rows, kept_gates, at)
        + _retire_missing(outcome_rows, kept_outcomes, at)
    )
    exercise.process_revision += 1
    session.flush()
    audit.write_event(
        session,
        event_type="exercise.process_saved",
        actor=actor,
        exercise=exercise,
        payload=audit.counts(**counts, retired=retired),
        context={"revision": exercise.process_revision},
    )
    if stays:
        audit.write_event(
            session,
            event_type="exercise.form_closed",
            actor=actor,
            exercise=exercise,
            reason=stays,
        )
    for row, why in reverted:
        audit.write_event(
            session,
            event_type="exercise.stage_reverted",
            actor=actor,
            exercise=exercise,
            reason=why or None,
            refs={"stage_id": row.id},
        )
    # Segment AD4B: a save that leaves the Form's stage Published freezes
    # the form, a version an application answers; an unedited form keeps
    # the version it has (a published form refuses edits, so only a revert,
    # an edit and a republish make a new one).
    if any(st.form and st.status == "Published" for st in built):
        form_store.freeze(session, exercise, actor)
    changes.note(
        session,
        exercise,
        changes.CLOSING_DATE,
        closing_was,
        changes.closing_at(session, exercise),
        actor,
    )
    # Rulings 81, 83: Create dossiers as the first item, published, mints.
    dossiers.sync_candidates(session, exercise, actor)
    # Segment AD2P (ruling 82): a gate's sources, Total or mode changed
    # touch the dossiers they no longer fit; those are refilled here.
    from applydesk import pairs  # it reads this module's timeline

    pairs.reconcile(session, exercise, actor)
    return exercise.process_revision


def _closing_was(session: Session, exercise: Exercise) -> str:
    """When applications closed before this save: a timeline never saved is
    the sample's."""
    if exercise.process_revision >= 1:
        return changes.closing_at(session, exercise)
    window = stages.form_window(exercise.public_id)
    return changes.moment(window.end if window is not None else None, exercise.timezone)


_FormWas = tuple[str | None, datetime | None, datetime | None]


def _kept_closed(
    exercise: Exercise,
    last: list[StageRow],
    was: _FormWas | None,
    built: tuple[stages.Stage, ...],
    gate_rows: dict[str, GateRow],
) -> tuple[_FormWas | None, str]:
    """The form's kept state, stored *Closed* at its old end where this save
    would open it again after a gate has its results in (the author,
    2026-12-30): a form that closed on its date reopens with a later end only
    until then. With why, for the audit trail; "" for no change."""
    form = next((n for n, st in enumerate(built) if st.form), None)
    if was is None or was[0] != "open" or form is None:
        return was, ""
    zone = exercise.timezone or sample_data.DEFAULT_TIMEZONE
    now = clock.wall(zone, sample=sample_data.is_sample(exercise.public_id))
    old = _form_of(last[0])
    when = built[form].when
    end = when.end if when is not None else None
    if old.ends_at is None or not old.past(now) or (end is not None and now > end):
        return was, ""
    done = next(
        (
            c
            for st in built[form + 1 :]
            for c in st.columns
            if isinstance(c, stages.Gate)
            and (g := gate_rows.get(c.key)) is not None
            and g.rr_state == "results_in"
        ),
        None,
    )
    if done is None:
        return was, ""
    closed = old.ends_at.replace(tzinfo=ZoneInfo(zone)).astimezone(UTC)
    why = f"Its end moved later after {done.label or 'a gate'} had its results in"
    return ("closed", was[1], closed), why


def keep_form_closed(
    session: Session, exercise: Exercise, timezone: str | None, actor: Person | None
) -> None:
    """The same for Details, whose ``timezone`` is about to be saved: a form
    that closed on its date is stored *Closed* where the new timezone would
    open it again after a gate has its results in. The caller holds the
    exercise's lock."""
    row = session.scalar(
        select(StageRow).where(
            StageRow.exercise_id == exercise.id,
            StageRow.kind == "form",
            StageRow.retired_at.is_(None),
        )
    )
    if row is None or row.form_state != "open":
        return
    form = _form_of(row)
    old, new = (z or sample_data.DEFAULT_TIMEZONE for z in (exercise.timezone, timezone))
    fixed = sample_data.is_sample(exercise.public_id)
    if (
        form.ends_at is None
        or not form.past(clock.wall(old, sample=fixed))
        or form.past(clock.wall(new, sample=fixed))
    ):
        return
    done = session.scalar(
        select(GateRow)
        .join(StageRow, StageRow.id == GateRow.stage_id)
        .where(
            GateRow.exercise_id == exercise.id,
            GateRow.retired_at.is_(None),
            GateRow.rr_state == "results_in",
            StageRow.position > row.position,
        )
        .order_by(StageRow.position, GateRow.position)
        .limit(1)
    )
    if done is None:
        return
    row.form_state = "closed"
    row.form_closed_at = form.ends_at.replace(tzinfo=ZoneInfo(old)).astimezone(UTC)
    session.flush()
    audit.write_event(
        session,
        event_type="exercise.form_closed",
        actor=actor,
        exercise=exercise,
        reason=f"The timezone changed after {done.label or 'a gate'} had its results in",
    )


def _save_gate(
    session: Session,
    exercise: Exercise,
    srow: StageRow,
    gate_rows: dict[str, GateRow],
    gate: stages.Gate,
    position: int,
    outcome_keys: dict[str, dict[str, str]],
    at: datetime,
) -> None:
    total = gate.total
    grow = _upsert(
        session,
        gate_rows,
        gate.key,
        GateRow,
        exercise_id=exercise.id,
        stage_id=srow.id,
        position=position,
        label=gate.label,
        via=gate.via or "RRW",
        description=gate.description,
        confidential=gate.confidential,
        shown=gate.shown,
        mode=gate.mode,
        total_min=total.min if total else None,
        total_max=total.max if total else None,
        review_from=_stored(gate.when.start) if gate.when else None,
        review_to=_stored(gate.when.end) if gate.when else None,
        rule=rule_json(gate.rule, {}, outcome_keys),
    )
    session.flush()
    fields = {
        f.key: f for f in session.scalars(select(GateField).where(GateField.gate_id == grow.id))
    }
    for n, f in enumerate(gate.fields, 1):
        _upsert(
            session,
            fields,
            f.key,
            GateField,
            revive=True,
            gate_id=grow.id,
            position=n,
            label=f.label,
            type=f.field.type,
            min=f.field.min,
            max=f.field.max,
            step=f.field.step,
            options=f.field.options,
            scale=f.field.scale,
            scale_labels=f.field.scale_labels,
            required=f.required,
            help=f.help,
        )
    _retire_missing(fields, {f.key for f in gate.fields}, at)
    session.flush()
    field_ids = {
        f.key: f.id
        for f in session.scalars(
            select(GateField).where(GateField.gate_id == grow.id, GateField.retired_at.is_(None))
        )
    }
    results = {
        r.key: r for r in session.scalars(select(GateResult).where(GateResult.gate_id == grow.id))
    }
    for n, r in enumerate(gate.results, 1):
        _upsert(
            session,
            results,
            r.key,
            GateResult,
            revive=True,
            gate_id=grow.id,
            position=n,
            name=r.name,
            field_id=field_ids.get(r.source),
            derive=r.derive,
            value=r.value,
            at_least=r.at_least,
            ignore_zero=r.ignore_zero,
        )
    _retire_missing(results, {r.key for r in gate.results}, at)
    session.execute(delete(GateSource).where(GateSource.gate_id == grow.id))
    for rank, s in enumerate(gate.sources, 1):
        session.add(
            GateSource(
                gate_id=grow.id,
                rank=rank,
                kind=s.kind,
                ref=s.ref,
                min=s.min,
                max=s.max,
                all_members=s.all_members,
            )
        )


def _save_values(
    session: Session, orow: Outcome, outcome: stages.Outcome, keys: dict[str, str], at: datetime
) -> None:
    rows = {
        v.key: v
        for v in session.scalars(select(OutcomeValue).where(OutcomeValue.outcome_id == orow.id))
    }
    # Every value but the last takes an application on; a single value is
    # itself (``stages.going_on``; Codex on #4154).
    advancing = set(stages.going_on(outcome))
    for n, label in enumerate(outcome.values, 1):
        key = keys[label]
        row = rows.get(key)
        if row is None:
            session.add(
                OutcomeValue(
                    outcome_id=orow.id,
                    key=key,
                    position=n,
                    label=label,
                    advances=label in advancing,
                )
            )
        else:
            row.position, row.label, row.advances, row.retired_at = (
                n,
                label,
                label in advancing,
                None,
            )
    for key, row in rows.items():
        if key not in set(keys.values()) and row.retired_at is None:
            row.retired_at = at


# --- The form's moves (ruling 76) ---------------------------------------------


def _form_seed(public_id: str) -> str:
    """The state a form takes when its stage is first stored: a draft
    exercise's is a draft; a published one's is open or closed as the
    exercise had it (the sample's ``form_open``), so a save changes
    nothing the pages showed."""
    from applydesk import sample_data

    e = sample_data.sample(public_id)  # an ordinary exercise is a Draft; no read
    if e is None or e.state == "Draft":
        return "draft"
    return "open" if e.form_open else "closed"


#: The form's state on its stage, and the moves Home's next step makes:
#: draft to open to closed (ruling 24), and closed to open again, which
#: undoes a close an operator made (segment AD3).
FORM_MOVES = {"open": "draft", "closed": "open", "reopened": "closed"}
#: How far along each state is.
_FORM_ORDER = {"draft": 0, "open": 1, "closed": 2}


@dataclass(frozen=True)
class StoredForm:
    """The form as its stage holds it: its state ("draft", "open" or
    "closed"), its close, the stage's end (naive, the exercise's wall
    clock; None unset), and when an operator closed it."""

    state: str
    ends_at: datetime | None
    closed_at: datetime | None

    def past(self, now: datetime) -> bool:
        """Whether its end has passed at ``now`` (`sample_data.now`). The
        end's own minute is still open: "23:59" holds all of 23:59."""
        return self.ends_at is not None and now > self.ends_at


def _form_of(row: StageRow) -> StoredForm:
    end = row.ends_at
    if end is not None and end.tzinfo is not None:
        end = end.astimezone(UTC).replace(tzinfo=None)
    return StoredForm(row.form_state or "draft", end, row.form_closed_at)


def form_state(session: Session, public_id: str) -> str | None:
    """The form's stored state, whatever its end (`workflow.form_state`
    reads both); None as `stored_form`."""
    found = stored_form(session, public_id)
    return found.state if found is not None else None


def stored_form(session: Session, public_id: str) -> StoredForm | None:
    """The stored form, None while the timeline is not stored or holds no
    form."""
    exercise = session.scalar(select(Exercise).where(Exercise.public_id == public_id))
    if exercise is None or exercise.process_revision < 1:
        return None
    row = session.scalar(
        select(StageRow).where(
            StageRow.exercise_id == exercise.id,
            StageRow.kind == "form",
            StageRow.retired_at.is_(None),
        )
    )
    return _form_of(row) if row is not None else None


def move_form(
    session: Session,
    public_id: str,
    to: str,
    published: bool,
    actor: Person | None,
    concluded: Callable[[], str] = str,
) -> None:
    """Open, close or reopen the application form (ruling 76; segment AD3):
    ``to`` is "open", "closed" or "reopened", from the state before it
    only; opening needs the exercise published (ruling 24). Each is refused
    once the stage's end has passed, when the form is closed whatever is
    stored, and reopening once ``concluded``, asked under the exercise's lock,
    names a gate after the form whose results are in
    (`workflow.concluded_after_form`). A timeline
    never saved is recorded first, as Process would save it. Audited;
    flushed, not committed."""
    if to not in FORM_MOVES:
        raise ValueError(to)
    exercise = _exercise(session, public_id, lock=True)
    if (no := standing.read_only(exercise)) is not None:
        raise Refused(no.message, key=no.key)
    if to == "open" and not published:
        raise Refused("A draft's form opens once the exercise is published.", key="draft")
    if exercise.process_revision < 1:
        try:
            save(session, public_id, stages.plan_of(public_id).stages, 0, actor)
        except Refused as why:
            raise Refused(str(why), key="unsaved") from why
    row = session.scalar(
        select(StageRow).where(
            StageRow.exercise_id == exercise.id,
            StageRow.kind == "form",
            StageRow.retired_at.is_(None),
        )
    )
    if row is None:
        raise Refused("This exercise has no application form.", key="no_form")
    if (row.form_state or "draft") != FORM_MOVES[to]:
        said = {
            "open": "The form is open already.",
            "closed": "The form is not open.",
            "reopened": "The form is not closed.",
        }[to]
        raise Refused(said, key="form_state")
    zone = exercise.timezone or sample_data.DEFAULT_TIMEZONE
    if _form_of(row).past(clock.wall(zone, sample=sample_data.is_sample(public_id))):
        raise Refused("Its stage's end has passed: move it later on Process.", key="past_end")
    if to == "reopened" and (gate := concluded()):
        raise Refused(f"{gate}'s results are in: the form stays closed.", key="concluded")
    now = _now()
    if to == "open":
        row.form_state, row.form_opened_at = "open", now
    elif to == "reopened":
        row.form_state, row.form_closed_at = "open", None
    else:
        row.form_state, row.form_closed_at = "closed", now
    session.flush()
    if to == "reopened":
        audit.write_event(
            session, event_type="exercise.form_reopened", actor=actor, exercise=exercise
        )
    elif to == "open":
        audit.write_event(
            session, event_type="exercise.form_opened", actor=actor, exercise=exercise
        )
    else:
        audit.write_event(
            session, event_type="exercise.form_closed", actor=actor, exercise=exercise
        )
