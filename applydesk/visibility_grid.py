"""The Visibility page's grid (segment AD2V rung 2, the scaffold): every
dossier item a view may name, as rows, and every view, as columns, read
from the exercise's Form, its dossier fields and its plan's gates and
outcomes (ruling 79; `applydesk/guide/segment_AD2V_dossier_visibility.md`).

Each cell reads `visibility`: the stored views, or before the exercise's
first save each gate's *Shown to evaluators* items (rung 4 saves them).
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass

from applydesk import dossier_fields, dossiers, sample_data, stages, visibility

#: An outcome's views, one per audience (ruling 38).
AUDIENCES: tuple[tuple[str, str], ...] = (
    ("candidates", "Candidates"),
    ("evaluators", "Past evaluators"),
)

#: How an outcome's view follows the previous one's (ruling 79).
MODES: tuple[tuple[str, str], ...] = (
    ("continue", "Continue"),
    ("add", "Add"),
    ("reset", "Reset"),
)

#: A form question's or dossier field's ceiling (ruling 71).
CEILINGS: tuple[tuple[str, str], ...] = (
    ("", "No limit"),
    ("evaluators", "Never to evaluators"),
    ("candidates", "Never to candidates"),
    ("both", "Operators only"),
)


def ceiling_labels(exercise_id: str) -> dict[str, str]:
    """Each form question's or dossier field's ceiling, by key, as the
    Visibility page names it; none where it has no limit. Its Form and
    Create dossiers cards show it (segment AD2V)."""
    names = dict(CEILINGS)
    return {
        k: names.get(c, c) for k, c in visibility.of(exercise_id).ceilings.items() if c in names
    }


@dataclass(frozen=True)
class View:
    """One column: a gate's evaluators, or an outcome's audience."""

    key: str  # the gate's key, or "<outcome>:<audience>"
    title: str  # the gate's or outcome's label
    audience: str  # "evaluators" for a gate, else the outcome's audience
    at: int  # its gate's or outcome's place in Process order
    outcome: bool


@dataclass(frozen=True)
class Item:
    """One row: a dossier item, by its stable key."""

    key: str
    label: str
    note: str  # its kind, as the row says it
    since: int  # the last gate or outcome before it is written; -1 if none is
    ceilinged: bool  # a form question or dossier field, which carries a ceiling
    # A dossier field's *Pre-fill, editable* questions among the grid's own
    # rows, (key, label): their answers are written to it at submit (segment AD4F).
    writers: tuple[tuple[str, str], ...] = ()


@dataclass(frozen=True)
class Group:
    title: str
    items: tuple[Item, ...]


@dataclass(frozen=True)
class Grid:
    views: tuple[View, ...]
    groups: tuple[Group, ...]


def _label(column: stages.Gate | stages.Outcome) -> str:
    kind = "Gate" if isinstance(column, stages.Gate) else "Outcome"
    return column.label or f"{kind} {column.number}"


def grid(exercise_id: str) -> Grid:
    """The exercise's items and views, in Process order."""
    plan = stages.plan_of(exercise_id)
    columns = plan.columns
    # What is before a later Form (segment AD4F) is before its answers.
    form = next((n for n, st in enumerate(plan.stages) if st.form), 0)
    asked = sum(len(st.columns) for st in plan.stages[:form]) - 1
    views: list[View] = []
    later: list[Group] = []
    for at, column in enumerate(columns):
        title = _label(column)
        if isinstance(column, stages.Gate):
            views.append(View(column.key, title, "evaluators", at, False))
            rows = [
                Item(f"{column.key}.{r.key}", r.name or f"Result {n}", "Result", at, False)
                for n, r in enumerate(column.results, 1)
            ]
            rows.append(Item(f"{column.key}.entry", "Entry and its reason", "Entry", at, False))
            # The group says what wrote it (author, 2026-12-11).
            later.append(Group(f"Gate: {title}", tuple(rows)))
        else:
            for audience, _ in AUDIENCES:
                views.append(View(f"{column.key}:{audience}", title, audience, at, True))
            later.append(
                Group(
                    f"Outcome: {title}",
                    (Item(f"{column.key}.reason", "Decision's reason", "Reason", at, False),),
                )
            )
    cards = sample_data.form_cards(exercise_id)
    questions = tuple(
        # A question's row is its title alone (author, 2026-12-11).
        Item(c.key, c.label, "", asked, True)
        for c in cards
        if c.kind == "field"
        and c.type != "text"
        and c.label
        and c.key
        # *Show only* takes no answer: its field's own row says who reads it
        # (segment AD4F).
        and c.prefill_mode != "show"
    )
    fields = tuple(
        Item(
            f.key,
            f.label,
            "",
            -1,
            True,
            tuple(
                (q.key, q.label)
                for q in questions
                if any(c.key == q.key and c.prefill == f.key for c in cards)
            ),
        )
        for f in dossier_fields.of(exercise_id)
        if f.key
    )
    groups = [Group("Form", questions)] if questions else []
    if fields:
        groups.append(Group("Dossier fields", fields))
    return Grid(tuple(views), tuple(groups + later))


