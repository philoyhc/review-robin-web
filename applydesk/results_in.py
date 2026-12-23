"""A real gate's results, brought in at *Pull final results* (segment AD6
rung 5; ruling 21): Review Robin's ``results.csv`` rows, as the browser
read them, become each result's value per dossier in ``gate_result_value``.

Each result collates one response field by the key Apply Desk sent
(``field_key``), its rows matched to dossiers by the reviewee key it sent:
the application ID, or the Dossier ID when the exercise was blind or the gate
confidential at the send (ruling 43). Either is taken, so changing those
settings afterward loses nothing. It is derived as the result says: a mean or median
(ruling 30's 0s left out on request), the lowest, highest, sum or count, the
share choosing one option, the most common option, or every answer joined.
Fewer answers than its *at least* leaves it blank. A field key no row
carries is named, and its results left blank. There is no mapping step:
Apply Desk sent the keys.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from applydesk import stages
from applydesk.models import (
    Application,
    Dossier,
    Gate,
    GateField,
    GateResult,
    GateResultValue,
    Pair,
)

#: What joins a string field's answers (``join``).
JOINED = " · "


@dataclass(frozen=True)
class Answer:
    """One submitted answer from ``results.csv``: the reviewee key it was
    given under, the response field's key and the value as stored."""

    reviewee: str
    field_key: str
    value: str
    # False for ``results.csv``'s ``not_asked``: a branch never asked this
    # evaluator, told apart from one who left it blank (segment 23G).
    asked: bool = True


@dataclass(frozen=True)
class Derived:
    """A result's value for one dossier: a number, text, or both (a
    headline mean keeps its note as text, as the seed's do)."""

    number: float | None
    text: str


def _exact(text: str) -> Decimal:
    """An answer read as an exact decimal; only called on one that reads
    as a finite number (``_number``)."""
    return Decimal(text.strip())


def _number(text: str) -> float | None:
    try:
        value = float(text)
    except ValueError:
        return None
    return value if value == value and abs(value) != float("inf") else None


def derive(
    how: str,
    values: list[str],
    *,
    value: str = "",
    at_least: int = 1,
    ignore_zero: bool = False,
    of: int = 0,
    not_asked: int = 0,
) -> Derived | None:
    """One result for one dossier from its answers (ruling 21); None for
    fewer than ``at_least`` (or none at all). ``of`` is how many evaluators
    the dossier was paired with, which a mean's note counts against; never
    fewer than answered. ``not_asked`` is how many a branch never asked,
    which the note says (Codex on #4446)."""
    answers = [v.strip() for v in values if v.strip()]
    if len(answers) < max(at_least, 1):
        return None
    if how == "count":
        return Derived(float(len(answers)), "")
    if how == "join":
        return Derived(None, JOINED.join(answers))
    if how == "mode":
        counted = Counter(answers)
        top = max(counted.values())
        # Ties go to the earliest answered, so the same file reads the same.
        return Derived(None, next(a for a in answers if counted[a] == top))
    if how == "share":
        chosen = sum(1 for a in answers if a.casefold() == value.strip().casefold())
        return Derived(round(100 * chosen / len(answers), 2), "")
    numbers = [n for n in (_number(a) for a in answers) if n is not None]
    if len(numbers) < max(at_least, 1):
        return None
    if how in ("mean", "median"):
        got, taken = stages.averaged(tuple(numbers), how, ignore_zero)
        # *At least* counts the scores it takes (ruling 30's 0s left out),
        # though all 0s still read *No view* (the cumulative read).
        if got is not None and taken < max(at_least, 1):
            return None
        # "4.5 from 2 of 3": of its paired evaluators (Codex on #4446).
        of = max(of, len(numbers) + not_asked)
        return Derived(got, stages.mean_note(got, taken, of, not_asked))
    if how == "min":
        return Derived(min(numbers), "")
    if how == "max":
        return Derived(max(numbers), "")
    if how == "sum":
        # Exact in decimal, never rounded: a Decimal field may carry more
        # places than two (Codex on #4446), and 0.1 + 0.2 stays 0.3.
        total = sum((_exact(a) for a in answers if _number(a) is not None), Decimal(0))
        return Derived(float(total), "")
    return None


@dataclass(frozen=True)
class Filled:
    """What a final pull brought in: how many values it wrote, the field
    keys no answer carries, how many reviewees matched a dossier, and the
    keys of those that did not."""

    written: int
    missing: tuple[str, ...]
    matched: int
    unmatched: tuple[str, ...]


