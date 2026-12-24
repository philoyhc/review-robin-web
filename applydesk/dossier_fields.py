"""A *Create dossiers* dossier's own fields (segment AD4G): defined on the
item, each of a Form field type a CSV cell can carry (String, Integer,
Decimal, List), with *Required* and *Shown to evaluators*; filled only by a
CSV upload, onto ``candidate.fields`` by key.

Keys are ``d<n>``, minted here past every key the exercise has held, so a
key is never given twice and a rename keeps it (a rule or a Form question
naming it follows). A removed field is retired (ruling 74). ``save``
replaces the exercise's fields with those sent, refused once the *Create
dossiers* stage is published (its dossiers carry them), and a field's type
change is refused while an entry holds a value for it. A value is checked
by the Form's own rules (`submissions.problem`).
"""

from __future__ import annotations

from collections.abc import Collection, Sequence
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from typing import Any, cast

from sqlalchemy import select
from sqlalchemy.orm import Session

from applydesk import audit, db, submissions
from applydesk.models import Candidate, Dossier, DossierField, Exercise, Person
from applydesk.models import Stage as StageRow
from applydesk.sample_data import FormCard

#: The types a dossier field takes: the Form's that a CSV cell can carry,
#: with the Form's own names for them.
TYPES = ("string", "integer", "decimal", "list")
TYPE_NAMES = (
    ("string", "String"),
    ("integer", "Integer"),
    ("decimal", "Decimal"),
    ("list", "List"),
)
#: The CSV's own columns, which no field may take as its label.
RESERVED = ("email", "name", "title")
#: The most fields an exercise's dossiers carry, and a label's length.
MAX_FIELDS = 40
MAX_LABEL = 200
#: The longest bound and options a field keeps (the columns' widths).
MAX_BOUND = 40
MAX_OPTIONS = 5000


class Refused(Exception):
    """A save of the fields that cannot be made, said to the operator;
    ``key`` names the kind."""

    def __init__(self, message: str, key: str) -> None:
        super().__init__(message)
        self.key = key


@dataclass(frozen=True)
class Field:
    """One field as the pages and the CSV read it; ``key`` "" for one not
    yet saved."""

    key: str
    label: str
    type: str = "string"
    min: str = ""
    max: str = ""
    step: str = ""
    options: str = ""
    exclusive: bool = True
    required: bool = False


def _field(row: DossierField) -> Field:
    return Field(
        row.key,
        row.label,
        row.type,
        row.min,
        row.max,
        row.step,
        row.options,
        row.exclusive,
        row.required,
    )


def _rows(session: Session, exercise: Exercise) -> list[DossierField]:
    return list(
        session.scalars(
            select(DossierField)
            .where(DossierField.exercise_id == exercise.id)
            .order_by(DossierField.position, DossierField.id)
        )
    )


def listing(session: Session, exercise: Exercise) -> tuple[Field, ...]:
    """The exercise's live fields, in order."""
    return tuple(_field(r) for r in _rows(session, exercise) if r.retired_at is None)


def of(public_id: str) -> tuple[Field, ...]:
    """The exercise's live fields, read in a session of their own for a
    page; none for an exercise not on record."""
    session = db.new_session()
    try:
        exercise = session.scalar(select(Exercise).where(Exercise.public_id == public_id))
        return listing(session, exercise) if exercise is not None else ()
    finally:
        session.close()


def text(value: object) -> str:
    """A field's value as a cell shows it: a List's several options joined
    by "; " (as Extract joins a choose-any answer), none ""."""
    if isinstance(value, list):
        return "; ".join(str(v) for v in value)  # pyright: ignore[reportUnknownVariableType, reportUnknownArgumentType]  -- JSON
    return value if isinstance(value, str) else ""


