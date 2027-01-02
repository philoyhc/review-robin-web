"""A stage's status and what it locks (segment AD1K, ruling 35).

A stage is Draft until the operator publishes it. Published, it locks
what it holds, every page reading the locks here so none disagrees with
another (AD-04). It is Completed once its declared end has passed and
every item in it is complete (author, 2026-11-18): its form closed, each
gate's results in, its outcome released. An item still open after the
end leaves it Overdue, saying what is outstanding. Moving the end later,
an extension, keeps it open or reopens it, so a stage's end and its
items' ends stay editable after publish. Sample data: nothing is saved
or audited until AD2.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import datetime

from applydesk import sample_data, stages, timeline_checks, tones, workflow
from applydesk.sample_data import Exercise


@dataclass(frozen=True)
class Lock:
    """Whether a part is fixed, and the reason a disabled control gives."""

    fixed: bool
    reason: str = ""
    # A released outcome's owed emails: open now, they bar a re-release.
    owed: str = ""
    # Fixed by an opened Review Robin session, which a revert leaves be
    # (ruling 29), rather than by its stage.
    opened: bool = False


OPEN = Lock(False)

#: Each status's chip on the pages, from the one map (ruling 64, U1).
STATUS_CHIP = {s: tones.tone(s) for s in ("Draft", "Published", "Overdue", "Completed")}


def _item_open(e: Exercise, item: stages.Gate | stages.Outcome) -> str:
    """What keeps an item from complete, in words; "" when it is complete."""
    if isinstance(item, stages.Gate):
        state, _ = workflow.gate_sent(e.public_id, item.key)
        return "" if state == "Results in" else f"{item.label or 'a gate'}'s results are not in"
    name = item.label or "the outcome"
    if item.opens:  # it opens then whatever is closed meanwhile (segment AD7A)
        return f"{name} is not released until {item.opens}"
    return "" if item.released else f"{name} is not released"


def outstanding(e: Exercise, st: stages.Stage) -> tuple[str, ...]:
    """What holds the stage back once its end has passed, in words. An
    open form closes with it (segment AD3, R1); one never opened holds it."""
    unopened = st.form and workflow.form_state(e) == "Draft"
    form = ("the form was never opened",) if unopened else ()
    return form + tuple(why for why in (_item_open(e, i) for i in st.columns) if why)


def stage_status(e: Exercise, st: stages.Stage, now: datetime | None = None) -> str:
    """Draft, Published, Overdue or Completed (ruling 35; Semantics), at
    `now`, else midday of the exercise's today (`clock`, AD-40); the
    form's stage at the time on the clock, as its form closes (AD3)."""
    now = now or (sample_data.now(e) if st.form else sample_data.midday(e))
    if st.status != "Published":
        return "Draft"
    if st.candidates:
        # Create dossiers is undated setup (segment AD2Z): publishing it
        # makes its dossiers, and nothing is left to wait on (Codex on #4311).
        return "Completed"
    if st.when is None or not st.when.valid or now <= st.when.end:
        return "Published"
    return "Overdue" if outstanding(e, st) else "Completed"


def exercise_status(e: Exercise, now: datetime | None = None) -> str:
    """The exercise's status from its stages: Draft until one is
    published, Completed when every one is, else Published. Closed is
    stored (segment AD3, R8), an Owner's move, and Archived."""
    if e.state in ("Closed", "Archived"):
        return e.state
    plan = stages.plan_of(e.public_id)
    states = [stage_status(e, st, now) for st in plan.stages]
    if all(s == "Draft" for s in states):
        return "Draft"
    return "Completed" if all(s == "Completed" for s in states) else "Published"


def is_draft(e: Exercise) -> bool:
    """Not yet published by either reading: its own state (a sample's) nor
    its stages (`exercise_status`). An exercise made with New exercise is
    built a Draft and published by its stages, so its state alone stays
    Draft after publishing (Codex on cordware#230)."""
    return e.state == "Draft" and exercise_status(e) == "Draft"


