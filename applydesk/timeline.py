"""The exercise's timeline as Home and the applicant's page draw it
(segment AD1I): each stage with its dates, its state against today, how
far today is through it, and its items in words every participant
reads (segment AD1S: each item names its audience, never *you*).
Nothing operator-only goes in (panels, rules, pairs, modes), so one shape
serves both pages. Today is `sample_data.today`'s.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import date

from applydesk import clock, locks, sample_data, stages
from applydesk.sample_data import Exercise


@dataclass(frozen=True)
class Item:
    """One line of a stage: *applicants*, *milestone*, *step*, *outcome*,
    *outcome-due* or *next* (the stage under way's first outcome due, AD1S),
    with its kicker (e.g. "Outcome · released 6 Nov") and its text; or one an
    operator added, *announcement* or *milestone*, with its title."""

    kind: str
    kicker: str
    text: str
    title: str = ""


@dataclass(frozen=True)
class Added:
    """An entry an operator added (`entries`), and its day."""

    day: date
    item: Item


@dataclass(frozen=True)
class StageView:
    number: int
    name: str
    start: date | None
    end: date | None
    when: str  # "1–30 Sep 2026", or "Dates not set"
    state: str  # Closed, Done, Now, Next
    progress: float  # how far today is through it, 0 to 1
    items: tuple[Item, ...]
    #: An Outcome's stage: one date, drawn as a dot, not a span (AD2Z).
    milestone: bool = False


@dataclass(frozen=True)
class Timeline:
    stages: tuple[StageView, ...]
    start: date | None
    end: date | None
    today: date
    #: What operators added, where no stage is there to hold it.
    posted: tuple[Item, ...] = ()

    @property
    def now(self) -> StageView | None:
        return next((s for s in self.stages if s.state == "Now"), None)

    @property
    def dates(self) -> str:
        """The whole timeline's days, e.g. "1 Sep – 4 Dec 2026"; "" undated."""
        return clock.span(self.start, self.end) if self.start and self.end else ""

    @property
    def today_text(self) -> str:
        """Where today falls, in words: the track's marker for a reader
        who cannot see it."""
        when = clock.short(self.today)
        if self.now:
            return f"Today, {when}, is in {self.now.name}."
        dated = [s for s in self.stages if s.start and s.end]
        if not dated:
            return ""
        before = [s for s in dated if s.end and s.end < self.today]
        after = [s for s in dated if s.start and s.start > self.today]
        if before and after:
            return f"Today, {when}, is between {before[-1].name} and {after[0].name}."
        return (
            f"Today, {when}, is before {after[0].name}."
            if after
            else f"Today, {when}, is after {before[-1].name}."
        )


def _items(st: stages.Stage, e: Exercise, applicant: bool = False) -> tuple[Item, ...]:
    out: list[Item] = []
    if st.form:
        out.append(Item("applicants", "Applicants", "Apply online with the application form."))
        # The form's close as the timeline holds it (segment AD4C): an
        # exercise made with New exercise has no sample fields to read.
        if (closes := stages.closes_text(e.public_id)) != "Not set":
            close = f"Applications close {closes}."
            out.append(Item("milestone", "Milestone", close))
    for c in st.columns:
        if isinstance(c, stages.Gate):
            # A gate not shown to candidates is not on theirs (AD2Z rung 7e).
            if applicant and not c.shown:
                continue
            out.append(Item("step", "Step", f"{c.label}." if c.label else "A step."))
        else:
            # Released to applicants: its values are theirs to read; one
            # released to anyone else reads as still to come (cold read).
            when, _, to = c.released.partition(" · ")
            if c.released and (not to or "applicants" in to.lower()):
                vs = list(c.values)
                values = ", ".join(vs[:-1]) + (" or " if len(vs) > 1 else "") + vs[-1] if vs else ""
                text = f"{c.label}: {values}." if values else f"{c.label}."
                out.append(Item("outcome", f"Outcome · released {when}", text))
            else:
                expected = e.expected_outcome  # the applicants' estimate, not Process's due
                kicker = "Outcome" + (f" · expected {expected}" if expected != "Not set" else "")
                out.append(Item("outcome-due", kicker, f"{c.label}."))
    return tuple(out)


def _put(views: list[StageView], added: tuple[Added, ...]) -> list[StageView]:
    """Each entry in the last stage begun by its day, after the stage's own
    items and in day order; before the first has begun, in the first."""
    out = list(views)
    for a in sorted(added, key=lambda a: a.day):
        at = max((i for i, v in enumerate(out) if v.start and v.start <= a.day), default=0)
        out[at : at + 1] = [replace(v, items=(*v.items, a.item)) for v in out[at : at + 1]]
    return out


def of(
    e: Exercise,
    today: date | None = None,
    applicant: bool = False,
    added: tuple[Added, ...] = (),
) -> Timeline:
    """The exercise's timeline from Process's stages (Semantics, AD1I),
    against `today`, else the clock's in the exercise's timezone (AD-40);
    for an ``applicant``, only the stages *Shown to candidates* (ruling 46).
    ``added`` is what operators put on it (`entries.on_timeline`).
    Create dossiers is on neither page's timeline: a setup stage, Home
    gives it the operator's lead row (segment AD2Z, `home_ops.lead`)."""
    today = today or sample_data.today(e)
    plan = stages.plan_of(e.public_id)
    kept = [st for st in plan.stages if not st.candidates and (st.shown or not applicant)]
    # A stage's declared start and end (segment AD1K): typed, no parsing.
    spans: list[tuple[date | None, date | None]] = [
        (st.when.start.date(), st.when.end.date()) if st.when and st.when.valid else (None, None)
        for st in kept
    ]
    known = [d for span in spans for d in span if d]
    start, end = (min(known), max(known)) if known else (None, None)
    views: list[StageView] = []
    for st, (s, f) in zip(kept, spans, strict=True):
        d = (f - s).days + 1 if s and f else 0
        if s and f and f < today:
            state = "Closed" if st.form else "Done"
        elif s and f and s <= today <= f:
            state = "Now"
        else:
            state = "Next"
        # Counted in days, a stage's last day in it.
        progress = ((today - s).days + 0.5) / d if state == "Now" and s and d else 0.0
        when = clock.span(s, f) if s and f else "Dates not set"
        items = _items(st, e, applicant)
        if state == "Now":
            items = _next_in(items)
        milestone = st.kind == "outcome"
        views.append(StageView(st.number, st.label, s, f, when, state, progress, items, milestone))
    alone = () if views else tuple(a.item for a in sorted(added, key=lambda a: a.day))
    return Timeline(tuple(_put(views, added)), start, end, today, alone)


def _next_in(items: tuple[Item, ...]) -> tuple[Item, ...]:
    """The stage under way's first outcome due, as its *Next:* item
    (segment AD1S): what comes next, and when it is expected."""
    due = next((i for i in items if i.kind == "outcome-due"), None)
    if due is None:
        return items
    nxt = Item("next", "Next: " + due.kicker, due.text)
    return tuple(nxt if i is due else i for i in items)


def next_step(e: Exercise, t: Timeline) -> str:
    """The line under the timeline, only where the today marker cannot
    say it (segment AD1S): a draft, or no stage under way. While a stage
    is under way the timeline itself carries *Now* and *Next*, so none."""
    if locks.is_draft(e):  # by its state and its stages (Codex on cordware#230)
        return "A draft: the timeline is what participants will see once it is published."
    if t.now is not None or not t.stages:  # none to call done
        return ""
    ahead = next((s for s in t.stages if s.state == "Next"), None)
    if ahead is None:
        return "Every stage is done."
    return (
        f"Next: {ahead.name}, from {clock.short(ahead.start)}."
        if ahead.start
        else f"Next: {ahead.name}."
    )