def _dossiers(session: Session, exercise_id: int) -> dict[str, int]:
    """Each reviewee key ``handoff.reviewee_key`` may have sent, to its
    dossier: its Dossier ID and its application ID, both random and
    unique. Which was sent depends on Blind review and *Confidential* as
    they stood at the send, and either may have changed since."""
    rows = session.execute(
        select(Dossier.id, Dossier.public_id, Application.public_id)
        .outerjoin(Application, Application.id == Dossier.application_id)
        .where(Dossier.exercise_id == exercise_id, Dossier.retired_at.is_(None))
    ).all()
    keys = {app_key: dossier_id for dossier_id, _, app_key in rows if app_key}
    return keys | {dossier_key: dossier_id for dossier_id, dossier_key, _ in rows}


def fill(session: Session, gate: Gate, answers: Iterable[Answer], now: datetime) -> Filled:
    """The gate's results for each dossier, replaced by what ``answers``
    derive (ruling 21). A field key a result collates that no answer
    carries leaves that result blank; a reviewee that is no dossier here is
    left out; both are returned, to be said. Flushed, not committed."""
    results = session.scalars(
        select(GateResult)
        .where(GateResult.gate_id == gate.id, GateResult.retired_at.is_(None))
        .order_by(GateResult.position)
    ).all()
    fields = {
        f.id: f
        for f in session.scalars(
            select(GateField).where(GateField.gate_id == gate.id, GateField.retired_at.is_(None))
        )
    }
    dossiers = _dossiers(session, gate.exercise_id)
    paired = {
        dossier_id: n
        for dossier_id, n in session.execute(
            select(Pair.dossier_id, func.count(func.distinct(Pair.person_id)))
            .where(Pair.gate_id == gate.id)
            .group_by(Pair.dossier_id)
        )
    }
    by: dict[tuple[str, int], list[str]] = {}
    unasked: dict[tuple[str, int], int] = {}
    carried: set[str] = set()
    matched: set[int] = set()
    unmatched: dict[str, None] = {}  # in the order read
    for a in answers:
        carried.add(a.field_key)
        dossier_id = dossiers.get(a.reviewee)
        if dossier_id is None:
            unmatched[a.reviewee] = None
            continue
        matched.add(dossier_id)
        if a.asked:
            by.setdefault((a.field_key, dossier_id), []).append(a.value)
        else:
            unasked[(a.field_key, dossier_id)] = unasked.get((a.field_key, dossier_id), 0) + 1
    session.execute(
        delete(GateResultValue).where(GateResultValue.gate_result_id.in_([r.id for r in results]))
    )
    missing: list[str] = []
    written = 0
    for r in results:
        field = fields.get(r.field_id) if r.field_id is not None else None
        if field is None:
            continue  # a result with no field chosen collates nothing
        key = field.key
        if key not in carried:
            if key not in missing:
                missing.append(key)
            continue
        for dossier_id in sorted({d for (k, d) in by if k == key}):
            got = derive(
                r.derive,
                by[(key, dossier_id)],
                value=r.value or _first_option(field),
                at_least=r.at_least,
                ignore_zero=r.ignore_zero,
                of=paired.get(dossier_id, 0),
                not_asked=unasked.get((key, dossier_id), 0),
            )
            if got is None:
                continue
            session.add(
                GateResultValue(
                    dossier_id=dossier_id,
                    gate_result_id=r.id,
                    number=got.number,
                    # A headline keeps its note, which the grid shows under
                    # its chip; the others their text alone (cells.rows_of).
                    text=(
                        _headline(got, r.derive)
                        if r.key == "r1"
                        else (got.text if got.number is None else "")
                    ),
                    set_at=now,
                )
            )
            written += 1
    session.flush()
    return Filled(written, tuple(missing), len(matched), tuple(unmatched))


def _headline(got: Derived, how: str) -> str:
    """The headline's text (r1, as `cells.rows_of` reads it), shown under
    its chip: a mean's note, a list's value, else its number as read
    ("12", "66.67%"), so a numeric headline is never blank (Codex on
    #4446)."""
    if got.text or got.number is None:
        return got.text
    return f"{got.number:g}%" if how == "share" else f"{got.number:g}"


def _first_option(field: GateField) -> str:
    """A share's option when none is chosen: the field's first, as the
    page's menu shows it (``stages.derivation_text``)."""
    return next((o.strip() for o in field.options.split(",") if o.strip()), "")
