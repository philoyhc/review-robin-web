"""Who sees what of a dossier (segment AD2V; ruling 79), read from the
exercise's saved views.

A view is a set of dossier item keys: a gate's (``view`` the gate's key),
what its evaluators see during its window; an outcome's, per audience
(``<outcome>:candidates`` / ``<outcome>:evaluators``), what it opens once
released. Until an exercise's views are first saved on its Visibility
page, each gate's view is its seed (``SEED``: what *Shown to evaluators*
showed before the switch retired, kept by the migration that dropped it;
a sample's, by `seed`) and each outcome's is empty.

An outcome's view follows the previous outcome's for the same audience
(``continue``, ``add`` or ``reset``); `current` resolves them in Process
order, so a *Reset* drops what came before and is never unioned back.
A form question's or dossier field's ceiling bounds every view.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from applydesk import sample_data, stages
from applydesk.models import DossierField, Exercise, FormCard, Person, ViewItem, ViewMode
from applydesk.models import Visibility as VisibilityRow

#: An outcome's audiences, as its views name them.
CANDIDATES = "candidates"
EVALUATORS = "evaluators"
AUDIENCES = (CANDIDATES, EVALUATORS)

MODES = ("continue", "add", "reset")

#: The seed's view key: every gate's view until the first save.
SEED = "*"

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
            if view != SEED:  # a save replaces the seed; never read after
                items.setdefault(view, set()).add(item)
    else:
        seeded = {item for view, item in stored if view == SEED}
        items[SEED] = seeded
        for gate in _gate_keys(exercise_id):
            items[gate] = set(seeded)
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


def current(
    views: Views,
    outcome_keys: Iterable[str],
    audience: str,
    admit: Callable[[str, frozenset[str]], frozenset[str]] | None = None,
) -> frozenset[str]:
    """The audience's view after the outcomes released to it, given in
    Process order: each continues, adds to or resets the one before.
    ``admit`` keeps of an outcome's own items those it may still name, so
    an item read against the wrong outcome is never carried on (Codex on
    #4465)."""
    shown: frozenset[str] = frozenset()
    for outcome in outcome_keys:
        key = outcome_view(outcome, audience)
        own = views.view(key)
        if admit is not None:
            own = admit(outcome, own)
        mode = views.mode(key)
        if mode == "reset":
            shown = own
        elif mode == "add":
            shown = shown | own
        # "continue" keeps what the previous outcome showed.
    return _bounded(views, shown, audience)


def seed_sample(session: Session, exercise: Exercise, actor: Person | None) -> int:
    """Store a sample's seed, the questions it showed evaluators before
    views (`applydesk.seed`). Returns the items added. Flushes."""
    return seed(session, exercise, sample_data.sample_seen(exercise.public_id), actor)


def seed(
    session: Session, exercise: Exercise, keys: Iterable[str], actor: Person | None = None
) -> int:
    """Store ``keys`` as the exercise's seed, once: not after its views are
    saved, nor over a seed already kept; audited as
    ``exercise.visibility_seeded``. Returns the items added. Flushes."""
    from applydesk import audit

    kept = session.scalar(select(VisibilityRow.id).where(VisibilityRow.exercise_id == exercise.id))
    held = session.scalar(
        select(ViewItem.id).where(ViewItem.exercise_id == exercise.id, ViewItem.view == SEED)
    )
    if kept is not None or held is not None:
        return 0
    items = sorted(set(keys))
    session.add_all(ViewItem(exercise_id=exercise.id, view=SEED, item=k) for k in items)
    session.flush()
    audit.write_event(
        session,
        event_type="exercise.visibility_seeded",
        actor=actor,
        exercise=exercise,
        payload=audit.counts(items=len(items)),
    )
    session.flush()
    return len(items)


class Refused(Exception):
    """A save the page should not make, with the words to show and a key."""

    def __init__(self, message: str, key: str) -> None:
        super().__init__(message)
        self.key = key


def revision(exercise_id: str) -> int:
    """How many times the exercise's views were saved: the page sends the
    one it opened at, and a save from an older one is refused."""
    from applydesk import db

    session = db.new_session()
    try:
        found = session.scalar(
            select(VisibilityRow.revision)
            .join(Exercise, Exercise.id == VisibilityRow.exercise_id)
            .where(Exercise.public_id == exercise_id)
        )
    finally:
        session.close()
    return found or 0


def save(
    session: Session,
    public_id: str,
    opened: int,
    items: Mapping[str, Iterable[str]],
    modes: Mapping[str, str],
    ceilings: Mapping[str, str],
    actor: Person | None,
    *,
    allowed: Callable[[str, str], bool],
    ceilinged: frozenset[str],
    outcome_views: frozenset[str],
) -> int:
    """Keep the exercise's views (the page's whole grid), if no save came
    between (``opened``); the new revision. ``allowed(view, item)`` says
    whether the page offers that cell, read under the lock; ``ceilinged``
    the items that carry a ceiling. A view whose mode is *Continue* keeps
    no items of its own. Flushed, not committed: the caller's transaction
    holds it and its audit."""
    from applydesk import audit, panels_store

    exercise = panels_store.lock(session, public_id)
    if exercise.archived_at is not None:
        raise Refused("Archived: restore it to change it.", "archived")
    row = session.scalar(select(VisibilityRow).where(VisibilityRow.exercise_id == exercise.id))
    if (row.revision if row is not None else 0) != opened:
        raise Refused(
            "Not saved: the views were saved since the page opened. Reload to see them.", "stale"
        )
    for view, mode in modes.items():
        if mode not in MODES or view not in outcome_views:
            raise Refused("A view's mode is not one of the choices.", "bad_mode")
    for key, ceiling in ceilings.items():
        if ceiling not in CEILINGS or key not in ceilinged:
            raise Refused("A ceiling is not one of the choices.", "bad_ceiling")
    kept: set[tuple[str, str]] = set()
    for view, keys in items.items():
        audience = view.split(":", 1)[1] if ":" in view else EVALUATORS
        if ":" in view and modes.get(view, "continue") == "continue":
            continue
        for item in keys:
            if not allowed(view, item):
                raise Refused("A view names an item it cannot show. Reload the page.", "stale")
            if audience in CEILINGS[ceilings.get(item, "")]:
                raise Refused(
                    "An item's ceiling bars a view that shows it: untick it, or lift the ceiling.",
                    "ceiling",
                )
            kept.add((view, item))
    # The ceilings first: a question with no stored row (a sample's form
    # never saved on Form) cannot hold one.
    for model in (FormCard, DossierField):
        rows = {
            r.key: r
            for r in session.scalars(
                select(model).where(model.exercise_id == exercise.id, model.retired_at.is_(None))
            )
        }
        for key, r in rows.items():
            r.ceiling = ceilings.get(key, "")
    stored = {
        r
        for model in (FormCard, DossierField)
        for r in session.scalars(
            select(model.key).where(model.exercise_id == exercise.id, model.retired_at.is_(None))
        )
    }
    missing = [k for k, c in ceilings.items() if c and k not in stored]
    if missing:
        raise Refused("Save the Form once before giving its questions a ceiling.", "unsaved_form")
    session.execute(delete(ViewItem).where(ViewItem.exercise_id == exercise.id))
    session.execute(delete(ViewMode).where(ViewMode.exercise_id == exercise.id))
    session.add_all(ViewItem(exercise_id=exercise.id, view=v, item=i) for v, i in sorted(kept))
    session.add_all(
        ViewMode(exercise_id=exercise.id, view=v, mode=m)
        for v, m in sorted(modes.items())
        if m != "continue"
    )
    if row is None:
        row = VisibilityRow(exercise_id=exercise.id, revision=0)
        session.add(row)
    row.revision += 1
    row.saved_at = datetime.now(UTC)
    session.flush()
    audit.write_event(
        session,
        event_type="exercise.visibility_saved",
        actor=actor,
        exercise=exercise,
        payload=audit.counts(
            items=len(kept),
            ceilings=sum(1 for c in ceilings.values() if c),
            modes=sum(1 for m in modes.values() if m != "continue"),
        ),
        context={"revision": row.revision},
    )
    return row.revision