def by_dossier(public_id: str) -> dict[str, dict[str, submissions.Value]]:
    """Each live Create dossiers dossier's field values, by Dossier ID,
    read in a session of their own (segment AD4G)."""
    session = db.new_session()
    try:
        rows = session.execute(
            select(Dossier.public_id, Candidate.fields)
            .join(Candidate, Candidate.id == Dossier.candidate_id)
            .join(Exercise, Exercise.id == Dossier.exercise_id)
            .where(
                Exercise.public_id == public_id,
                Dossier.retired_at.is_(None),
                Candidate.removed_at.is_(None),
            )
        ).all()
    finally:
        session.close()
    return {d: dict(f or {}) for d, f in rows}


def rule_view(values: dict[str, Any], live: Collection[str] | None = None) -> dict[str, str]:
    """What a rule reads off one dossier's fields: the single values, its
    choose-one List fields' among them (ruling 30's condition, AD4G)."""
    out: dict[str, str] = {}
    for k, v in values.items():
        if live is not None and k not in live:
            continue  # a retired field's value, kept and unread (Codex on #4338)
        if isinstance(v, str):
            out[k] = v
        elif isinstance(v, list) and len(cast(list[Any], v)) == 1:
            # A choose-any field's one pick, kept as a list, read as its value
            # once the field is made choose-one (Codex on #4338).
            out[k] = str(cast(list[Any], v)[0])
    return out


def rule_values(public_id: str) -> dict[str, dict[str, str]]:
    """`rule_view` of each Create dossiers dossier, by Dossier ID, its live
    fields' alone: a retired field's values stay stored, unread (Codex on
    #4338)."""
    live = {f.key for f in of(public_id)}
    return {d: rule_view(values, live) for d, values in by_dossier(public_id).items()}


def _options(text: str) -> frozenset[str]:
    return frozenset(o.strip() for o in text.split(",") if o.strip())


def fits(card: FormCard, field: Field) -> bool:
    """Whether a Form question may draw on ``field`` (segment AD4G): the
    same type and, for a List, the same options in any order and the same
    choose one or any."""
    if card.type != field.type:
        return False
    return card.type != "list" or (
        _options(card.options) == _options(field.options) and card.exclusive == field.exclusive
    )


def prefill_problems(cards: Sequence[FormCard], fields: Sequence[Field]) -> tuple[str, ...]:
    """What is wrong with the Form's questions' links to the dossier fields,
    each a sentence: a field no longer kept (AD-62's naming), one not of
    the question's type, a *Show only* question required."""
    live = {f.key: f for f in fields}
    found: list[str] = []
    for c in cards:
        if not c.prefill:
            continue
        name = f"“{c.label or 'Untitled question'}”"
        field = live.get(c.prefill)
        if field is None:
            found.append(f"{name} draws on a dossier field no longer kept.")
        elif not fits(c, field):
            found.append(f"{name} draws on {field.label}, not a dossier field of its type.")
        if c.prefill_mode == "show" and c.required:
            found.append(f"{name} is shown only, so it cannot be required.")
    return tuple(found)


def as_card(field: Field) -> FormCard:
    """The field as a Form card, so a value takes the Form's own checks."""
    return FormCard(
        "field",
        field.type,
        field.label,
        min=field.min,
        max=field.max,
        step=field.step,
        options=field.options,
        exclusive=field.exclusive,
        required=field.required,
        key=field.key,
    )


def check(field: Field, value: submissions.Value | None) -> str:
    """What is wrong with one value under its field's rules, "" if
    nothing is (`submissions.problem`)."""
    return submissions.problem(as_card(field), value, lambda _pool, _address: False)


def fixed(session: Session, exercise: Exercise) -> bool:
    """Whether the fields are fixed: the *Create dossiers* stage is
    published, so its dossiers carry them (segment AD4G)."""
    found = session.scalar(
        select(StageRow.id).where(
            StageRow.exercise_id == exercise.id,
            StageRow.retired_at.is_(None),
            StageRow.kind == "candidates",
            StageRow.status == "published",
        )
    )
    return found is not None


