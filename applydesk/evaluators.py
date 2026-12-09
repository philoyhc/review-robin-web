"""Which dossiers an evaluator may open, and at which gates (segment AD5;
rulings 9, 27, 79).

An evaluator opens a dossier they are paired with at a gate whose window is
open: from the gate's send until its results are in (author, 2026-12-09).
The pairs are the gate's as the pages read them (``stages.assignments``:
stored once reconciled, filled until then), matched by email against the
signed-in identity's UPN, mail and email, casefolded, as Review Robin
matches its reviewers. The `/me` dossier page, its photo route and the
`/me` exercise page all ask here, so they cannot disagree. Operators open
every dossier; that check is the route's (`gate.operates`).
"""

from __future__ import annotations

from dataclasses import dataclass

from applydesk import rr_store, sample_data, stages
from cordware.identity import Identity

#: A gate's states in which its evaluators read their dossiers: sent, and
#: not yet concluded (author, 2026-12-09). *Results in* closes it.
OPEN_STATES = frozenset({"sent", "opened", "closed", "detached"})


@dataclass(frozen=True)
class Reviewing:
    """One gate in its window, and the dossiers the evaluator is paired
    with there, in the gate's order."""

    gate: stages.Gate
    dossiers: tuple[stages.Dossier, ...]


def addresses(identity: Identity | None) -> frozenset[str]:
    """The identity's addresses a pair may name: its UPN, mail and email,
    casefolded; none for a signed-out request or an identity without one."""
    if identity is None:
        return frozenset()
    found = (identity.upn, identity.mail, identity.email)
    return frozenset(a.strip().casefold() for a in found if a and a.strip())


def reviewing(exercise: sample_data.Exercise, identity: Identity | None) -> tuple[Reviewing, ...]:
    """Each of the exercise's gates in its window where the identity is
    paired, with the dossiers it may open there; () for none."""
    mine = addresses(identity)
    if not mine:
        return ()
    out: list[Reviewing] = []
    for column in stages.plan_of(exercise.public_id).columns:
        if not isinstance(column, stages.Gate):
            continue
        if rr_store.kept(exercise.public_id, column.key).state not in OPEN_STATES:
            continue
        rows, _ = stages.assignments(exercise.public_id, column)
        seen: dict[str, stages.Dossier] = {}
        for pair in stages.pairs_of(rows):
            dossier = pair.of.dossier
            # A hand-made dossier has no `/me` page: operators only
            # (author, 2026-12-09).
            if dossier.application is None or not dossier.public_id:
                continue
            if pair.email and pair.email.strip().casefold() in mine:
                seen.setdefault(dossier.public_id, dossier)
        if seen:
            out.append(Reviewing(column, tuple(seen.values())))
    return tuple(out)


def gates_for(
    exercise: sample_data.Exercise, identity: Identity | None, dossier_id: str
) -> tuple[str, ...]:
    """The keys of the gates in their window where the identity is paired
    with the dossier (its Dossier ID); () when none admits it."""
    return tuple(
        r.gate.key
        for r in reviewing(exercise, identity)
        if any(d.public_id == dossier_id for d in r.dossiers)
    )
