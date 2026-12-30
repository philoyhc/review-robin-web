"""The User Lobby's rows (segment AD4H): one per exercise the person
takes part in, each with its current stage and a pill per form they
answer. The template draws them and decides nothing.

- **Who has a row**: an exercise that invites the person (the invite list,
  or a dossier made for them by Create dossiers), or one they hold an
  application in. An open call is not listed until they start there.
- **Current stage**: the stage under way, with *Closes <day>*; before the
  first or between two, the next, with *Opens <day>* (author, 2026-11-29);
  after the last, the last, with *Closed <day>*; a Closed exercise, *Closed*.
  The Form's window is its stage's (segment AD2Z). An Outcome, a
  milestone, reads *On <day>* wherever it falls.
- **Pills**: each application, titled as the published form and numbered
  when there are several, its state after the label; then *Start* for the
  next one while the form takes it, the person holds no draft, and their
  live applications are fewer than *Max dossiers per person*; or, for a
  person with dossiers (segment AD4F), while one of theirs is free. An invited
  person with none reads *Not open yet* or *Closed*.

The exercise's and the application's own pages take an application's name
and date from here too (`names`, `since`).
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date

from sqlalchemy import select

from applydesk import (
    candidates,
    clock,
    db,
    evaluators,
    form_store,
    sample_data,
    stages,
    submissions,
    timeline,
    workflow,
)
from applydesk.eligibility import Reason
from applydesk.models import Exercise as ExerciseRow
from applydesk.tones import tone

#: The label a form with no title of its own goes by.
UNTITLED = "Application form"

#: The tone of the pill for a form the person may start: outlined, an action.
START = "start"


@dataclass(frozen=True)
class Pill:
    """One form the person answers: its label, its state, the tone for
    that state, and the app-relative path it links."""

    label: str
    state: str
    tone: str
    href: str


@dataclass(frozen=True)
class Row:
    exercise: sample_data.Exercise
    stage: str
    stage_line: str
    pills: tuple[Pill, ...]


@dataclass(frozen=True)
class _Form:
    """What the rows read of an exercise's form, in one session."""

    title: str
    most: int


def _form(public_id: str) -> _Form:
    session = db.new_session()
    try:
        row = session.scalar(select(ExerciseRow).where(ExerciseRow.public_id == public_id))
        if row is None:
            return _Form(UNTITLED, 1)
        version = form_store.current_version(session, row)
        title = form_store.as_form(version).title.strip() if version is not None else ""
        return _Form(title or UNTITLED, candidates.per_person(session, public_id))
    finally:
        session.close()


def names(apps: Iterable[sample_data.Application]) -> dict[str, str]:
    """What the person's own applications in one exercise go by on their
    pages, by public ID (author, 2026-12-30): *Application 1*, *Application
    2*, in the order started. The page already says which exercise."""
    return {a.public_id: f"Application {n}" for n, a in enumerate(apps, start=1)}


def since(a: sample_data.Application, zone: str | None) -> str:
    """When the application came to its state, to read after it: when it was
    submitted or withdrawn, or, for a draft, when it was started."""
    if a.state == "Draft":
        return f"started {clock.day_and_time(a.started_at, zone)}" if a.started_at else ""
    at = a.withdrawn_at if a.state == "Withdrawn" else a.submitted_at
    return clock.day_and_time(at, zone) if at else ""


def _day(at: date) -> str:
    return f"{clock.short(at)} {at.year}"


def current_stage(e: sample_data.Exercise, today: date | None = None) -> tuple[str, str]:
    """The row's *Current stage* and the line under it (author, 2026-11-29):
    the stage under way with *Closes <day>*; else, before the first or in a
    gap between two, the next with *Opens <day>*; after the last, the last
    with *Closed <day>*. A closed exercise reads *Exercise closed*; an Outcome,
    *On <day>*."""
    if e.state == "Closed":
        return "Exercise closed", ""
    t = timeline.of(e, today, applicant=True)
    form = next((st.number for st in stages.plan_of(e.public_id).stages if st.form), None)

    def line(word: str, day: date | None, s: timeline.StageView) -> str:
        return f"{'On' if s.milestone else word} {_day(day)}" if day else ""

    dated = [(s, s.start, s.end) for s in t.stages if s.start and s.end]
    if not dated:
        # No stage dated yet: the form's stage, if any, else not started.
        held = next((s for s in t.stages if s.number == form), None)
        return (held.name, "") if held else ("Not started", "")
    for s, opens, closes in dated:
        if opens and closes and opens <= t.today <= closes:
            return s.name, line("Closes", closes, s)
    ahead = [(s, opens) for s, opens, _ in dated if opens and opens > t.today]
    if ahead:
        s, opens = min(ahead, key=lambda pair: pair[1] or t.today)
        return s.name, line("Opens", opens, s)
    s, _, closes = max(dated, key=lambda row: row[2] or t.today)
    return s.name, line("Closed", closes, s)