def publish_problems(e: Exercise, st: stages.Stage) -> tuple[str, ...]:
    """What keeps a stage from being published (AD-20): its dates, the
    stage before it, Home's details for the first, its form, and its
    gates' and outcomes' setup as Process's Outline names them."""
    plan = stages.plan_of(e.public_id)
    out: list[str] = []
    # Segment AD2Z: Create dossiers is undated; an outcome's stage has one
    # date, its outcome's.
    if st.candidates:
        pass
    elif st.kind == "outcome":
        if st.when is None:
            out.append(f"{st.label} has no date.")
    elif st.when is None:
        out.append(f"{st.label} has no start and end.")
    elif not st.when.valid:
        out.append(f"{st.label} ends before it starts.")
    out += stages.date_problems(plan, st)
    before = [s for s in plan.stages if s.number < st.number]
    if before and before[-1].status != "Published":
        out.append(f"{before[-1].label} is not published yet.")
    if not before:
        out += [
            f"{label} is not set." for label, page in sample_data.setup_missing(e) if page == ""
        ]
        # The timeline as a whole (segment AD2K, ruling 83).
        out += timeline_checks.check(plan, timeline_checks.entries_of(e.public_id)).errors
    if st.form and sample_data.form_is_empty(e.public_id):
        out.append("The application form has no questions.")
    if st.form:
        # Segment AD4G: a question's dossier field gone or changed since.
        from applydesk import dossier_fields  # it reads the form through `submissions`

        out += dossier_fields.prefill_problems(
            sample_data.form_cards(e.public_id), dossier_fields.of(e.public_id)
        )
    forms = sample_data.rule_lists(e.public_id)
    pools = sample_data.panel_pools(e.public_id)
    people_keys = frozenset(k for k, _ in stages.nominee_questions(e.public_id))
    for c in st.columns:
        if isinstance(c, stages.Gate):
            name = f"Gate {c.number} · {c.label or 'untitled'}"
            sources, total = stages.sources_of(e.public_id, c)
            why = stages.total_problem(sources, total)
            if why == "no evaluators":
                out.append(f"{name} has no evaluators.")
            elif why:
                out.append(f"{name}: {why}.")
            # Each source must give evaluators too (Codex).
            out += [f"{name}: {p}." for p in stages.source_problems(sources, pools, people_keys)]
            # A field Review Robin could not ask as set (segment AD2S).
            out += [f"{name}: {p}." for p in stages.field_problems(c)]
        else:
            name = c.label or "The outcome"
            if not c.values:
                out.append(f"{name} has no values.")
        # Process's Outline checks (Codex): what the rule reads must hold.
        out += [f"{name}'s rule {why}." for why in stages.rule_problems(plan, c, forms)]
    return tuple(out)


def _published(e: Exercise, st: stages.Stage) -> Lock:
    if st.status != "Published":
        return OPEN
    return Lock(True, f"{st.label} is published: revert it to draft to change this")


def stage_lock(e: Exercise, st: stages.Stage) -> Lock:
    """A stage's start, name, whether applicants see it, its order and
    deletion (author, 2026-11-18); its end is ``end_lock``'s."""
    return _published(e, st)


def end_lock(e: Exercise, st: stages.Stage) -> Lock:
    """A stage's end and its items' ends: never fixed, an extension being
    how a stage is kept open or reopened (author, 2026-11-18)."""
    return OPEN


def form_lock(e: Exercise) -> Lock:
    """The application form, fixed once the stage holding it is published."""
    st = stages.plan_of(e.public_id).form_stage
    return _published(e, st) if st else OPEN


def _stage_of(e: Exercise, key: str) -> stages.Stage | None:
    return next(
        (st for st in stages.plan_of(e.public_id).stages if any(c.key == key for c in st.columns)),
        None,
    )


def item_lock(e: Exercise, item: stages.Gate | stages.Outcome) -> Lock:
    """A gate's or an outcome's settings and removal: fixed once its
    stage is published; a gate whose Review Robin session has opened
    stays fixed even after a revert (ruling 29)."""
    if isinstance(item, stages.Gate):
        state, line = workflow.gate_sent(e.public_id, item.key)
        if workflow.gate_opened(state, line):
            return Lock(
                True,
                "Its Review Robin session has opened: the gate keeps its settings",
                opened=True,
            )
    st = _stage_of(e, item.key)
    return _published(e, st) if st else OPEN


def cells_lock(e: Exercise, gate: stages.Gate) -> Lock:
    """A gate's entries on Dossiers: fixed once its session has opened,
    as Process says (AD-04)."""
    state, line = workflow.gate_sent(e.public_id, gate.key)
    if workflow.gate_opened(state, line):
        return Lock(True, "Its Review Robin session has opened: who it entered is fixed")
    return OPEN


def cells_locks(e: Exercise) -> Callable[[stages.Gate], Lock]:
    """``cells_lock`` for one page: each gate's state read once, however
    many of its cells Dossiers draws (Codex on #4361: a read per cell was
    a query per dossier and gate)."""
    seen: dict[str, Lock] = {}

    def lock(gate: stages.Gate) -> Lock:
        if gate.key not in seen:
            seen[gate.key] = cells_lock(e, gate)
        return seen[gate.key]

    return lock


def release_lock(e: Exercise, outcome: stages.Outcome) -> Lock:
    """An outcome's Released switch (AD-21): off while an email its release
    sends is owed on Emails, or Process has it reach nobody (R8). A release
    already made, or waiting for its time, can be withdrawn."""
    owed = [m.name for m in workflow.outcome_emails(e.public_id, outcome.key) if not m.ok]
    why = "Write its emails on Emails first: " + "; ".join(owed) if owed else ""
    if not outcome.reaches:
        why = (
            "It reaches nobody: tick Update timeline for Applicants or Evaluators on Process first"
        )
    if outcome.released or outcome.opens:
        # Withdrawn and released again, it waits on them too (Codex).
        return Lock(False, owed=why)
    return Lock(True, why) if why else OPEN