def fixed_of(public_id: str) -> bool:
    """`fixed`, read in a session of its own for a page."""
    session = db.new_session()
    try:
        exercise = session.scalar(select(Exercise).where(Exercise.public_id == public_id))
        return exercise is not None and fixed(session, exercise)
    finally:
        session.close()


def _number(text: str) -> Decimal | None:
    try:
        n = Decimal(text)
    except InvalidOperation:
        return None
    return n if n.is_finite() else None


def _shape(f: Field, n: int) -> None:
    """A field's own shape, refused with what is wrong, numbered as the
    operator sees it."""
    what = f"Field {n}"
    if not f.label.strip():
        raise Refused(f"{what} has no label.", "label")
    if len(f.label) > MAX_LABEL:
        raise Refused(f"{what}'s label is longer than {MAX_LABEL} characters.", "label")
    if f.label.strip().casefold() in RESERVED:
        raise Refused(
            f"{what} cannot be labeled “{f.label.strip()}”: the CSV's own column.", "reserved"
        )
    if f.type not in TYPES:
        raise Refused(f"{what}'s type is not one a dossier field takes.", "type")
    for bound in (f.min, f.max, f.step):
        if len(bound) > MAX_BOUND:
            raise Refused(f"{what}'s bounds are too long.", "bounds")
    if len(f.options) > MAX_OPTIONS:
        raise Refused(f"{what}'s options are too long.", "options")
    if f.type == "list" and not [o for o in f.options.split(",") if o.strip()]:
        raise Refused(f"{what} is a list with no options.", "options")
    if f.type == "string":
        # A length, read as the value's check reads it (`submissions._count`):
        # whole characters, digits only (Codex on #4334).
        # The sub-card sets a maximum alone (cold read: a minimum it could not
        # show would wedge every later save once fixed).
        bound = f.max.strip()
        if bound and not (bound.isascii() and bound.isdigit()):
            raise Refused(f"{what}'s maximum length is not a whole number of characters.", "bounds")
        if f.min.strip():
            raise Refused(f"{what} is a String: it takes a maximum length alone.", "bounds")
        if f.step.strip():
            raise Refused(f"{what} is a String: it takes no step.", "bounds")
    if f.type in ("integer", "decimal", "string"):
        for name, bound in (("minimum", f.min), ("maximum", f.max), ("step", f.step)):
            if bound.strip() and _number(bound.strip()) is None:
                raise Refused(f"{what}'s {name} is not a number.", "bounds")
        low, high = _number(f.min.strip()), _number(f.max.strip())
        if low is not None and high is not None and low > high:
            raise Refused(f"{what}'s minimum is above its maximum.", "bounds")


def _held(session: Session, exercise: Exercise, key: str) -> list[submissions.Value]:
    """The values live entries hold for the field ``key``, blanks left out."""
    out: list[submissions.Value] = []
    for values in session.scalars(
        select(Candidate.fields).where(
            Candidate.exercise_id == exercise.id, Candidate.removed_at.is_(None)
        )
    ):
        value = (values or {}).get(key)
        if value not in (None, "", []):
            out.append(cast(submissions.Value, value))
    return out


def fixed_in(session: Session, public_id: str) -> bool:
    """`fixed` for the exercise ``public_id``, in the caller's session."""
    exercise = session.scalars(select(Exercise).where(Exercise.public_id == public_id)).one()
    return fixed(session, exercise)


def save_for(
    session: Session, public_id: str, sent: Sequence[Field], actor: Person | None
) -> tuple[Field, ...]:
    """`save` for the exercise ``public_id``, as Process's *Save* calls it."""
    exercise = session.scalars(select(Exercise).where(Exercise.public_id == public_id)).one()
    return save(session, exercise, sent, actor)