def applies(item: Item, view: View) -> bool:
    """Whether a view may name the item: only what is written before its
    gate or outcome (a gate's own results are never in its own view)."""
    return item.since < view.at


def shows(views: visibility.Views, item: Item, view: View) -> bool:
    """Whether the view shows the item now: the stored views, or before the
    exercise's first save, each gate's seed (`visibility.SEED`). An
    outcome view on *Continue* names nothing of its own."""
    if not applies(item, view):
        return False
    if view.outcome and views.mode(view.key) == "continue":
        return False
    return item.key in views.view(view.key)


def unseen(views: visibility.Views, item: Item, grid_views: tuple[View, ...]) -> bool:
    """Whether no view shows the item: the page's flag (ruling 79)."""
    return not any(shows(views, item, v) for v in grid_views)


def past_ceiling(
    views: visibility.Views, item: Item, question: str, grid_views: tuple[View, ...]
) -> bool:
    """Whether a view shows the dossier field to an audience the ceiling of
    ``question``, whose answer is written to it, bars: the page warns, and
    each keeps its own setting (author, 2026-12-30)."""
    barred = visibility.CEILINGS.get(views.ceilings.get(question, ""), frozenset[str]())
    return any(v.audience in barred and shows(views, item, v) for v in grid_views)


def offered(grid: Grid, view_key: str, item_key: str) -> bool:
    """Whether the page offers the cell: both exist, and the view may name
    the item."""
    view = next((v for v in grid.views if v.key == view_key), None)
    item = next((it for g in grid.groups for it in g.items if it.key == item_key), None)
    return view is not None and item is not None and applies(item, view)


def offers(grid: Grid) -> frozenset[tuple[str, str]]:
    """Every cell the page offers, as (view, item) pairs: `offered` for a
    whole save at once."""
    return frozenset(
        (v.key, it.key) for v in grid.views for g in grid.groups for it in g.items if applies(it, v)
    )


def ceilinged(grid: Grid) -> frozenset[str]:
    """The items that carry a ceiling: the form's questions and the
    dossier's fields."""
    return frozenset(it.key for g in grid.groups for it in g.items if it.ceilinged)


def _stored_reasons(
    exercise_id: str, dossier_public_id: str
) -> tuple[dict[str, tuple[bool, str]], dict[str, str]]:
    """A dossier's stored gate entries (entered, reason) and outcome
    decisions' reasons, by gate and outcome key: what a view names, read
    from their own rows, never from Dossiers' combined notes, which carry
    a gate's headline result (Codex on #4464)."""
    from sqlalchemy import select

    from applydesk import db
    from applydesk.models import Dossier, Exercise, GateEntry, Outcome, OutcomeDecision
    from applydesk.models import Gate as GateRow

    if not dossier_public_id:
        return {}, {}
    session = db.new_session()
    try:
        dossier = session.scalar(
            select(Dossier.id)
            .join(Exercise, Exercise.id == Dossier.exercise_id)
            .where(Exercise.public_id == exercise_id, Dossier.public_id == dossier_public_id)
        )
        if dossier is None:
            return {}, {}
        entries = {
            key: (entered, reason)
            for key, entered, reason in session.execute(
                select(GateRow.key, GateEntry.entered, GateEntry.reason)
                .join(GateRow, GateRow.id == GateEntry.gate_id)
                .where(GateEntry.dossier_id == dossier)
            )
        }
        reasons = {
            key: reason
            for key, reason in session.execute(
                select(Outcome.key, OutcomeDecision.reason)
                .join(Outcome, Outcome.id == OutcomeDecision.outcome_id)
                .where(OutcomeDecision.dossier_id == dossier)
            )
        }
    finally:
        session.close()
    return entries, reasons


