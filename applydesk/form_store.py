"""An exercise's form in the database (segment AD2D; rulings 15, 19 and
30; AD-45).

``parse`` checks Form's snapshot card by card, as the page sends it
(``applydeskFormSnapshot``). ``save`` replaces the form with it under the
exercise's lock (`panels_store.lock`, the one Panels and Process take),
guarded by ``exercise.form_revision``. ``load`` builds the pages' shape,
``sample_data.FormCard`` with its key, from the stored rows; None until
Form is first saved, so the pages keep the sample's.

``freeze`` keeps the form as its stage is published (segment AD4B): a
``form_version`` row an application answers, so a later revert and edit
never change what was asked. ``current_version`` is the latest.

Keys are ``q<n>``, minted here past every key the exercise has held,
retired ones and the sample's included, so a key is never given twice. A
card keeps the key it was sent with when the form it opened held it live;
any other (a new card, a page's placeholder) is given a fresh one. A
removed card is retired (ruling 74), and its key is never revived: a rule
naming it is refused, not re-pointed.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Collection, Mapping
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from typing import Any, cast

from sqlalchemy import select
from sqlalchemy.orm import Session

from applydesk import audit, changes, db, panels_store, photos, sample_data, standing
from applydesk.models import Exercise, FormVersion, Person
from applydesk.models import FormCard as CardRow
from applydesk.sample_data import FormCard

#: A form's cards, at most, and the widths of its text (Form's own checks
#: since AD1N, the columns' widths since AD2D).
MAX_CARDS = 200
MAX_TITLE = 200
MAX_DESCRIPTION = 4000
_KINDS = ("field", "section", "pagebreak")
_TEXT = {
    "label": 500,
    "help": 2000,
    "min": 40,
    "max": 40,
    "step": 40,
    "options": 2000,
    "ratio_w": 6,
    "ratio_h": 6,
    "pool": 80,
}
_FLAGS = ("exclusive", "required")
#: How a question draws on a dossier field (segment AD4G): pre-filled and
#: editable, or shown only; "" for none.
PREFILL_MODES = ("", "edit", "show")
#: How a photo is kept (segment AD4E): ``photo`` or ``document``.
KEPT_AS = ("photo", "document")


@dataclass(frozen=True)
class Form:
    """A form as the pages read it: its heading and its cards in order."""

    title: str
    description: str
    cards: tuple[FormCard, ...]


class Refused(Exception):
    """A save that cannot be kept, said to the operator; ``key`` names the
    kind of refusal for a caller that tells them apart."""

    def __init__(self, message: str, key: str = "refused") -> None:
        super().__init__(message)
        self.key = key


def _now() -> datetime:
    return datetime.now(UTC)


# --- Load ------------------------------------------------------------------


def _card(row: CardRow) -> FormCard:
    return FormCard(
        kind=row.kind,
        type=row.type,
        label=row.label,
        help=row.help,
        min=row.min,
        max=row.max,
        step=row.step,
        options=row.options,
        exclusive=row.exclusive,
        ratio_w=row.ratio_w,
        ratio_h=row.ratio_h,
        kept_as=row.kept_as,
        pool=row.pool,
        required=row.required,
        key=row.key,
        prefill=row.prefill,
        prefill_mode=row.prefill_mode,
    )


def load(session: Session, public_id: str) -> Form | None:
    """The form Form last saved, else None (never saved: the pages keep
    the sample's)."""
    exercise = session.scalar(select(Exercise).where(Exercise.public_id == public_id))
    if exercise is None or exercise.form_revision < 1:
        return None
    rows = session.scalars(
        select(CardRow)
        .where(CardRow.exercise_id == exercise.id, CardRow.retired_at.is_(None))
        .order_by(CardRow.position)
    )
    return Form(
        exercise.form_title or "",
        exercise.form_description or "",
        tuple(_card(r) for r in rows),
    )


def stored(public_id: str) -> Form | None:
    """The form Form last saved, read in a session of its own (the readers
    in ``sample_data``, which no route hands a session); None if never
    saved."""
    session = db.new_session()
    try:
        return load(session, public_id)
    finally:
        session.close()


def revision(public_id: str) -> int:
    """How many times the exercise's form was saved: Form sends the one it
    opened at, and a save from an older one is refused."""
    session = db.new_session()
    try:
        found = session.scalar(
            select(Exercise.form_revision).where(Exercise.public_id == public_id)
        )
    finally:
        session.close()
    return found or 0


def store_sample(session: Session, exercise: Exercise) -> bool:
    """A sample's form kept as Form would keep it, its keys the sample's,
    so its questions hold a ceiling (segment AD2V's browser check, `seed
    --visibility`); False for one saved already or with no sample form.
    Flushes."""
    if exercise.form_revision > 0:
        return False
    cards = sample_data.sample_form(exercise.public_id)
    if not cards:
        return False
    _write(session, exercise, [asdict(c) for c in cards])
    exercise.form_title, exercise.form_description = sample_data.form_heading(exercise.public_id)
    exercise.form_revision = 1
    session.flush()
    return True


def _before_cards(session: Session, exercise: Exercise) -> tuple[FormCard, ...]:
    """The form a page opened: the stored form's cards, else the sample's."""
    stored_form = load(session, exercise.public_id)
    if stored_form is not None:
        return stored_form.cards
    return sample_data.sample_form(exercise.public_id)


def _live_keys(session: Session, exercise: Exercise) -> set[str]:
    """The keys of the form a page opened."""
    return {c.key for c in _before_cards(session, exercise) if c.key}


def taken_keys(session: Session, exercise: Exercise) -> set[str]:
    """Every card key the exercise has held, retired ones and the sample's
    included: a new key is minted past them."""
    keys = {c.key for c in sample_data.sample_form(exercise.public_id)}
    keys |= set(session.scalars(select(CardRow.key).where(CardRow.exercise_id == exercise.id)))
    return keys


def _fresh(taken: set[str]) -> str:
    n = 1
    while f"q{n}" in taken:
        n += 1
    taken.add(f"q{n}")
    return f"q{n}"


# --- The page's snapshot, checked -------------------------------------------


def parse(sent: Any, pools: Collection[str], renamed: Mapping[str, str]) -> dict[str, Any]:
    """The form as Form's *Save* sends it, checked card by card and kept in
    ``FormCard``'s shape, each card with the key it was sent (blank for
    none); a panel the page made is named by the key ``renamed`` gives it,
    and a question chooses from ``pools`` or one of those."""
    if not isinstance(sent, dict):
        raise Refused("The form is malformed.")
    got = cast(dict[str, Any], sent)
    title, description, cards = got.get("title", ""), got.get("description", ""), got.get("cards")
    if (
        not isinstance(title, str)
        or not isinstance(description, str)
        or not isinstance(cards, list)
    ):
        raise Refused("The form is malformed.")
    if len(title.strip()) > MAX_TITLE:
        raise Refused(f"The form's title is at most {MAX_TITLE} characters.")
    if len(description.strip()) > MAX_DESCRIPTION:
        raise Refused(f"The form's description is at most {MAX_DESCRIPTION:,} characters.")
    if len(cast(list[Any], cards)) > MAX_CARDS:
        raise Refused(f"A form holds at most {MAX_CARDS} cards.")
    types = {k for k, _ in sample_data.CARD_TYPES}
    allowed = set(pools) | set(renamed.values())
    kept: list[dict[str, Any]] = []
    for n, raw in enumerate(cast(list[Any], cards), start=1):
        if not isinstance(raw, dict):
            raise Refused(f"Card {n} is malformed.")
        card = cast(dict[str, Any], raw)
        key = card.get("key", "")
        if not isinstance(key, str) or len(key) > 40:
            raise Refused(f"Card {n} is malformed.")
        kind = card.get("kind")
        # A string first: a list or object would fail ``in`` on a set
        # unhashable, a 500 (findings 2026-11-20 S9).
        if not isinstance(kind, str) or kind not in _KINDS:
            raise Refused(f"Card {n} is of no known kind.")
        if kind != "field":
            label = card.get("label", "")
            if not isinstance(label, str):
                raise Refused(f"Card {n} is malformed.")
            if len(label) > _TEXT["label"]:
                raise Refused(f"Card {n}'s label is too long.")
            kept.append({"kind": kind, "label": label, "key": key})
            continue
        if not isinstance(card.get("type"), str) or card.get("type") not in types:
            raise Refused(f"Card {n}'s type is not one of the choices.")
        out: dict[str, Any] = {"kind": "field", "type": card["type"], "key": key}
        for name, cap in _TEXT.items():
            value = card.get(name, "")
            if not isinstance(value, str) or len(value) > cap:
                raise Refused(f"Card {n}'s {name} is malformed or too long.")
            out[name] = value
        for name in _FLAGS:
            if not isinstance(card.get(name), bool):
                raise Refused(f"Card {n} is malformed.")
            out[name] = card[name]
        out["pool"] = out["pool"] or "institution"
        out["pool"] = renamed.get(out["pool"], out["pool"])
        if out["pool"] not in allowed:
            raise Refused(f"Card {n} chooses from no panel this exercise has.")
        out["ratio_w"] = out["ratio_w"] or "4"
        out["ratio_h"] = out["ratio_h"] or "5"
        # Segment AD4E: how a photo is kept; optional, so a page from before
        # sends none and keeps a photo.
        kept_as = card.get("kept_as", "photo") or "photo"
        if kept_as not in KEPT_AS:
            raise Refused(f"Card {n}'s Kept as is not one of the choices.")
        out["kept_as"] = kept_as
        # A photo's ratio is two positive whole numbers: anything else could
        # be published and never answered (cold read, AD4E).
        if out["type"] == "photo" and photos.ratio_of(out["ratio_w"], out["ratio_h"]) is None:
            raise Refused(f"Card {n}'s ratio is not two whole numbers.")
        # Nor a ratio so long its short side keeps no pixel: every upload
        # would be refused (Codex on cordware#246).
        if (
            out["type"] == "photo"
            and photos.kept_size(out["ratio_w"], out["ratio_h"], kept_as) is None
        ):
            raise Refused(f"Card {n}'s ratio is too long and thin to keep a picture.")
        # Segment AD4G: the dossier field it draws on, and how; optional,
        # so a page from before sends none.
        prefill, mode = card.get("prefill", ""), card.get("prefill_mode", "")
        if not isinstance(prefill, str) or not isinstance(mode, str):
            raise Refused(f"Card {n} is malformed.")
        if prefill and not re.fullmatch(r"d[0-9]{1,8}", prefill):
            raise Refused(f"Card {n} draws on no dossier field.")
        if mode not in PREFILL_MODES:
            raise Refused(f"Card {n} is malformed.")
        out["prefill"], out["prefill_mode"] = (prefill, mode or "edit") if prefill else ("", "")
        kept.append(out)
    return {"title": title.strip(), "description": description.strip(), "cards": kept}


# --- Save ------------------------------------------------------------------


def _keyed(cards: list[dict[str, Any]], live: set[str], taken: set[str]) -> list[dict[str, Any]]:
    """Each card with its key: the one it was sent, if the form the page
    opened held it live and no earlier card took it; else a fresh one (a
    new card, a page's placeholder, a card copied with its key)."""
    used: set[str] = set()
    out: list[dict[str, Any]] = []
    for card in cards:
        key = card.get("key", "")
        if key not in live or key in used:
            key = _fresh(taken)
        used.add(key)
        out.append({**card, "key": key})
    return out


def _write(session: Session, exercise: Exercise, cards: list[dict[str, Any]]) -> dict[str, int]:
    """Make the stored rows say ``cards``, by key; whatever they drop is
    retired."""
    at = _now()
    rows = {
        r.key: r for r in session.scalars(select(CardRow).where(CardRow.exercise_id == exercise.id))
    }
    wanted = {c["key"] for c in cards}
    retired = 0
    for key, row in rows.items():
        if key not in wanted and row.retired_at is None:
            row.retired_at = at
            retired += 1
    for position, card in enumerate(cards):
        row = rows.get(card["key"])
        if row is None:
            row = CardRow(exercise_id=exercise.id, key=card["key"])
            session.add(row)
            rows[card["key"]] = row
        blank = FormCard(card["kind"])
        row.position, row.kind, row.retired_at = position, card["kind"], None
        row.label = card.get("label", "")
        for name in (
            "type",
            "help",
            "min",
            "max",
            "step",
            "options",
            "ratio_w",
            "ratio_h",
            "kept_as",
            "pool",
            "prefill",
            "prefill_mode",
        ):
            setattr(row, name, card.get(name, getattr(blank, name)))
        for name in _FLAGS:
            setattr(row, name, card.get(name, getattr(blank, name)))
    session.flush()
    fields = sum(1 for c in cards if c["kind"] == "field")
    return {"cards": len(cards), "fields": fields, "retired": retired}


def _none() -> tuple[frozenset[str], frozenset[str]]:
    return frozenset(), frozenset()


def _held(cards: Collection[Any], lists: bool) -> set[str]:
    """The keys of the choose-one *List* questions (``lists``), else of the
    *Select people* questions, among ``cards`` (dicts or ``FormCard``)."""

    def get(c: Any, name: str) -> Any:
        return cast(dict[str, Any], c).get(name) if isinstance(c, dict) else getattr(c, name)

    return {
        get(c, "key")
        for c in cards
        if get(c, "kind") == "field"
        and (
            (get(c, "type") == "list" and get(c, "exclusive"))
            if lists
            else get(c, "type") == "people"
        )
    }


def save(
    session: Session,
    public_id: str,
    form: dict[str, Any],
    opened: int,
    actor: Person | None,
    *,
    published: Callable[[], bool],
    in_use: Callable[[], tuple[frozenset[str], frozenset[str]]] = _none,
) -> int:
    """Keep ``form`` (``parse``'s) as the exercise's form, if no save came
    between (``opened``, the revision the page loaded) and the stage holding
    it is not ``published``; the new revision. A question the process reads
    (``in_use``: the List questions its rules read, the Select people
    questions its nominated sources read) may not be dropped or made
    another type. Both are read under the lock, so a Process save landing
    first is seen. Flushed, not committed: the caller's transaction holds
    the change and its audit. The exercise's lock is ``panels_store``'s, so
    a Panels save cannot retire a panel a question names in between; a
    caller that read the panels first took it already."""
    exercise = panels_store.lock(session, public_id)
    if (no := standing.read_only(exercise)) is not None:
        raise Refused(no.message, key=no.key)
    if published():
        raise Refused(
            "Not saved: the form is published. Revert its stage on Process to change it.",
            key="published",
        )
    if opened != exercise.form_revision:
        raise Refused(
            "Not saved: Form was saved since this page opened. Reload to see it.", key="stale"
        )
    cards = _keyed(form["cards"], _live_keys(session, exercise), taken_keys(session, exercise))
    before = _before_cards(session, exercise)
    lists, people = in_use()
    for read, as_lists, kind in ((lists, True, "rule"), (people, False, "nominated source")):
        if (read & _held(before, as_lists)) - _held(cards, as_lists):
            raise Refused(
                f"Not saved: a {kind} on Process reads a question this save drops or changes."
                " Change it on Process first.",
                key="in_use",
            )
    from applydesk import dossier_fields  # it reads the form through `submissions`

    wrong = dossier_fields.prefill_problems(
        tuple(sample_data.FormCard(**c) for c in cards if c["kind"] == "field"),
        dossier_fields.listing(session, exercise),
    )
    if wrong:
        raise Refused(f"Not saved: {wrong[0]}", key="prefill")
    counts = _write(session, exercise, cards)
    exercise.form_title = form["title"] or None
    exercise.form_description = form["description"] or None
    exercise.form_revision += 1
    audit.write_event(
        session,
        event_type="exercise.form_saved",
        actor=actor,
        exercise=exercise,
        payload=audit.counts(**counts),
        context={"revision": exercise.form_revision},
    )
    session.flush()
    return exercise.form_revision


# --- Versions (segment AD4B) ----------------------------------------------


def _latest(session: Session, exercise: Exercise) -> FormVersion | None:
    return session.scalars(
        select(FormVersion)
        .where(FormVersion.exercise_id == exercise.id)
        .order_by(FormVersion.number.desc())
        .limit(1)
    ).first()


def _questions(version: FormVersion) -> dict[str, FormCard]:
    """A version's questions by key, whatever their order; what takes no
    answer (headings, text, page breaks, *Show only*) left out."""
    return {
        c.key: c
        for c in as_form(version).cards
        if c.kind == "field" and c.type != "text" and c.prefill_mode != "show"
    }


def _note_questions(
    session: Session, exercise: Exercise, was: FormVersion, now: FormVersion, actor: Person | None
) -> None:
    """A republish whose questions changed, for applicants to hear of
    (segment AD3, R5): back to the version they last knew, it is no change."""
    if _questions(was) == _questions(now):
        return
    after = str(now.number)
    untold = changes.pending(session, exercise, changes.FORM)
    if untold is not None:
        known = session.scalar(
            select(FormVersion).where(
                FormVersion.exercise_id == exercise.id, FormVersion.number == int(untold.before)
            )
        )
        if known is not None and _questions(known) == _questions(now):
            after = untold.before
    changes.note(session, exercise, changes.FORM, str(was.number), after, actor)


def freeze(session: Session, exercise: Exercise, actor: Person | None) -> FormVersion | None:
    """The form kept as its stage is published: the latest version when it
    froze this ``form_revision`` already (published again unedited), else
    the next one, written and audited. None when Form was never saved (a
    sample's form is the sample's). The caller holds the exercise's lock.
    Flushes."""
    latest = _latest(session, exercise)
    if exercise.form_revision < 1:
        return None
    if latest is not None and latest.form_revision == exercise.form_revision:
        return latest
    form = load(session, exercise.public_id)
    if form is None:  # a saved form always loads; never freeze nothing
        raise Refused("The form could not be read to freeze it.", key="unreadable")
    version = FormVersion(
        exercise_id=exercise.id,
        number=(latest.number if latest else 0) + 1,
        form_revision=exercise.form_revision,
        frozen={
            "title": form.title,
            "description": form.description,
            "cards": [asdict(c) for c in form.cards],
        },
        frozen_by_id=actor.id if actor else None,
    )
    session.add(version)
    session.flush()  # its id, for the event's refs
    audit.write_event(
        session,
        event_type="exercise.form_frozen",
        actor=actor,
        exercise=exercise,
        refs={"form_version_id": version.id},
        payload=audit.counts(
            cards=len(form.cards), fields=sum(1 for c in form.cards if c.kind == "field")
        ),
        context={"version": version.number, "revision": exercise.form_revision},
    )
    session.flush()
    if latest is not None:
        _note_questions(session, exercise, latest, version, actor)
    return version


def current_version(session: Session, exercise: Exercise) -> FormVersion | None:
    """The form as last published: what an application starts on (AD4C).
    None before any publish froze one."""
    return _latest(session, exercise)


def as_form(version: FormVersion) -> Form:
    """A version in the pages' shape, read from its JSON alone."""
    kept = version.frozen
    known = set(FormCard.__dataclass_fields__)
    return Form(
        str(kept.get("title") or ""),
        str(kept.get("description") or ""),
        tuple(
            FormCard(**{k: v for k, v in c.items() if k in known})
            for c in cast(list[dict[str, Any]], kept.get("cards") or [])
        ),
    )