def blind_lock(e: Exercise) -> Lock:
    """Blind review, fixed once the first stage holding a gate is
    published (author, 2026-11-18; AD-05), and by a gate whose Review Robin
    session has opened, which a revert to draft does not undo (AP9): its
    evaluators already read the dossiers one way."""
    plan = stages.plan_of(e.public_id)
    for c in plan.columns:
        if isinstance(c, stages.Gate) and workflow.gate_opened(
            *workflow.gate_sent(e.public_id, c.key)
        ):
            return Lock(
                True, "A gate's Review Robin session has opened: blind review is fixed", opened=True
            )
    for st in plan.stages:
        if st.status == "Published" and any(isinstance(c, stages.Gate) for c in st.columns):
            return Lock(True, "A stage holding a gate is published: blind review is fixed")
    return OPEN


def revert_warnings(e: Exercise, st: stages.Stage) -> tuple[str, ...]:
    """What a revert to draft leaves as it is (author, 2026-11-18): an
    opened gate stays fixed; submitted applications stay submitted."""
    out: list[str] = []
    for c in st.columns:
        if isinstance(c, stages.Gate):
            state, line = workflow.gate_sent(e.public_id, c.key)
            if workflow.gate_opened(state, line):
                out.append(f"Gate {c.number}'s Review Robin session has opened: it stays fixed.")
    if st.form:
        n = workflow.counts_of(e.public_id).submitted  # the one count (AD-41)
        if n:
            stays = "application stays" if n == 1 else "applications stay"
            out.append(f"{n:,} submitted {stays} submitted.")
    return tuple(out)


@dataclass(frozen=True)
class StageRow:
    """A stage as the timeline's operator part shows it (segment AD1K):
    its status; for a draft, what blocks publishing, the first stage's
    setup linked to where each is set (``setup``, page and label); for an
    overdue one, what it still waits on."""

    stage: stages.Stage
    status: str
    blocking: tuple[str, ...]
    setup: tuple[tuple[str, str], ...]
    waiting: tuple[str, ...]
    # The timeline's warnings, on the first stage's draft row (segment AD2K).
    warnings: tuple[str, ...] = ()


def stage_rows(exercise: Exercise) -> list[StageRow]:
    """Each stage's row for the timeline's operator part."""
    plan = stages.plan_of(exercise.public_id).stages
    missing = sample_data.setup_missing(exercise)
    # The first stage's setup is listed with links to where each is set;
    # its problems leave out what that list says.
    linked = {f"{label} is not set." for label, _ in missing}
    if any(label == "Dates" for label, _ in missing) and plan:
        linked.add(f"{plan[0].label} has no start and end.")
    if any(label == "Application form" for label, _ in missing):
        linked.add("The application form has no questions.")
    rows: list[StageRow] = []
    for i, st in enumerate(plan):
        status = stage_status(exercise, st)
        draft = status == "Draft"
        blocking = publish_problems(exercise, st) if draft else ()
        setup: tuple[tuple[str, str], ...] = ()
        warnings: tuple[str, ...] = ()
        if i == 0 and draft:
            blocking = tuple(p for p in blocking if p not in linked)
            setup = tuple(missing)
            warnings = timeline_checks.of(exercise.public_id).warnings
        waiting = outstanding(exercise, st) if status == "Overdue" else ()
        rows.append(StageRow(st, status, blocking, setup, waiting, warnings))
    return rows


#: Exercise states in their order of life, for a tally's chips.
STATUS_ORDER = ("Draft", "Published", "Completed", "Closed", "Archived")


def status_counts(
    exercises: Iterable[Exercise], now: datetime | None = None
) -> list[tuple[str, int]]:
    """How many of `exercises` stand in each status, in `STATUS_ORDER`,
    keeping the empty ones (the Operator Lobby's Exercises card, AD1T).
    Archived has no count: the Archive holds those (author, 2027-01-02)."""
    counts = Counter(exercise_status(e, now) for e in exercises)
    return [(s, counts[s]) for s in STATUS_ORDER if s != "Archived"]


def status_tally(
    exercises: Iterable[Exercise], now: datetime | None = None
) -> list[tuple[str, int]]:
    """How many of `exercises` stand in each status, in `STATUS_ORDER`,
    leaving out the empty ones (Admin's Exercises Overview)."""
    counts = Counter(exercise_status(e, now) for e in exercises)
    return [(s, counts[s]) for s in STATUS_ORDER if counts[s]]