def viewed_results(
    exercise_id: str, row_key: str, keys: frozenset[str]
) -> tuple[tuple[str, str], ...]:
    """What a view shows of a dossier's earlier gates and outcomes
    (segment AD2V): each result, entry and outcome reason in ``keys``, in
    Process order, as (label, value). ``row_key`` is the dossier's row
    handle (its application's ID, else the dossier's own). A result is read
    from Dossiers' cell for it; an entry and a reason from their own rows."""
    from applydesk import extract

    plan = stages.plan_of(exercise_id)
    row = stages.row_of(plan, row_key)
    cells = row.cells if row else {}
    entries, reasons = _stored_reasons(exercise_id, row.dossier.public_id if row else "")
    out: list[tuple[str, str]] = []
    for column in plan.columns:
        title = _label(column)
        if isinstance(column, stages.Gate):
            values = extract.result_values(cells.get(column.key), column)
            for n, (r, value) in enumerate(zip(column.results, values, strict=True), 1):
                if f"{column.key}.{r.key}" in keys:
                    out.append((f"{title} · {r.name or f'Result {n}'}", value or "—"))
            if f"{column.key}.entry" in keys:
                held = entries.get(column.key)
                text = ""
                if held is not None:
                    entered, reason = held
                    text = " · ".join(
                        x for x in ("Entered" if entered else "Not entered", reason) if x
                    )
                out.append((f"{title} · Entry", text or "—"))
        elif f"{column.key}.reason" in keys:
            out.append((f"{title} · Reason", reasons.get(column.key, "") or "—"))
    return tuple(out)


def _live(exercise_id: str) -> Mapping[str, int]:
    """Each item the grid holds now, with the place of what writes it: a
    stored view's item read against it, so an item removed, or moved to at
    or after the view, leaves it (the plan's Semantics; the cumulative read)."""
    return {it.key: it.since for g in grid(exercise_id).groups for it in g.items}


def evaluator_keys(
    views: visibility.Views, exercise_id: str, gate_keys: Iterable[str]
) -> frozenset[str]:
    """What an evaluator admitted at ``gate_keys`` sees: the union of those
    gates' views, each read against the live grid."""
    live = _live(exercise_id)
    out: set[str] = set()
    for key in gate_keys:
        at = gate_at(exercise_id, key)
        out |= {i for i in visibility.gate_view(views, key) if live.get(i, at) < at}
    return frozenset(out)


def all_gate_keys(exercise_id: str) -> tuple[str, ...]:
    return tuple(c.key for c in stages.plan_of(exercise_id).columns if isinstance(c, stages.Gate))


#: How a released outcome's line names each audience (`process_store`).
_RELEASE_WORD = {visibility.CANDIDATES: "applicants", visibility.EVALUATORS: "reviewers"}


def released_to(exercise_id: str, audience: str) -> tuple[tuple[str, int], ...]:
    """The outcomes released to ``audience``, in Process order, each with
    its place: a line naming no audience is released to both."""
    out: list[tuple[str, int]] = []
    for at, column in enumerate(stages.plan_of(exercise_id).columns):
        if isinstance(column, stages.Outcome) and column.released:
            to = column.released.partition(" · ")[2].lower()
            if not to or _RELEASE_WORD[audience] in to:
                out.append((column.key, at))
    return tuple(out)


def gate_at(exercise_id: str, gate_key: str) -> int:
    """A gate's place in Process order, -1 if it has none."""
    for at, column in enumerate(stages.plan_of(exercise_id).columns):
        if column.key == gate_key:
            return at
    return -1


def _resolved(
    views: visibility.Views, exercise_id: str, released: Sequence[tuple[str, int]], audience: str
) -> frozenset[str]:
    """The audience's current view over ``released``, each outcome's own
    items read against the live grid at that outcome: only what was
    written before it, so Process reordered after a save never carries an
    item on through *Continue* or *Add* (Codex on #4465)."""
    if not released:
        return frozenset()
    at = dict(released)
    live = _live(exercise_id)

    def admit(outcome: str, items: frozenset[str]) -> frozenset[str]:
        return frozenset(i for i in items if live.get(i, at[outcome]) < at[outcome])

    return visibility.current(views, [k for k, _ in released], audience, admit)


