"""The User Lobby's rows (segment AD4H): one per exercise the person
takes part in, each with its current stage and a pill per form they
answer. The template draws them and decides nothing.

Rung 2 (the scaffold) draws today's admissions and applications in the
new table: the stage cell carries what the old *Open to me* line said,
and each application is a pill. Rung 3 builds who has a row, the current
stage and the pills as `applydesk/guide/segment_AD4H_user_lobby_revamp.md`
says.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass

from applydesk import sample_data
from applydesk.eligibility import Reason
from applydesk.tones import tone

#: Why an exercise admits the person, as the old *Open to me* chips said.
WHY: dict[str, str] = {"invited": "Invited", "dossier": "Dossier held", "open": "Open call"}


@dataclass(frozen=True)
class Pill:
    """One form the person answers: its label, its state, the chip tone
    for that state, and the app-relative path it links."""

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
    #: Shown in place of pills when there are none: why the person is listed.
    note: str = ""


def _stage(e: sample_data.Exercise, form_state: Callable[[sample_data.Exercise], str]) -> str:
    if e.state == "Closed":
        return "Closed"
    return "Applications open" if form_state(e) == "Open" else "Applications closed"


def rows(
    admitted: Iterable[tuple[sample_data.Exercise, Reason]],
    mine: Iterable[sample_data.Application],
    live: Iterable[sample_data.Exercise],
    form_state: Callable[[sample_data.Exercise], str],
) -> tuple[Row, ...]:
    """A row per exercise admitted or applied in, admitted first in their
    order, then the rest as the applications were started; each
    application a pill, numbered when there are several."""
    by_id = {e.public_id: e for e in live}
    why: dict[str, Reason] = {}
    order: list[str] = []
    for e, reason in admitted:
        by_id.setdefault(e.public_id, e)
        why[e.public_id] = reason
        order.append(e.public_id)
    held: dict[str, list[sample_data.Application]] = {}
    for a in mine:
        held.setdefault(a.exercise_id, []).append(a)
        if a.exercise_id not in order and a.exercise_id in by_id:
            order.append(a.exercise_id)
    out: list[Row] = []
    for public_id in order:
        e = by_id[public_id]
        apps = held.get(public_id, [])
        pills = tuple(
            Pill(
                label="Application form" + (f" {n}" if len(apps) > 1 else ""),
                state=a.state,
                tone=tone(a.state),
                href=f"/me/exercises/{public_id}/applications/{a.public_id}",
            )
            for n, a in enumerate(apps, start=1)
        )
        note = "" if pills else WHY.get(why.get(public_id, ""), "")
        out.append(Row(e, _stage(e, form_state), "", pills, note))
    return tuple(out)
