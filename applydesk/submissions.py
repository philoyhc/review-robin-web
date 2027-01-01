"""An applicant's draft and its submission (segment AD4C).

The applicant is the signed-in person. Each move checks, on the server,
that they may apply (`eligibility.may_apply`) and that the form is open:
the operator's *Open form* (`workflow.form_state`), and, once a close time
is set on the stored timeline, not past it. ``start`` makes a draft on the
form as last published (`form_store.current_version`), or returns the
applicant's open one. ``save`` keeps the answers as typed, checking only
their shape and size. ``submit`` saves, then checks every answer against
its version's rules and, when none fails, submits. The answers are stored
on the application by question key (``application.answers``); a save from
an older page is refused by ``application.revision``.

What a *Select people* answer may name is the caller's to say (``known``):
a panel's members, or the directory's people, which only a request can
ask. A submission writes its dossier as it is submitted, in the same
transaction (segment AD4D: `dossiers.for_application`). The Form's *Max
dossiers per person* holds at start and at submit, counting the person's
submitted applications that are not withdrawn, under a lock on their row
(AD4D rung 3). ``withdraw`` takes back a submitted application until a
gate holding its dossier has *Results in* (rulings 45 and 49), whatever
the form's window; it frees its place (AD4D rung 4). ``return_to_draft``
is the operator's: the same limit, its dossier kept for the next submit
(AD4D rung 5).
"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from typing import Any, cast

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from applydesk import (
    audit,
    db,
    dossiers,
    eligibility,
    exercise_lock,
    form_store,
    ids,
    messages,
    photos,
    sample_data,
    stages,
    standing,
    versions,
    workflow,
)
from applydesk.models import (
    Application,
    ApplicationVersion,
    Dossier,
    Exercise,
    FormVersion,
    Gate,
    GateEntry,
    Person,
)
from applydesk.sample_data import FormCard
from cordware.graph import Directory, Finder, GraphError

#: An answer: text, or a list for *Choose any* and *Select people*.
Value = str | list[str]

#: Whether ``address`` is someone a *Select people* question's ``pool``
#: may name (the caller's: a panel's members, or the directory).
Known = Callable[[str, str], bool | None]

#: The longest text kept for any answer, whatever its question allows.
MAX_TEXT = 20000
#: The most values kept for a list or people answer.
MAX_VALUES = 200

#: The longest withdrawal reason kept (``application.withdraw_reason``).
MAX_REASON = 500

#: The types an applicant answers with an input; a photo is answered by a
#: picture kept in `photos` (segment AD4E).
ANSWERED = ("string", "integer", "decimal", "list", "people")


class Refused(Exception):
    """A move the applicant may not make, said to them; ``key`` names the
    kind for a caller that tells them apart."""

    def __init__(self, message: str, key: str) -> None:
        super().__init__(message)
        self.key = key


def _now() -> datetime:
    return datetime.now(UTC)


# --- The form's window -----------------------------------------------------


def taking(exercise_id: str) -> bool:
    """Whether the exercise's form takes submissions now (`is_open`), read
    in a session of its own for a page: Dossiers' *Return to draft* warns
    when it does not, its scheduled close passed included (Codex on #4331)."""
    session = db.new_session()
    try:
        row = session.scalar(select(Exercise).where(Exercise.public_id == exercise_id))
        return row is not None and is_open(session, row)
    finally:
        session.close()


def is_open(session: Session, exercise: Exercise, now: datetime | None = None) -> bool:
    """Whether the form takes saves and submissions: *Open*, which it is
    not once its stage's end has passed (`workflow.form_state`). ``now`` is
    a zoned moment, else now."""
    if exercise.closed_at is not None:  # its form with it (segment AD3, R8)
        return False
    pages = sample_data.exercise(exercise.public_id)
    return pages is not None and workflow.form_state(pages, now) == "Open"


def _lock(session: Session, person: Person) -> None:
    """One person's moves one at a time: FOR NO KEY UPDATE on their row,
    as `exercises.make` does, so two clicks make one draft and two submits
    cannot both pass the maximum (AD4C, AD4D)."""
    session.scalar(select(Person.id).where(Person.id == person.id).with_for_update(key_share=True))


def _hold_open(session: Session, exercise: Exercise) -> None:
    """The exercise read afresh under a share lock kept to the end of the
    transaction, taken before any other: a close, an archive or a change to
    its form waits for this write, or is seen by it (Codex on #4552).
    Applicants share the lock, so none waits for another."""
    exercise_lock.hold(session, exercise, shared=True)


def _hold_for(
    session: Session, exercise: Exercise, application: Application, submitting: bool
) -> bool:
    """`_hold_open`, but in full for a submit that may clear gate entries
    (`_undecide`): two applicants sharing the lock could not both raise the
    grid's revision. Whether it was taken in full."""
    again = submitting and _submitted_before(session, application)
    exercise_lock.hold(session, exercise, shared=not again)
    return again


def held(session: Session, exercise: Exercise, person: Person) -> int:
    """How many of the person's applications count toward *Max dossiers
    per person*: submitted and not withdrawn (segment AD4D). A draft does
    not count, nor one withdrawn, which frees its place (G4)."""
    return (
        session.scalar(
            select(func.count())
            .select_from(Application)
            .where(
                Application.exercise_id == exercise.id,
                Application.person_id == person.id,
                Application.state == "submitted",
            )
        )
        or 0
    )


def _at_most(session: Session, exercise: Exercise, person: Person) -> None:
    most = exercise.dossiers_per_person or 1
    if held(session, exercise, person) >= most:
        allows = "one application" if most == 1 else f"{most} applications"
        raise Refused(
            f"You already hold {allows}, the most this exercise allows. "
            "Withdrawing one frees a place.",
            "at_most",
        )


def _allowed(session: Session, exercise: Exercise, person: Person) -> None:
    if eligibility.may_apply(session, exercise, person) is None:
        raise Refused("You are not among those who may apply to this exercise.", "not_admitted")
    if not is_open(session, exercise):
        raise Refused("Applications are closed.", "closed")


# --- Moves -----------------------------------------------------------------


def open_draft(session: Session, exercise: Exercise, person: Person) -> Application | None:
    """The applicant's draft in this exercise, if they have one."""
    return session.scalars(
        select(Application)
        .where(
            Application.exercise_id == exercise.id,
            Application.person_id == person.id,
            Application.state == "draft",
        )
        .order_by(Application.id)
        .limit(1)
    ).first()


def _pick(session: Session, exercise: Exercise, person: Person, wanted: str) -> int:
    """The row ID of the dossier an application is started for (segment
    AD4F): the one ``wanted`` by Dossier ID, or, with none said, the only
    one free."""
    from applydesk import picking  # it reads `dossier_fields`, which reads this module

    mine = picking.offered(session, exercise, person)
    if wanted:
        found = next((d for d in mine if d.public_id == wanted), None)
        if found is None:
            raise Refused("That dossier is not one of yours here.", "not_your_dossier")
        if not found.free:
            raise Refused("That dossier already has an application.", "dossier_taken")
        return found.row_id
    if not mine:
        raise Refused("Your dossiers here are not ready yet.", "no_dossier")
    free = [d for d in mine if d.free]
    if not free:
        raise Refused("Each of your dossiers here already has an application.", "none_free")
    if len(free) > 1:
        raise Refused("Choose which dossier to apply for.", "pick")
    return free[0].row_id


def start(
    session: Session, exercise: Exercise, person: Person, dossier_id: str = ""
) -> Application:
    """A draft on the form as last published, or the applicant's open
    one (one draft per applicant per exercise). Where the Form follows
    Create dossiers (segment AD4F), a draft for the dossier picked,
    ``dossier_id`` its Dossier ID, its *Pre-fill, editable* answers copied
    from the dossier: one live application per dossier, whatever the Form's
    own maximum. Flushes."""
    _hold_open(session, exercise)
    _allowed(session, exercise, person)
    # One person's starts one at a time, so two clicks make one draft (the
    # cold read).
    _lock(session, person)
    chosen: int | None = None
    if eligibility.from_dossiers(session, exercise):
        chosen = _pick(session, exercise, person, dossier_id)
    else:
        draft = open_draft(session, exercise, person)
        if draft is not None:
            return draft
        _at_most(session, exercise, person)  # a draft continued is not a new one
    version = form_store.current_version(session, exercise)
    if version is None:
        raise Refused("This exercise's form is not published yet.", "no_form")
    answers: dict[str, Value] = {}
    if chosen is not None:
        from applydesk import picking  # as in `_pick`

        asked = form_store.as_form(version).cards
        answers = _kept(asked, picking.first_answers(session, exercise, chosen, asked))
    application = Application(
        public_id=ids.generate_public_id(),
        exercise_id=exercise.id,
        person_id=person.id,
        name=(person.display_name or "")[:200],
        title="",
        state="draft",
        started_at=_now(),
        form_version_id=version.id,
        answers=answers,
        revision=0,
        dossier_id=chosen,
    )
    session.add(application)
    session.flush()
    audit.write_event(
        session,
        event_type="application.started",
        actor=person,
        exercise=exercise,
        refs={"application_id": application.id}
        | ({"dossier_id": chosen} if chosen is not None else {}),
        context={"version": version.number},
    )
    return application


def cards(session: Session, application: Application) -> tuple[FormCard, ...]:
    """The questions an application answers: its version's cards."""
    version = (
        session.get(FormVersion, application.form_version_id)
        if application.form_version_id is not None
        else None
    )
    return form_store.as_form(version).cards if version is not None else ()


def _questions(asked: tuple[FormCard, ...]) -> dict[str, FormCard]:
    """The questions that take an answer, by key: a *Show only* one takes
    none (segment AD4F)."""
    return {
        c.key: c
        for c in asked
        if c.kind == "field" and c.type in ANSWERED and c.key and c.prefill_mode != "show"
    }


def photo_cards(asked: tuple[FormCard, ...]) -> dict[str, FormCard]:
    """The version's photo questions, by key (segment AD4E): answered by a
    picture kept in `photos`, not by text the page posts."""
    return {c.key: c for c in asked if c.kind == "field" and c.type == "photo" and c.key}


def _with_photos(
    session: Session,
    application: Application,
    asked: tuple[FormCard, ...],
    answers: dict[str, Value],
) -> dict[str, Value]:
    """``answers`` with each photo question the application holds a picture
    for, answered by the picture's file name (Extract's cell; segment
    AD4E)."""
    for key in photo_cards(asked):
        held = photos.held(session, application, key)
        if held is not None and held.deleted_at is None:  # deleted: to be given again
            answers[key] = held.file_name or "picture"
    return answers


def _kept(asked: tuple[FormCard, ...], sent: Mapping[str, Any]) -> dict[str, Value]:
    """What a save keeps: an answer to each of the version's questions,
    trimmed and capped; one the version does not ask, or of the wrong
    shape, is dropped. A blank answer is not kept."""
    kept: dict[str, Value] = {}
    for key, card in _questions(asked).items():
        got = sent.get(key)
        many = card.type == "people" or (card.type == "list" and not card.exclusive)
        if many:
            values: list[object] = (
                list(cast(list[object], got))
                if isinstance(got, list)
                else [got]
                if isinstance(got, str)
                else []
            )
            texts = [v.strip()[:MAX_TEXT] for v in values if isinstance(v, str) and v.strip()]
            # One value each: an address in any case, as the checks count
            # people (cold read); a list's options exactly, as they are
            # checked (Codex on #4300: "US" and "us" are two options).
            if card.type == "people":
                clean = list({t.casefold(): t for t in reversed(texts)}.values())[::-1]
            else:
                clean = list(dict.fromkeys(texts))
            if clean:
                kept[key] = clean[:MAX_VALUES]
        elif isinstance(got, str) and got.strip():
            kept[key] = got.strip()[:MAX_TEXT]
    return kept


def guard(
    session: Session,
    exercise: Exercise,
    application: Application,
    opened: int,
    *,
    submitting: bool = False,
) -> Application:
    """The application locked and read afresh, refused (``stale``) when the
    page was opened at an older revision: taken before a save writes its
    pictures (segment AD4E), so the save that follows sees the same row.
    ``submitting`` takes the exercise's lock as `submit` will want it: two
    submits sharing it could not both take it in full later (Codex on
    #4561). Flushes nothing."""
    _hold_for(session, exercise, application, submitting)
    application = _locked(session, application)
    if opened != application.revision:
        raise Refused(
            "Not saved: this application was saved since the page opened. Reload to see it.",
            "stale",
        )
    return application


def _locked(session: Session, application: Application) -> Application:
    """The application's row locked and read afresh, so two saves or two
    submits sent at once take turns and the second sees the first (the
    cold read)."""
    found = session.scalar(
        select(Application)
        .where(Application.id == application.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if found is None:
        raise Refused("This application is gone.", "not_yours")
    return found


def _owned_draft(application: Application, person: Person) -> None:
    if application.person_id != person.id:
        raise Refused("This application is not yours.", "not_yours")
    if application.state != "draft":
        raise Refused("This application is no longer a draft.", "not_draft")


def withdraw(
    session: Session, exercise: Exercise, application: Application, person: Person, reason: str
) -> Application:
    """Take back the person's submitted ``application`` (rulings 45 and
    49): refused once a gate holding its dossier has *Results in*, and for
    a draft or one already withdrawn, or once the exercise is closed (segment
    AD3, R8). The reason, optional, is trimmed and
    kept to ``MAX_REASON``. Its dossier is kept, read as withdrawn, and its
    place is freed (G4). Flushes."""
    # Before the application's, as `return_many` takes them: a close waits
    # for this withdrawal, or is seen by it.
    exercise_lock.hold(session, exercise)
    application = _locked(session, application)
    if application.person_id != person.id:
        raise Refused("This application is not yours.", "not_yours")
    if application.state != "submitted":
        said = "already withdrawn" if application.state == "withdrawn" else "not submitted"
        raise Refused(f"This application is {said}.", "not_submitted")
    if standing.read_only(exercise) is not None:
        raise Refused(
            "This exercise is closed, so an application can no longer be withdrawn.",
            "exercise_closed",
        )
    gone_to = workflow.withdrawal_closed_by(exercise.public_id, application.public_id)
    if gone_to:
        raise Refused(
            f"You can no longer withdraw: your application has gone to {gone_to}.", "gone_to_gate"
        )
    kept = " ".join(reason.split())[:MAX_REASON]
    application.state = "withdrawn"
    application.withdrawn_at = _now()
    application.withdraw_reason = kept
    session.flush()
    audit.write_event(
        session,
        event_type="application.withdrawn",
        actor=person,
        exercise=exercise,
        refs={"application_id": application.id},
        reason=kept or None,
    )
    # Segment AD2P (ruling 82): a withdrawn dossier leaves its gates' pairs.
    from applydesk import pairs  # it reads this module's applications

    pairs.reconcile(session, exercise, person)
    return application


def return_to_draft(
    session: Session,
    exercise: Exercise,
    application: Application,
    actor: Person | None,
    reason: str,
    gone: Mapping[str, str] | None = None,
) -> Application:
    """The operator's *Return to draft* (rulings 45 and 49; segment AD4D
    rung 5): a submitted application back to a draft its applicant may
    edit and submit again while the form is open. Refused once a gate
    holding its dossier has *Results in*, for one not submitted, and while
    its applicant holds another draft here (one draft at a time, AD4C; one
    for a Create dossiers dossier is that dossier's alone, AD4F).
    Its dossier is kept, so its ID stands when it is submitted again; as a
    draft it no longer counts toward the maximum. ``gone`` is
    `workflow.closed_by` worked out once for many (cold read). Flushes."""
    # Its applicant's row first, as `start` and `submit` take it, so a draft
    # they start meanwhile is seen and the order cannot deadlock (cold read).
    applicant = session.get(Person, application.person_id)
    if applicant is not None:
        _lock(session, applicant)
    application = _locked(session, application)
    if application.exercise_id != exercise.id:
        raise Refused("This application is not in this exercise.", "not_yours")
    if application.state != "submitted":
        raise Refused("Only a submitted application returns to draft.", "not_submitted")
    gone_to = (
        gone.get(application.public_id, "")
        if gone is not None
        else workflow.withdrawal_closed_by(exercise.public_id, application.public_id)
    )
    if gone_to:
        raise Refused(f"It has gone to {gone_to}, which has its results in.", "gone_to_gate")
    other = session.scalar(
        select(Application.id).where(
            Application.exercise_id == exercise.id,
            Application.person_id == application.person_id,
            Application.state == "draft",
            Application.id != application.id,
        )
    )
    if application.dossier_id is None and other is not None:
        raise Refused("Its applicant has another draft open here.", "has_draft")
    kept = " ".join(reason.split())[:MAX_REASON]
    application.state = "draft"
    application.submitted_at = None
    application.revision += 1  # an open page of it is stale
    session.flush()
    # Now as well as at the next submit, so a gate sent meanwhile without it
    # does not hold an entry no one looked at again. A Create dossiers dossier
    # is still at the gate without its application, so it waits.
    undecided = _undecide(session, exercise, application) if application.dossier_id is None else 0
    audit.write_event(
        session,
        event_type="application.returned_to_draft",
        actor=actor,
        exercise=exercise,
        refs={"application_id": application.id},
        reason=kept or None,
        context={"undecided": undecided},
    )
    return application


def return_many(
    session: Session, exercise_id: str, names: list[str], actor: Person | None, reason: str
) -> tuple[tuple[str, ...], dict[str, str]]:
    """Dossiers' *Return to draft* over the applications ``names`` (public
    IDs), each on its own (segment AD4D rung 5): those returned, and those
    refused with why. Each refused one changes nothing. Under the
    exercise's lock, refused whole when it is archived or gone (cold read).
    Flushes."""
    exercise = exercise_lock.take(session, exercise_id)
    if exercise is None:
        raise Refused("That exercise is no longer on record.", "gone")
    if (no := standing.read_only(exercise)) is not None:
        raise Refused(no.message, no.key)
    gone = workflow.closed_by(exercise.public_id)  # once, not per row
    returned: list[str] = []
    refused: dict[str, str] = {}
    for name in dict.fromkeys(names):
        row = session.scalar(
            select(Application).where(
                Application.public_id == name, Application.exercise_id == exercise.id
            )
        )
        if row is None:
            refused[name] = "Not in this exercise."
            continue
        try:
            with session.begin_nested():
                return_to_draft(session, exercise, row, actor, reason, gone)
        except Refused as no:
            refused[name] = str(no)
            continue
        returned.append(name)
    if returned:
        # Segment AD2P (ruling 82): a dossier back in draft leaves its pairs.
        from applydesk import pairs  # it reads this module's applications

        pairs.reconcile(session, exercise, actor)
    return tuple(returned), refused


def save(
    session: Session,
    exercise: Exercise,
    application: Application,
    person: Person,
    sent: Mapping[str, Any],
    opened: int,
) -> Application:
    """Keep the draft's answers as typed. Refused when the page was opened
    at an older revision. A draft on an older version moves to the current
    one, its answers carried by key; a question newly linked *Pre-fill,
    editable* there starts with its field's value, as at start, so a submit
    never clears a field its applicant was not shown (AD4F). Flushes."""
    _hold_open(session, exercise)
    application = _locked(session, application)
    _owned_draft(application, person)
    if application.dossier_id is None or not _holds_draft(session, exercise, person):
        _allowed(session, exercise, person)
    if opened != application.revision:
        raise Refused(
            "Not saved: this application was saved since the page opened. Reload to see it.",
            "stale",
        )
    current = form_store.current_version(session, exercise)
    moved = current is not None and current.id != application.form_version_id
    before = cards(session, application)
    if moved and current is not None:
        application.form_version_id = current.id
    asked = cards(session, application)
    kept = _kept(asked, sent)
    if moved and application.dossier_id is not None:
        from applydesk import picking  # as in `_pick`

        # A link that does not fit its field was never drawn filled.
        drawn = {(c.key, c.prefill) for c in picking.fitting(session, exercise, before)}
        new = tuple(c for c in asked if (c.key, c.prefill) not in drawn)
        first = picking.first_answers(session, exercise, application.dossier_id, new)
        kept = _kept(asked, first) | kept
    answers = _with_photos(session, application, asked, kept)
    application.answers = answers
    application.revision += 1
    audit.write_event(
        session,
        event_type="application.saved",
        actor=person,
        exercise=exercise,
        payload=audit.counts(answered=len(answers)),
        refs={"application_id": application.id},
        context={"revision": application.revision, "moved_version": moved},
    )
    session.flush()
    return application


#: Why an application for a removed Create dossiers entry is not taken.
REMOVED = "Not submitted: the dossier this application is for was removed. Your answers are saved."

# --- Submit's checks -------------------------------------------------------

#: A number answer as an extract writes it, a number and not text
#: (`extract.safe`): ASCII digits, a minus sign and a point; never
#: `Decimal`'s other forms (`1e1`, `1_0`, `+5`, "١٠"; AP8). A whole-number
#: question takes no point either.
_PLAIN_DECIMAL = re.compile(r"-?(?:[0-9]+(?:\.[0-9]+)?|\.[0-9]+)")
_PLAIN_WHOLE = re.compile(r"-?[0-9]+")


def _number(text: str) -> Decimal | None:
    try:
        value = Decimal(text)
    except InvalidOperation:
        return None
    return value if value.is_finite() else None


def _on_step(number: Decimal, base: Decimal, step: Decimal) -> bool:
    """Whether ``number`` is ``base`` plus a whole number of ``step``s; a
    number too large for the arithmetic is not (Codex on #4298: 1e28 in
    steps of 1 raised `DivisionImpossible`)."""
    try:
        return (number - base) % step == 0
    except InvalidOperation:
        return False


def _bound(text: str) -> Decimal | None:
    return _number(text) if text.strip() else None


def _count(text: str) -> int | None:
    # ASCII digits only: "²" is a digit to `isdigit` but not to `int`.
    stripped = text.strip()
    return int(stripped) if stripped.isascii() and stripped.isdecimal() else None


def _problem(card: FormCard, value: Value | None, known: Known) -> str:
    """What is wrong with one answer under its question's rules, "" if
    nothing is."""
    if value is None or value == "" or value == []:
        return "An answer is required." if card.required else ""
    if card.type == "string":
        text = value if isinstance(value, str) else ""
        least, most = _count(card.min), _count(card.max)
        if least is not None and len(text) < least:
            return f"At least {least} characters."
        if most is not None and len(text) > most:
            return f"At most {most} characters."
        return ""
    if card.type in ("integer", "decimal"):
        plain = _PLAIN_WHOLE if card.type == "integer" else _PLAIN_DECIMAL
        if not isinstance(value, str) or not plain.fullmatch(value.strip()):
            return (
                "A whole number, in digits."
                if card.type == "integer"
                else "A number, in digits such as 12.5."
            )
        number = Decimal(value.strip())
        low, high, step = _bound(card.min), _bound(card.max), _bound(card.step)
        if low is not None and number < low:
            return f"At least {card.min}."
        if high is not None and number > high:
            return f"At most {card.max}."
        if step is not None and step > 0 and not _on_step(number, low or Decimal(0), step):
            return f"In steps of {card.step}."
        return ""
    if card.type == "list":
        options = {o.strip() for o in card.options.split(",") if o.strip()}
        picked = [value] if isinstance(value, str) else value
        if card.exclusive and len(picked) != 1:
            return "Choose one."
        if any(p not in options for p in picked):
            return "Choose from the options given."
        return ""
    # Select people: distinct addresses, each one the pool may name.
    picked = [value] if isinstance(value, str) else value
    keys = {p.casefold() for p in picked}
    least, most = _count(card.min), _count(card.max)
    if least is not None and len(keys) < least:
        return f"Name at least {least}."
    if most is not None and len(keys) > most:
        return f"Name at most {most}."
    held = {p: known(card.pool, p) for p in picked}
    unknown = [p for p in picked if held[p] is False]
    if unknown:
        return f"Not found among those this question names from: {', '.join(unknown)}."
    unasked = [p for p in picked if held[p] is None]
    if unasked:  # never read as nobody there (AP7)
        return (
            f"The directory could not be reached to check {', '.join(unasked)}. "
            "Try again in a while, or sign out and in again."
        )
    return ""


def problem(card: FormCard, value: Value | None, known: Known) -> str:
    """One value's problem under a card's rules, "" if none: the check an
    answer takes, shared with a dossier field's CSV cell (segment AD4G)."""
    return _problem(card, value, known)


def problems(
    asked: tuple[FormCard, ...], answers: Mapping[str, Value], known: Known
) -> dict[str, str]:
    """Each question whose answer breaks its rules, by key, with why."""
    found: dict[str, str] = {}
    for key, card in _questions(asked).items():
        said = _problem(card, answers.get(key), known)
        if said:
            found[key] = said
    # A photo is answered by the picture held (segment AD4E).
    for key, card in photo_cards(asked).items():
        if card.required and not answers.get(key):
            found[key] = "A picture is required."
    return found


def _dossier_of(session: Session, application: Application) -> Dossier | None:
    """The dossier an application answers for or was given at its first
    submit; None before one."""
    if application.dossier_id is not None:
        return session.get(Dossier, application.dossier_id)
    return session.scalar(select(Dossier).where(Dossier.application_id == application.id))


def _submitted_before(session: Session, application: Application) -> bool:
    """Whether its dossier was submitted before: this application was (a
    dossier of its own, minted at the first submit, says so for a sample,
    which kept no version), or another was for the same Create dossiers
    dossier."""
    if application.dossier_id is None:
        return _dossier_of(session, application) is not None
    return (
        session.scalar(
            select(ApplicationVersion.id)
            .join(Application, Application.id == ApplicationVersion.application_id)
            .where(Application.dossier_id == application.dossier_id)
            .limit(1)
        )
        is not None
    )


def _undecide(session: Session, exercise: Exercise, application: Application) -> int:
    """Its dossier back to undecided at each gate after the Form not yet
    sent, so the operator decides on the next version (the author,
    2026-12-31); how many entries went. A sent gate keeps its entry, with
    `versions.newer`'s warning: clearing it would hold up a gate under review
    (AD3, R4). One whose send still waits for Review Robin's answer counts as
    sent: its rosters are out. The caller holds the exercise's full lock, so
    no send or Lock passes this. The grid's revision is raised even when no
    entry went, so a Dossiers page opened before cannot enter a version it
    never showed (Codex on #4561)."""
    from applydesk import rr_store  # it reads this module's applications

    dossier = _dossier_of(session, application)
    if dossier is None:
        return 0
    after = {c.key for c in workflow.after_form(stages.plan_of(exercise.public_id))}
    entries = session.scalars(
        select(GateEntry)
        .join(Gate, Gate.id == GateEntry.gate_id)
        .where(
            GateEntry.dossier_id == dossier.id,
            Gate.key.in_(after),
            Gate.retired_at.is_(None),
            Gate.rr_state.not_in(workflow.SENT),
            Gate.id.not_in(rr_store.sending(session, exercise.id)),
        )
    ).all()
    for entry in entries:
        session.delete(entry)
    exercise.dossiers_revision += 1
    session.flush()
    return len(entries)


def submit(
    session: Session,
    exercise: Exercise,
    application: Application,
    person: Person,
    sent: Mapping[str, Any],
    opened: int,
    known: Known,
) -> dict[str, str]:
    """Save, then check every answer against its version's rules: with
    none broken the draft is submitted; else it stays a draft, its answers
    kept, and the problems are returned by key. Past *Max dossiers per
    person* it is refused (``at_most``) after the save, which the caller
    keeps, as it does where the Create dossiers dossier it is for was removed
    (``dossier_removed``). For such a dossier the *Pre-fill, editable* answers
    are written back to its fields, under the fields' own rules (segment
    AD4F). Flushes."""
    from applydesk import picking  # as in `_pick`

    # Before the person's, as `start` takes them.
    again = _hold_for(session, exercise, application, submitting=True)
    _lock(session, person)  # two submits cannot both pass the maximum
    application = save(session, exercise, application, person, sent, opened)
    asked = cards(session, application)
    entry = picking.entry_of(session, application) if application.dossier_id is not None else None
    if application.dossier_id is not None and entry is None:
        raise Refused(REMOVED, "dossier_removed")
    found = problems(asked, application.answers or {}, known)
    if found:
        return found
    if entry is None:  # else its dossier holds one alone (AD4F)
        _at_most(session, exercise, person)
    else:
        found = picking.write_back(session, exercise, application, entry, asked, person)
        if found:
            return found
    application.state = "submitted"
    application.submitted_at = _now()
    application.form_revision = exercise.form_revision
    kept = versions.keep(session, application)  # segment AD3, R3
    undecided = _undecide(session, exercise, application) if again else 0
    audit.write_event(
        session,
        event_type="application.submitted",
        actor=person,
        exercise=exercise,
        payload=audit.counts(answered=len(application.answers or {})),
        refs={"application_id": application.id},
        context={"revision": application.revision, "undecided": undecided},
    )
    messages.receipt(session, exercise, application, person, kept.number)  # segment AD7B
    # Its dossier, written at submit (series ruling, 2026-11-28).
    dossiers.for_application(session, exercise, application, person)
    session.flush()
    from applydesk import notices  # it reads the process store, which reads this

    notices.submitted(session, exercise, application)
    # Segment AD2P (ruling 82): a dossier entered at a gate is given its
    # pairs, and one now undecided loses them until it is entered again.
    from applydesk import pairs  # it reads this module's applications

    pairs.reconcile(session, exercise, person)
    return {}


# --- What the page posts, and whom a pool holds ----------------------------

#: How a *Select people* box separates the addresses typed into it.
_SEPARATORS = re.compile(r"[\s,;]+")


def from_post(asked: tuple[FormCard, ...], got: Callable[[str], list[str]]) -> dict[str, Value]:
    """The answers a page posted, by key: ``got(key)`` is every value
    sent under the question's key. *Choose any* sends a value per box,
    *Select people* one box of addresses."""
    sent: dict[str, Value] = {}
    for key, card in _questions(asked).items():
        values = got(key)
        if card.type == "people":
            sent[key] = [a for v in values for a in _SEPARATORS.split(v) if a]
        elif card.type == "list" and not card.exclusive:
            sent[key] = values
        elif values:
            sent[key] = values[0]
    return sent


def pool_members(exercise_id: str, pool: str) -> tuple[tuple[str, str], ...] | None:
    """A panel pool's members, (name, address); None for the institution,
    which only the directory can say."""
    if pool == "institution":
        return None
    panel = next((p for p in sample_data.panels_of(exercise_id) if p.key == pool), None)
    return tuple((m.name, m.email) for m in panel.members) if panel is not None else ()


def known_in(exercise_id: str, finder: Finder | None) -> Known:
    """Whom a *Select people* answer may name: a panel pool's members, by
    address in any case; for the institution, an address the directory
    finds as exactly one account. None when the directory could not be
    asked, which is not the same as finding nobody."""

    def known(pool: str, address: str) -> bool | None:
        members = pool_members(exercise_id, pool)
        if members is not None:
            return address.casefold() in {email.casefold() for _, email in members}
        if finder is None:
            return None
        try:
            return len(finder.find_users(address)) == 1
        except GraphError:
            return None

    return known


# --- What the pages read ---------------------------------------------------


@dataclass(frozen=True)
class Draft:
    """A draft as its page draws it: the questions it answers, the
    answers saved, and the revision a save must send back."""

    cards: tuple[FormCard, ...]
    answers: Mapping[str, Value]
    revision: int


def draft_of(public_id: str) -> Draft | None:
    """The draft an applicant edits, None unless the application is one."""
    session = db.new_session()
    try:
        found = session.scalar(select(Application).where(Application.public_id == public_id))
        if found is None or found.state != "draft":
            return None
        return Draft(cards(session, found), dict(found.answers or {}), found.revision)
    finally:
        session.close()


def start_refusal(exercise_id: str, person_id: int | None) -> str:
    """Why *Start an application* is not offered, as a `Refused` key ("" when
    it is): not admitted, closed, no published form (the cold read), or the
    person at *Max dossiers per person* with no draft to continue (AD4D),
    or, after Create dossiers, none of their dossiers free (AD4F)."""
    if person_id is None:
        return "not_admitted"
    session = db.new_session()
    try:
        exercise = session.scalar(select(Exercise).where(Exercise.public_id == exercise_id))
        person = session.get(Person, person_id)
        if exercise is None or person is None:
            return "not_admitted"
        try:
            _allowed(session, exercise, person)
            if form_store.current_version(session, exercise) is None:
                return "no_form"
            if eligibility.from_dossiers(session, exercise):
                _pick(session, exercise, person, "")
            elif open_draft(session, exercise, person) is None:
                _at_most(session, exercise, person)
        except Refused as refused:
            # Several free is a choice to make, not a refusal.
            return "" if refused.key == "pick" else refused.key
        return ""
    finally:
        session.close()


def _holds_draft(session: Session, exercise: Exercise, person: Person) -> bool:
    """Whether the person has a draft they may still work on while the form
    is open. One for a dossier since removed keeps its answers, though it
    left them no other and its submit is refused; one from before segment
    AD4F, for no dossier, needs them still among those who may apply (Codex
    on #4542)."""
    if exercise.archived_at is not None or exercise.deleted_at is not None:
        return False
    if not eligibility.from_dossiers(session, exercise) or not is_open(session, exercise):
        return False
    held = select(Application.id).where(
        Application.exercise_id == exercise.id,
        Application.person_id == person.id,
        Application.state == "draft",
    )
    if eligibility.may_apply(session, exercise, person) is None:
        held = held.where(Application.dossier_id.is_not(None))
    return session.scalar(held.limit(1)) is not None


def workable(exercise_id: str, person_id: int | None) -> bool:
    """Whether the person may work on an application now, a draft they hold
    or a new one: having no dossier free stops only another *Start*
    (segment AD4F)."""
    refusal = start_refusal(exercise_id, person_id)
    if refusal not in ("none_free", "no_dossier", "not_admitted"):
        return refusal == ""
    session = db.new_session()
    try:
        exercise = session.scalar(select(Exercise).where(Exercise.public_id == exercise_id))
        person = session.get(Person, person_id) if person_id is not None else None
        return (
            exercise is not None and person is not None and _holds_draft(session, exercise, person)
        )
    finally:
        session.close()


def people_pools(session: Session, exercise: Exercise) -> frozenset[str]:
    """The pools the published form's *Select people* questions name: the
    only ones its typeahead answers for (the cold read)."""
    version = form_store.current_version(session, exercise)
    asked = form_store.as_form(version).cards if version is not None else ()
    return frozenset(c.pool for c in asked if c.kind == "field" and c.type == "people")


def pool_search(
    exercise_id: str, pool: str, query: str, finder: Directory | None
) -> list[list[str]]:
    """Whom *Select people*'s typeahead offers for ``query``: a panel's
    members whose name or address holds it, else the directory's people
    (two letters at least), as [name, email], at most 20."""
    text = query.strip()
    members = pool_members(exercise_id, pool)
    if members is not None:
        key = text.casefold()
        return [
            [name, email]
            for name, email in members
            if key and (key in name.casefold() or key in email.casefold())
        ][:20]
    if finder is None or len(text) < 2:
        return []
    try:
        found = finder.search_users(text)
    except GraphError:
        return []
    return [[u.display_name, u.mail or u.user_principal_name] for u in found][:20]