def opened_again(
    views: visibility.Views, exercise_id: str, past_gates: Iterable[str]
) -> frozenset[str]:
    """What the outcomes released to evaluators show a past evaluator of
    ``past_gates`` (ruling 79): the current evaluator view, resolved in
    Process order, once an outcome so released comes after one of their
    gates; nothing before."""
    released = released_to(exercise_id, visibility.EVALUATORS)
    if not released:
        return frozenset()
    latest = released[-1][1]
    if not any(0 <= gate_at(exercise_id, g) < latest for g in past_gates):
        return frozenset()
    return _resolved(views, exercise_id, released, visibility.EVALUATORS)


def candidate_view(views: visibility.Views, exercise_id: str, row_key: str) -> frozenset[str]:
    """What the outcomes released to candidates open to this candidate
    beyond their own form (ruling 79): the current candidate view, over the
    released outcomes decided for them, in Process order, as their released
    results are (`stages.released_results`; the cumulative read)."""
    plan = stages.plan_of(exercise_id)
    row = stages.row_of(plan, row_key)
    decided = {
        c.key
        for c in plan.columns
        if isinstance(c, stages.Outcome)
        and row is not None
        and (cell := row.cells.get(c.key)) is not None
        and cell.value in c.values
    }
    released = tuple(
        (k, at) for k, at in released_to(exercise_id, visibility.CANDIDATES) if k in decided
    )
    return _resolved(views, exercise_id, released, visibility.CANDIDATES)


def reader_keys(
    found: sample_data.Exercise,
    gates: tuple[str, ...],
    past: tuple[str, ...],
) -> frozenset[str]:
    """What a reader of a dossier's `/me` page sees (segment AD2V). Before
    the exercise's views are first saved, the seed, every gate's view
    then (read by key, so a question only the answered version asks is
    there too). Once saved, an evaluator's
    admitting gates' views, with what released outcomes open to them again
    as a past evaluator of ``past``; an operator (neither), viewing it as
    evaluators see it, every gate's."""
    views = visibility.of(found.public_id)
    if not views.saved:
        return visibility.gate_view(views, visibility.SEED)
    if not gates and not past:
        return evaluator_keys(views, found.public_id, all_gate_keys(found.public_id))
    return evaluator_keys(views, found.public_id, gates) | opened_again(
        views, found.public_id, past
    )


def dossier_answers(
    found: sample_data.Exercise,
    entry: dossiers.HandRow,
    app: sample_data.Application | None,
    keys: frozenset[str],
) -> tuple[tuple[str, str, str], ...]:
    """What a reader seeing ``keys`` reads of a Create dossiers dossier
    (segment AD4F), as `extract.viewed_answers` gives an application's: its
    fields, then the answers of its submitted application, if any."""
    from applydesk import extract

    fields = tuple(
        (f.label, dossier_fields.text(entry.fields.get(f.key)) or "—", "")
        for f in dossier_fields.of(found.public_id)
        if f.key in keys
    )
    return fields + (extract.viewed_answers(found, app, keys) if app is not None else ())


def evaluators_split(
    found: sample_data.Exercise,
    app: sample_data.Application,
    fields: Mapping[str, str] | None = None,
) -> tuple[tuple[tuple[str, str, str], ...], tuple[tuple[str, str, str], ...]]:
    """The answers some evaluator reads and those none does (segment
    AD2V), as the operator's dossier page and the applicant's own page
    split them: by what any gate's view names (the seed, before a save).
    ``fields``: `extract.viewed_answers`'s, for the applicant's page, where
    an answer written back to a field some view names is read there, so it
    is one some evaluator reads (segment AD4F)."""
    from applydesk import extract

    shown = reader_keys(found, (), ())
    form = extract.answered_form(app.public_id) if fields is not None else None
    if form is not None:
        shown |= {c.key for c in form.cards if c.prefill_mode == "edit" and c.prefill in shown}
    every = extract.question_keys(found, app) | frozenset(fields or ())
    return (
        extract.viewed_answers(found, app, shown, fields),
        extract.viewed_answers(found, app, every - shown, fields),
    )