def save(
    session: Session, exercise: Exercise, sent: Sequence[Field], actor: Person | None
) -> tuple[Field, ...]:
    """Replace the exercise's fields with ``sent``, in its order: a field
    keeps the key it came with when that key is live, else is given a fresh
    one; a live field not sent is retired. Refused once the fields are
    fixed (unless nothing changes), on a bad shape, on two fields of one
    label, and on a type change while an entry holds a value. Audited when
    anything changed. Flushes."""
    if len(sent) > MAX_FIELDS:
        raise Refused(f"At most {MAX_FIELDS} fields.", "too_many")
    sent = [
        replace(
            f,
            label=f.label.strip(),
            min=f.min.strip(),
            max=f.max.strip(),
            step=f.step.strip(),
            options=f.options.strip(),
        )
        for f in sent
    ]
    for n, f in enumerate(sent, 1):
        _shape(f, n)
    labels = [f.label.strip().casefold() for f in sent]
    twice = next(
        (f.label.strip() for f in sent if labels.count(f.label.strip().casefold()) > 1), ""
    )
    if twice:
        raise Refused(f"Two fields are labeled “{twice}”: a CSV column names one.", "twice")
    rows = _rows(session, exercise)
    live = {r.key: r for r in rows if r.retired_at is None}
    taken = {r.key for r in rows}
    # A live key goes to the first field sent with it; a second sent with
    # the same key is a new field, never the same row twice (Codex on #4334).
    wanted: list[tuple[DossierField | None, str, Field]] = []
    used: set[str] = set()
    for f in sent:
        if f.key in live and f.key not in used:
            used.add(f.key)
            wanted.append((live[f.key], f.key, f))
        else:
            wanted.append((None, "", f))
    kept = {k for _, k, _ in wanted if k}
    unchanged = (
        len(sent) == len(live)
        and all(row is not None and _field(row) == f for row, _, f in wanted)
        and [r.key for r in rows if r.retired_at is None] == [k for _, k, _ in wanted]
    )
    if unchanged:
        return listing(session, exercise)
    if fixed(session, exercise):
        raise Refused(
            "Create dossiers is published: its dossiers carry these fields. "
            "Revert it to draft to change them.",
            "fixed",
        )
    # A field whose entries hold values keeps its type, and takes no change
    # those values would break (author, 2026-12-01: narrowed options, a
    # tighter bound or length); widening it stays open. A blank is not held:
    # an entry added through the search has every field blank by design.
    for row, _, f in wanted:
        if row is None or _field(row) == f:
            continue
        held = _held(session, exercise, row.key)
        if held and row.type != f.type:
            raise Refused(
                f"“{row.label}” holds values from an upload: its type cannot change.", "in_use"
            )
        # A value today's rules already refuse, uploaded under looser ones,
        # is not this change's to break (AP8's cold read).
        was, now_ = (replace(x, required=False) for x in (_field(row), f))
        broken = next((v for v in held if check(now_, v) and not check(was, v)), None)
        if broken is not None:
            raise Refused(
                f"“{row.label}” holds values from an upload this change would no longer take, "
                f"such as “{text(broken)}”: {check(replace(f, required=False), broken)}",
                "in_use",
            )
    added = changed = retired = 0
    now = datetime.now(UTC)
    for key, row in live.items():
        if key not in kept:
            row.retired_at = now
            retired += 1
    n = 0
    for position, (row, key, f) in enumerate(wanted, 1):
        if row is None:
            n += 1
            while f"d{n}" in taken:
                n += 1
            key = f"d{n}"
            taken.add(key)
            row = DossierField(exercise_id=exercise.id, key=key, position=position)
            session.add(row)
            added += 1
        elif _field(row) != replace(f, key=row.key) or row.position != position:
            changed += 1
        row.position = position
        row.label = f.label
        row.type = f.type
        row.min, row.max, row.step = f.min, f.max, f.step
        row.options = f.options
        row.exclusive = f.exclusive
        row.required = f.required
    session.flush()
    audit.write_event(
        session,
        event_type="dossier_field.saved",
        actor=actor,
        exercise=exercise,
        payload=audit.counts(added=added, changed=changed, retired=retired),
    )
    return listing(session, exercise)
