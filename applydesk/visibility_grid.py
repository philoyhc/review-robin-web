"""The Visibility page's grid (segment AD2V rung 2, the scaffold): every
dossier item a view may name, as rows, and every view, as columns, read
from the exercise's Form, its dossier fields and its plan's gates and
outcomes (ruling 79; `applydesk/guide/segment_AD2V_dossier_visibility.md`).

Each cell reads `visibility`: the stored views, or before the exercise's
first save each gate's *Shown to evaluators* items (rung 4 saves them).
"""

from __future__ import annotations

from dataclasses import dataclass

from applydesk import dossier_fields, sample_data, stages, visibility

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
    since: int  # the place of the gate or outcome that writes it; -1 for the form's and fields'
    seeded: bool  # now *Shown to evaluators*: in every gate's view at the migration
    ceilinged: bool  # a form question or dossier field, which carries a ceiling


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
    columns = stages.plan_of(exercise_id).columns
    views: list[View] = []
    later: list[Group] = []
    for at, column in enumerate(columns):
        title = _label(column)
        if isinstance(column, stages.Gate):
            views.append(View(column.key, title, "evaluators", at, False))
            rows = [
                Item(f"{column.key}.{r.key}", r.name or f"Result {n}", "Result", at, False, False)
                for n, r in enumerate(column.results, 1)
            ]
            rows.append(
                Item(f"{column.key}.entry", "Entry and its reason", "Entry", at, False, False)
            )
            later.append(Group(title, tuple(rows)))
        else:
            for audience, _ in AUDIENCES:
                views.append(View(f"{column.key}:{audience}", title, audience, at, True))
            later.append(
                Group(
                    title,
                    (
                        Item(
                            f"{column.key}.reason", "Decision's reason", "Reason", at, False, False
                        ),
                    ),
                )
            )
    questions = tuple(
        Item(c.key, c.label, "Photo" if c.type == "photo" else "Question", -1, c.shown, True)
        for c in sample_data.form_cards(exercise_id)
        if c.kind == "field" and c.type != "text" and c.label and c.key
    )
    fields = tuple(
        Item(f.key, f.label, "Dossier field", -1, f.shown, True)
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
    exercise's first save, each gate's *Shown to evaluators* items. An
    outcome view on *Continue* names nothing of its own."""
    if not applies(item, view):
        return False
    if view.outcome and views.mode(view.key) == "continue":
        return False
    return item.key in views.view(view.key)


def unseen(views: visibility.Views, item: Item, grid_views: tuple[View, ...]) -> bool:
    """Whether no view shows the item: the page's flag (ruling 79)."""
    return not any(shows(views, item, v) for v in grid_views)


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
