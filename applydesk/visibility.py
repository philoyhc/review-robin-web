"""Who sees what of a dossier (segment AD2V; ruling 79), read from the
exercise's saved views.

A view is a set of dossier item keys: a gate's (``view`` the gate's key),
what its evaluators see during its window; an outcome's, per audience
(``<outcome>:candidates`` / ``<outcome>:evaluators``), what it opens once
released. Until an exercise's views are first saved on its Visibility
page, each gate's view is the items *Shown to evaluators* and each
outcome's is empty, so nothing changes on upgrade (the plan's Status).

An outcome's view follows the previous outcome's for the same audience
(``continue``, ``add`` or ``reset``); `current` resolves them in Process
order, so a *Reset* drops what came before and is never unioned back.
A form question's or dossier field's ceiling bounds every view.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from sqlalchemy import select

from applydesk import dossier_fields, sample_data, stages
from applydesk.models import DossierField, Exercise, FormCard, ViewItem, ViewMode
from applydesk.models import Visibility as VisibilityRow

#: An outcome's audiences, as its views name them.
CANDIDATES = "candidates"
EVALUATORS = "evaluators"
AUDIENCES = (CANDIDATES, EVALUATORS)

MODES = ("continue", "add", "reset")

#: A ceiling's value, and the audiences it bars (ruling 71).
CEILINGS: Mapping[str, frozenset[str]] = {
    "": frozenset(),
    EVALUATORS: frozenset({EVALUATORS}),
    CANDIDATES: frozenset({CANDIDATES}),
    "both": frozenset({EVALUATORS, CANDIDATES}),
}


def outcome_view(outcome_key: str, audience: str) -> str:
    return f"{outcome_key}:{audience}"


@dataclass(frozen=True)
class Views:
    """An exercise's views as stored, or as read before its first save."""

    saved: bool
    items: Mapping[str, frozenset[str]]  # view key -> item keys
    modes: Mapping[str, str]  # outcome view key -> mode
    ceilings: Mapping[str, str]  # item key -> ceiling ("" none)

    def view(self, key: str) -> frozenset[str]:
        return self.items.get(key, frozenset())

    def mode(self, key: str) -> str:
        return self.modes.get(key, "continue")


def _shown_items(exercise_id: str) -> frozenset[str]:
    """The items *Shown to evaluators* now: every gate's view before the
    exercise's first save."""
    questions = {
        c.key
        for c in sample_data.form_cards(exercise_id)
        if c.kind == "field" and c.type != "text" and c.label and c.key and c.shown
    }
    fields = {f.key for f in dossier_fields.of(exercise_id) if f.key and f.shown}
    return frozenset(questions | fields)


def _gate_keys(exercise_id: str) -> tuple[str, ...]:
    return tuple(c.key for c in stages.plan_of(exercise_id).columns if isinstance(c, stages.Gate))


def of(exercise_id: str) -> Views:
    """The exercise's views."""
    from applydesk import db  # the pages' sessions; the services take one

    session = db.new_session()
    try:
        row_id = session.scalar(select(Exercise.id).where(Exercise.public_id == exercise_id))
        if row_id is None:
            saved = False
            stored: list[tuple[str, str]] = []
            modes: dict[str, str] = {}
            ceilings: dict[str, str] = {}
        else:
            saved = (
                session.scalar(select(VisibilityRow.id).where(VisibilityRow.exercise_id == row_id))
                is not None
            )
            stored = [
                (v, i)
                for v, i in session.execute(
                    select(ViewItem.view, ViewItem.item).where(ViewItem.exercise_id == row_id)
                )
            ]
            modes = {
                v: m
                for v, m in session.execute(
                    select(ViewMode.view, ViewMode.mode).where(ViewMode.exercise_id == row_id)
                )
            }
            ceilings = {
                k: c
                for model in (FormCard, DossierField)
                for k, c in session.execute(
                    select(model.key, model.ceiling).where(
                        model.exercise_id == row_id, model.retired_at.is_(None)
                    )
                )
                if c
            }
    finally:
        session.close()
    items: dict[str, set[str]] = {}
    if saved:
        for view, item in stored:
            items.setdefault(view, set()).add(item)
    else:
        shown = _shown_items(exercise_id)
        for gate in _gate_keys(exercise_id):
            items[gate] = set(shown)
    return Views(
        saved,
        {k: frozenset(v) for k, v in items.items()},
        modes,
        ceilings,
    )


def _bounded(views: Views, items: Iterable[str], audience: str) -> frozenset[str]:
    """``items`` less any whose ceiling bars ``audience``."""
    return frozenset(
        i for i in items if audience not in CEILINGS.get(views.ceilings.get(i, ""), ())
    )


def gate_view(views: Views, gate_key: str) -> frozenset[str]:
    """What the gate's evaluators see during its window."""
    return _bounded(views, views.view(gate_key), EVALUATORS)


def current(views: Views, outcome_keys: Iterable[str], audience: str) -> frozenset[str]:
    """The audience's view after the outcomes released to it, given in
    Process order: each continues, adds to or resets the one before."""
    shown: frozenset[str] = frozenset()
    for outcome in outcome_keys:
        key = outcome_view(outcome, audience)
        own = views.view(key)
        mode = views.mode(key)
        if mode == "reset":
            shown = own
        elif mode == "add":
            shown = shown | own
        # "continue" keeps what the previous outcome showed.
    return _bounded(views, shown, audience)