def _not_yet(e: sample_data.Exercise) -> bool:
    """Whether the form has yet to open: never opened on Home. Home's *Open
    form* is the switch, as the server's (`submissions.is_open`); an open
    time ahead does not hold it shut (AD4C)."""
    return workflow.form_state(e) == "Draft"


def pills(
    e: sample_data.Exercise,
    apps: list[sample_data.Application],
    admitted: bool,
    person_id: int | None,
    form: _Form,
    by_dossier: bool = False,
) -> tuple[Pill, ...]:
    """The person's pills on one exercise's row, as the module says;
    ``by_dossier``, that each application is for a dossier of theirs."""
    live = [a for a in apps if a.state != "Withdrawn"]
    has_draft = any(a.state == "Draft" for a in apps)
    refusal = submissions.start_refusal(e.public_id, person_id) if admitted else "not_admitted"
    offer = admitted and refusal == ""
    if not by_dossier:  # else a free dossier is all it takes (segment AD4F)
        offer = offer and not has_draft and len(live) < form.most
    count = len(apps) + (1 if offer else 0)

    def label(n: int) -> str:
        return f"{form.title} {n}" if count > 1 else form.title

    base = f"/me/exercises/{e.public_id}"
    out = [
        Pill(label(n), a.state, tone(a.state), f"{base}/applications/{a.public_id}")
        for n, a in enumerate(apps, start=1)
    ]
    if offer:
        out.append(Pill(label(len(apps) + 1), "Start", START, base))
    elif admitted and not apps:
        waits = e.closed_at is None and refusal in ("no_form", "no_dossier")
        waits = waits or _not_yet(e)
        state = "Not open yet" if waits else "Closed"
        out.append(Pill(label(1), state, "mute" if state == "Not open yet" else tone(state), base))
    return tuple(out)


def rows(
    person_id: int | None,
    admitted: Iterable[tuple[sample_data.Exercise, Reason]],
    mine: Iterable[sample_data.Application],
    live: Iterable[sample_data.Exercise],
    reviewing: Mapping[str, evaluators.Count] | None = None,
) -> tuple[Row, ...]:
    """A row per exercise the person takes part in, newest created first,
    so an operator's edit never moves a row. ``reviewing`` counts, by
    exercise, the dossiers the person reviews there now (segment AD5) or
    reads again as a past evaluator (segment AD2V): such an exercise is
    listed, with a *Dossiers to review* pill to its page, or *Dossiers
    reviewed* when none is reviewed now."""
    reviewing = reviewing or {}
    by_id = {e.public_id: e for e in live}
    why: dict[str, Reason] = {}
    for e, reason in admitted:
        by_id.setdefault(e.public_id, e)
        why[e.public_id] = reason
    held: dict[str, list[sample_data.Application]] = {}
    for a in mine:
        held.setdefault(a.exercise_id, []).append(a)
    listed = sample_data.newest_first(
        e
        for i, e in by_id.items()
        if i in held or why.get(i) in ("invited", "dossier") or reviewing.get(i)
    )
    out: list[Row] = []
    for e in listed:
        form = _form(e.public_id)
        stage, line = current_stage(e)
        apps = held.get(e.public_id, [])
        held_pills = pills(
            e, apps, e.public_id in why, person_id, form, why.get(e.public_id) == "dossier"
        )
        count = reviewing.get(e.public_id)
        if count:
            # Segment AD5: an evaluator's way to the dossiers they review,
            # or read again after their gate (Codex on cordware#247).
            label = "Dossiers to review" if count.now else "Dossiers reviewed"
            held_pills += (Pill(label, str(count.n), "info", f"/me/exercises/{e.public_id}"),)
        out.append(Row(e, stage, line, held_pills))
    return tuple(out)
