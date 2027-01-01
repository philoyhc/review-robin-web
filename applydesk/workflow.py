"""Where an exercise stands, item by item (ruling 14, segment AD1D), on
sample data.

Each item goes live on its own: the application form, each gate, each
outcome, then the exercise's close. This module gives each its state
for the chrome's status row and the current stage (the Workflow card
was removed, author 2026-11-15: it can wait). Until AD2 saves an
exercise, the states are fixed per sample exercise; nothing is saved."""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING

from applydesk import clock, sample_data, stages, tones
from applydesk.sample_data import Exercise

if TYPE_CHECKING:
    from applydesk import process_store
    from applydesk.email_store import Template

APPLICANTS, EVALUATORS = "Applicants", "Evaluators"
#: A gate's two emails to its evaluators (segment AD7B, rung 5).
INVITE, REMIND = "gate-invite", "gate-remind"


def gate_item(kind: str, key: str) -> str:
    """A gate's email as its template and its messages name it."""
    return f"{kind}-{key}"


def reviews(pairs: int, done: int) -> dict[str, str]:
    """What a gate's emails say of one evaluator's work."""
    return {
        "dossiers": f"{pairs} {'dossier' if pairs == 1 else 'dossiers'}",
        "remaining": f"{pairs - done} of {pairs} {'review' if pairs == 1 else 'reviews'}",
    }


def email_anchor(item: str, audience: str) -> str:
    """The id of an email's card on Emails (ruling 65): ``em-<item>-<audience>``,
    naming the email rather than its place, so Process's *Template →* links
    reach it whatever comes before it."""
    return f"em-{item}-{audience}"


@dataclass(frozen=True)
class Email:
    """A template owed (ruling 16): Process says which items email whom,
    and Emails lists one template per item and audience, named for its
    stage, e.g. "Review: Outcome · Applicants". ``item`` is "receipt",
    "reminder" or an outcome's key; ``ok`` whether it is written."""

    name: str
    when: str
    ok: bool
    item: str
    audience: str

    @property
    def anchor(self) -> str:
        """Its card's id on Emails (ruling 65), as Process links to it."""
        return email_anchor(self.item, self.audience)

    @property
    def usual(self) -> bool:
        """Whether Process does not tick it: it starts from its default, so
        it is never owed (segment AD7B, R7)."""
        return self.kind in USUAL or self.kind in GATE_MAIL

    @property
    def process_anchor(self) -> str:
        """The id Process opens for what ticks it (ruling 65): the form's
        card, or its outcome's. No usual email has one."""
        return "form" if self.item in _FORM_MAIL else f"outcome-{self.item}"

    @property
    def greeting(self) -> str:
        """Whom its body addresses: "applicant" or "evaluator"."""
        return "applicant" if self.audience == APPLICANTS else "evaluator"

    @property
    def kind(self) -> str:
        """Its kind, which sets its fields and its default (segment AD1L):
        "receipt", "reminder", "outcome-applicants" or "outcome-evaluators",
        or one of ``USUAL`` or ``GATE_MAIL``."""
        if self.item in _FORM_MAIL or self.item in USUAL:
            return self.item
        for kind in GATE_MAIL:
            if self.item.startswith(f"{kind}-"):
                return kind
        return "outcome-applicants" if self.audience == APPLICANTS else "outcome-evaluators"


#: The merge tags each kind of template may name (segment AD1L; ruling
#: 54): Review Robin's ``$tag`` syntax (``app/services/email_templates.py``),
#: filled when the email is sent (AD7). An evaluator's email has no
#: applicant tag, so a blind exercise's names no one.
EMAIL_FIELDS: dict[str, tuple[str, ...]] = {
    "receipt": (
        "applicant_name",
        "exercise_name",
        "application_id",
        "exercise_url",
        "help_contact",
    ),
    "reminder": ("applicant_name", "exercise_name", "closes", "exercise_url", "help_contact"),
    "outcome-applicants": (
        "applicant_name",
        "exercise_name",
        "stage_name",
        "outcome",
        "exercise_url",
        "help_contact",
    ),
    "outcome-evaluators": (
        "evaluator_name",
        "exercise_name",
        "stage_name",
        "outcome",
        "exercise_url",
        "help_contact",
    ),
    "correction": (
        "applicant_name",
        "exercise_name",
        "application_id",
        "stage_name",
        "change",
        "outcome",
        "exercise_url",
        "help_contact",
    ),
    "change": ("applicant_name", "exercise_name", "changes", "exercise_url", "help_contact"),
    "timeline": (
        "applicant_name",
        "exercise_name",
        "title",
        "text",
        "date",
        "exercise_url",
        "help_contact",
    ),
    INVITE: (
        "evaluator_name",
        "exercise_name",
        "gate_name",
        "dossiers",
        "review_robin_url",
        "help_contact",
    ),
    REMIND: (
        "evaluator_name",
        "exercise_name",
        "gate_name",
        "remaining",
        "review_robin_url",
        "help_contact",
    ),
}

#: Each kind's name, as the Emails side card lists a tag's kinds.
KIND_LABELS: dict[str, str] = {
    "receipt": "Receipt",
    "reminder": "Reminder",
    "outcome-applicants": "Outcome · Applicants",
    "outcome-evaluators": "Outcome · Evaluators",
    "correction": "Result changed",
    "change": "Exercise changed",
    "timeline": "Added to the timeline",
    INVITE: "Invitation · Evaluators",
    REMIND: "Reminder · Evaluators",
}


#: What each tag stands for, shown beside it in *Insert field* and on the
#: Emails side card.
TAG_HELP: dict[str, str] = {
    "applicant_name": "the applicant's name",
    "evaluator_name": "the evaluator's name",
    "exercise_name": "the exercise's name",
    "application_id": "the application's ID",
    "closes": "when the form closes",
    "stage_name": "the stage's name",
    "change": "“corrected” or “withdrawn”",
    "changes": "what changed, one to a line",
    "title": "the entry's title",
    "text": "the entry's text",
    "date": "the entry's date, if it has one",
    "outcome": "the outcome (to evaluators, its tally; “none” once withdrawn)",
    "exercise_url": "the link to the exercise's page",
    "gate_name": "the gate's name",
    "dossiers": "how many they review, “12 dossiers”",
    "remaining": "how many are not done, “3 of 12 reviews”",
    "review_robin_url": "the link to Review Robin",
    "help_contact": "the exercise's help contact",
}

#: Each kind's default subject and body, written with its own tags. As
#: Review Robin's, a default body drops a line whose tag comes out empty.
DEFAULT_TEMPLATES: dict[str, tuple[str, str]] = {
    "receipt": (
        "$exercise_name: application received",
        "Dear $applicant_name,\n\nThank you for applying to $exercise_name. Your application,"
        " $application_id, has been received.\n\nYou can see it, and how the exercise"
        " stands, at $exercise_url\n\nQuestions? Contact $help_contact.",
    ),
    "reminder": (
        "$exercise_name: your application is still a draft",
        "Dear $applicant_name,\n\nYour application to $exercise_name is saved as a draft and"
        " has not been submitted. Applications close on $closes.\n\nFinish and submit it"
        " at $exercise_url\n\nQuestions? Contact $help_contact.",
    ),
    "outcome-applicants": (
        "$exercise_name: $stage_name outcome",
        "Dear $applicant_name,\n\nThe outcome of $stage_name for your application to"
        " $exercise_name is: $outcome.\n\nMore at $exercise_url\n\nQuestions? Contact"
        " $help_contact.",
    ),
    "outcome-evaluators": (
        "$exercise_name: $stage_name outcome released",
        "Dear $evaluator_name,\n\nThe outcome of $stage_name in $exercise_name has been"
        " released: $outcome.\n\nThank you for your evaluations. More at"
        " $exercise_url\n\nQuestions? Contact $help_contact.",
    ),
    "correction": (
        "$exercise_name: your $stage_name result has changed",
        "Dear $applicant_name,\n\nYour $stage_name result for your application to"
        " $exercise_name, $application_id, has been $change.\n\nYour result is now:"
        " $outcome.\n\nMore at $exercise_url\n\nQuestions? Contact $help_contact.",
    ),
    "change": (
        "$exercise_name: something has changed",
        "Dear $applicant_name,\n\nThis has changed in $exercise_name:\n\n$changes\n\nMore at"
        " $exercise_url\n\nQuestions? Contact $help_contact.",
    ),
    "timeline": (
        "$exercise_name: $title",
        "Dear $applicant_name,\n\n$text\n\nDate: $date\n\nMore at $exercise_url"
        "\n\nQuestions? Contact $help_contact.",
    ),
    INVITE: (
        "$exercise_name: your review in Review Robin",
        "Dear $evaluator_name,\n\nYou are asked to review $dossiers for $exercise_name,"
        " $gate_name. Sign in to Review Robin at $review_robin_url with this email address to"
        " start.\n\nQuestions? Contact $help_contact.",
    ),
    REMIND: (
        "Reminder: $exercise_name, your review in Review Robin",
        "Dear $evaluator_name,\n\nYou have $remaining still to finish for $exercise_name,"
        " $gate_name. Sign in to Review Robin at $review_robin_url to finish."
        "\n\nQuestions? Contact $help_contact.",
    ),
}


#: The form's emails, each to applicants: what it is, and when it goes.
_FORM_MAIL = {
    "receipt": ("Receipt", "When an application is submitted"),
    "reminder": ("Reminder", "To drafts, 7 days before the form closes"),
}

#: The emails Process does not tick (segment AD7B, R7), each to applicants:
#: its name on Emails, and when it goes. Each starts from its default.
USUAL: dict[str, tuple[str, str]] = {
    "correction": (
        "Results: Corrected or withdrawn",
        "When you correct or withdraw a released result and tick its email",
    ),
    "change": ("Exercise: Something changed", "When you press Email everyone concerned on Home"),
    "timeline": (
        "Exercise: Added to the timeline",
        "When you post to the timeline on Messages and tick Also email it",
    ),
}

#: As ``USUAL``, each gate's own: what it is, and when it goes.
GATE_MAIL: dict[str, tuple[str, str]] = {
    INVITE: ("Invitation", "When you press Invite evaluators on the gate's page"),
    REMIND: ("Reminder", "When you press Remind those not done on the gate's page"),
}

#: What each sample exercise's Process says emails whom: (item, audience).
_SENDS: dict[str, frozenset[tuple[str, str]]] = {
    "wa9juxbc2t": frozenset(
        {
            ("receipt", APPLICANTS),
            ("reminder", APPLICANTS),
            ("o1", APPLICANTS),
            ("o2", APPLICANTS),
            ("o2", EVALUATORS),
        }
    ),
    "k7mfr3pq8z": frozenset({("receipt", APPLICANTS), ("o1", APPLICANTS)}),
    "r6tm4kq9wz": frozenset({("receipt", APPLICANTS)}),
}

#: A form's receipt, for an exercise whose Process is not set up yet.
_DEFAULT_SENDS = frozenset({("receipt", APPLICANTS)})

#: The templates already written on Emails; the rest are owed.
_WRITTEN: dict[str, frozenset[tuple[str, str]]] = {
    "wa9juxbc2t": frozenset(
        {
            ("receipt", APPLICANTS),
            ("reminder", APPLICANTS),
            ("o1", APPLICANTS),
        }
    ),
    "k7mfr3pq8z": frozenset({("receipt", APPLICANTS)}),
    "r6tm4kq9wz": frozenset({("receipt", APPLICANTS)}),
}


@dataclass(frozen=True)
class Pill:
    """One entry in the status row: its label, its text, its tone (a
    chip class: ok, info, warn, mute)."""

    label: str
    text: str
    tone: str


def _stored_form(exercise_id: str) -> process_store.StoredForm | None:
    from applydesk import db, process_store

    session = db.new_session()
    try:
        return process_store.stored_form(session, exercise_id)
    finally:
        session.close()


def form_state(exercise: Exercise, at: datetime | None = None) -> str:
    """The application form's state: Draft, Open or Closed. Once the
    timeline is stored, as its stage holds it (ruling 76), an open form
    being Closed when its stage's end has passed (segment AD3, R1): nothing
    is written, so a later end opens it again. Before that, the exercise's.
    A closed exercise's is Closed (R8). ``at`` is a zoned moment, else now."""
    if exercise.closed_at is not None:
        return "Closed"
    stored = _stored_form(exercise.public_id)
    if stored is not None:
        if stored.state == "open" and stored.past(sample_data.now(exercise, at)):
            return "Closed"
        return {"draft": "Draft", "open": "Open", "closed": "Closed"}.get(stored.state, "Draft")
    if exercise.state == "Draft":
        return "Draft"
    return "Open" if exercise.form_open else "Closed"


def form_action(exercise: Exercise) -> tuple[str, str, str] | None:
    """The move Home's next step offers on the application form (ruling
    76): its label, the move it posts ("open", "closed" or "reopened"),
    and why it is not offered yet ("" when it is). None with no form, or
    one closed that cannot reopen (`form_closed`), or in a closed exercise."""
    if exercise.closed_at is not None or stages.plan_of(exercise.public_id).form_stage is None:
        return None
    state = form_state(exercise)
    if state == "Open":
        return ("Close form", "closed", "")
    stored = _stored_form(exercise.public_id)
    past = stored is not None and stored.past(sample_data.now(exercise))
    if state == "Closed":
        if stored is None or past or concluded_after_form(exercise.public_id):
            return None
        return ("Reopen form", "reopened", "")
    from applydesk import locks  # locks reads this module's steps

    # Published as its stages are, not the sample's stored state: an
    # exercise made as a draft is published by publishing a stage (Codex
    # on #4161).
    if locks.exercise_status(exercise) == "Draft":
        return ("Open form", "open", "A draft's form opens once the exercise is published.")
    if past:
        return ("Open form", "open", "Its stage's end has passed: move it later on Process first.")
    return ("Open form", "open", "")


def form_closed(exercise: Exercise) -> str:
    """When a closed form closed, "30 Sep 2026, 23:59": when an operator
    closed it, else its stage's end (segment AD3). "" for one not closed,
    or with no time on record."""
    if form_state(exercise) != "Closed":
        return ""
    stored = _stored_form(exercise.public_id)
    zone = sample_data.timezone(exercise)
    if stored is not None and stored.state == "closed" and stored.closed_at is not None:
        return clock.day_and_time(stored.closed_at, zone)
    if exercise.closed_at is not None and not (
        stored is not None and stored.past(clock.wall(zone, at=clock.aware(exercise.closed_at)))
    ):
        # Still open when the exercise closed: that closed it (R8).
        return clock.day_and_time(exercise.closed_at, zone)
    when = stages.closes_text(exercise.public_id)
    return "" if when == "Not set" else when


def closed_on_its_date(exercise: Exercise) -> bool:
    """Whether the form closed because its stage's end passed, no operator
    having closed it (segment AD3, R1)."""
    stored = _stored_form(exercise.public_id)
    return stored is not None and stored.state == "open" and stored.past(sample_data.now(exercise))


def form_note(exercise: Exercise) -> str:
    """Home's line on a form that has closed, and how to open it again
    while that is possible (segment AD3), or why it stays closed; "" for any
    other, and in a closed exercise."""
    if exercise.closed_at is not None or form_state(exercise) != "Closed":
        return ""
    when, by_date = form_closed(exercise), closed_on_its_date(exercise)
    if by_date:
        line = f"The form closed on its date, {when}."
    else:
        line = f"The form was closed on {when}." if when else "The form is closed."
    stored = _stored_form(exercise.public_id)
    past = stored is not None and stored.past(sample_data.now(exercise))
    if gate := concluded_after_form(exercise.public_id):
        line += f" {gate} has its results in, so it stays closed, even if its end moves later."
    elif past:
        line += " To open it again, move its stage's end later on Process"
        line += "." if by_date else ", then reopen the form."
    return line


#: A gate's states once sent (segment AD1M): *Closed* is a session
#: Review Robin has closed whose results are not yet pulled (ruling 57);
#: *Detached* one unlinked there, re-sent and pulled no more.
SENT_STATES = ("Sent", "Closed", "Detached", "Results in")


def gate_opened(state: str, line: str) -> bool:
    """Whether a gate's Review Robin session has opened (ruling 29): its
    results are in, its session closed or detached there (segment AD1M),
    or it is sent and under way. A sent gate whose session has not opened
    is still changed on Process, each change re-sent."""
    return state in ("Results in", "Closed", "Detached") or (state == "Sent" and bool(line))


#: A stored state (`models.RR_STATES`) as the pages name it; a gate only
#: set up reads as not sent, its readiness derived (AD-33).
_SENT_LABEL = {
    "sent": "Sent",
    "opened": "Sent",
    "closed": "Closed",
    "detached": "Detached",
    "results_in": "Results in",
}

#: What `Gate.rr_state` holds from a gate's first send on.
SENT = tuple(_SENT_LABEL)


def gate_sent(exercise_id: str, key: str) -> tuple[str, str]:
    """A gate's state as Review Robin last reported it (segment AD2T), one
    of ``SENT_STATES`` with its line, else ("Not sent", ""). The line is
    counted from the progress the last pull stored, "18 of 27 reviewed",
    and is empty for a session not yet opened. For the many callers that
    ask only whether a gate is sent, opened or complete: no readiness is
    worked out (the cold read on AD-33: deriving it for every row on
    Dossiers nearly doubled the page's time)."""
    from applydesk import rr_store

    kept = rr_store.kept(exercise_id, key)
    label = _SENT_LABEL.get(kept.state)
    if label is None:
        return ("Not sent", "")
    if kept.state == "sent":
        return (label, "")
    line = f"{kept.reviewed:,} of {kept.pairs:,} reviewed"
    return (label, f"{line} when unlinked" if kept.state == "detached" else line)


def gate_state(exercise_id: str, key: str) -> tuple[str, str]:
    """A gate's state and its line, e.g. ("Sent", "18 of 27 interviewed").
    A gate not yet sent is *Ready* only as ``gate_readiness`` derives it
    (AD-33): only what Review Robin reports is stored (segment AD2T)."""
    sent = gate_sent(exercise_id, key)
    if sent[0] != "Not sent":
        return sent
    gate = _planned(exercise_id, key)
    if gate is None:
        return ("Not ready", "")
    why = gate_readiness(exercise_id, gate)
    return ("Not ready", why) if why else ("Ready", "")


def _planned(exercise_id: str, key: str) -> stages.Gate | None:
    """The gate Process plans under ``key``, else None."""
    return next(
        (
            c
            for c in stages.plan_of(exercise_id).columns
            if isinstance(c, stages.Gate) and c.key == key
        ),
        None,
    )


def gate_unready(exercise_id: str, key: str) -> str:
    """``gate_readiness`` by key, whatever has been sent: a sent gate's
    state reads "Sent", and a re-send meets the same check (FB1)."""
    gate = _planned(exercise_id, key)
    return (
        "The gate is no longer in the process"
        if gate is None
        else gate_readiness(exercise_id, gate)
    )


def gate_readiness(exercise_id: str, gate: stages.Gate) -> str:
    """Why a gate is not ready to send or re-send, else "" (rulings 24, 27, 34),
    the first reason in this order: its stage published; a result; its
    evaluators; every submitted row's entry decided, at least one entered;
    every dossier entered assigned, none short; and, under *Suggested,
    then approved*, every dossier's evaluators approved (saved on the gate
    page, segment AD2P rung 5)."""
    plan = stages.plan_of(exercise_id)
    stage = next((s for s in plan.stages if gate in s.columns), None)
    if stage is None or stage.status != "Published":
        return "Its stage is not published"
    if not gate.results:
        return "No result yet"
    srcs, _ = stages.sources_of(exercise_id, gate)
    if not srcs:
        return "No evaluators yet"
    undecided = sum(
        1
        for r in plan.rows
        if r.dossier.enterable
        and r.cells.get(gate.key, stages.Cell("")).value not in ("Entered", "Not entered")
    )
    if undecided:
        return f"{undecided} {'entry' if undecided == 1 else 'entries'} to decide"
    rows, _ = stages.assignments(exercise_id, gate)
    if not rows:
        return "No dossiers entered yet"
    if gate.mode == "assigned" and not any(a.evaluators for a in rows):
        return f"{len(rows)} {'dossier' if len(rows) == 1 else 'dossiers'} to assign"
    short = sum(1 for a in rows if a.needs_evaluators)
    if short:
        return f"{short} {'dossier' if short == 1 else 'dossiers'} short of evaluators"
    waiting = sum(1 for a in rows if not a.approved)
    if gate.mode == "suggested" and waiting:
        return f"{waiting} {'dossier' if waiting == 1 else 'dossiers'} to approve"
    return ""


def progress_of(
    exercise_id: str, key: str, people: tuple[tuple[str, str, int], ...]
) -> tuple[tuple[str, str, int, int], ...]:
    """Each paired evaluator's progress as the last pull stored it (segment
    AD2T): (name, email, pairs, done), matched by email; none done for an
    evaluator the pull did not report, or a gate whose session has not
    opened."""
    from applydesk import rr_store

    done = rr_store.kept(exercise_id, key).done or {}
    return tuple(
        (name, email, n, min(n, done.get(email.casefold(), 0))) for name, email, n in people
    )


def sends(exercise_id: str, item: str, audience: str) -> bool:
    """Whether Process has the item ("receipt", "reminder" or an outcome's
    key) email the audience: as Process last recorded its ticks (segment
    AD2L), else the sample's."""
    return ticked(_stored_sends(exercise_id), exercise_id, item, audience)


def ticked(
    saved: frozenset[tuple[str, str]] | None, exercise_id: str, item: str, audience: str
) -> bool:
    """`sends`, from ticks already read: a caller inside a transaction reads
    them in it."""
    if saved is not None:
        return (item, audience) in saved
    return (item, audience) in _SENDS.get(exercise_id, _DEFAULT_SENDS)


def fill(text: str, values: Mapping[str, str], *, default: bool = False) -> str:
    """A template's text with its tags filled, as the Emails card's Preview
    fills it: ``$$`` is a ``$``, and a tag nobody knows stays as typed. A
    ``default`` body drops each line whose tag comes out empty."""

    def put(m: re.Match[str]) -> str:
        tag = m.group(1) or m.group(2)
        return "$" if tag is None else values.get(tag, m.group(0))

    lines = text.split("\n")
    if default:
        empty = [
            any(
                (m.group(1) or m.group(2)) in values and not values[m.group(1) or m.group(2)]
                for m in _TAG.finditer(line)
            )
            for line in lines
        ]
        lines = [line for line, gone in zip(lines, empty, strict=True) if not gone]
        lines = re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).split("\n")
    return _TAG.sub(put, "\n".join(lines)).strip()


_TAG = re.compile(r"\$\$|\$(?:([A-Za-z_][A-Za-z0-9_]*)|\{([A-Za-z_][A-Za-z0-9_]*)\})")


def _stored_sends(exercise_id: str) -> frozenset[tuple[str, str]] | None:
    """The ticks Process last recorded (segment AD2L), else None."""
    from applydesk import email_store

    return email_store.stored_sends(exercise_id)


def _stored_templates(exercise_id: str) -> dict[tuple[str, str], Template]:
    """Each template an Emails card saved (segment AD2L), by (item,
    audience)."""
    from applydesk import email_store

    return dict(email_store.stored_templates(exercise_id))


def _blank_emails(exercise_id: str) -> bool:
    """An exercise none of whose templates is written until saved: an
    ordinary one (segment AD2G), not a sample."""
    return not sample_data.is_sample(exercise_id)


def process_revision(exercise_id: str) -> int:
    """How many times Process has saved the exercise (segment AD2C): an
    Emails page opened before the latest names outcomes the save may have
    retired, so its saves are refused (Codex on #4028)."""
    from applydesk import process_store

    return process_store.revision(exercise_id)


def foreign_tags(kind: str, text: str) -> tuple[str, ...]:
    """The merge tags a template's text names that its kind does not take
    (another kind's): refused on Save, as the card's script refuses them.
    An unknown tag stays as typed."""
    every = {f for fields in EMAIL_FIELDS.values() for f in fields}
    mine = set(EMAIL_FIELDS[kind])
    out: list[str] = []
    for m in _TAG.finditer(text):
        tag = m.group(1) or m.group(2)
        if tag and tag in every and tag not in mine and tag not in out:
            out.append(tag)
    return tuple(out)


def template_text(exercise_id: str, email: Email) -> tuple[str, str, int]:
    """A card's subject, body and version as the page opens it, from one
    read, so the text and the version a card carries always agree (cold
    read): as its card last saved them (segment AD2L); else a sample's
    written one its kind's default, an owed one (or an ordinary exercise's)
    empty, at version 0."""
    own = _stored_templates(exercise_id).get((email.item, email.audience))
    if own is not None:
        return own.subject, own.body, own.version
    subject, body = DEFAULT_TEMPLATES[email.kind] if email.ok else ("", "")
    return subject, body, 0


def sample_wrote(exercise_id: str, pair: tuple[str, str]) -> bool:
    """Whether a template never saved counts as written: as the sample has
    it; an ordinary exercise's is owed."""
    return not _blank_emails(exercise_id) and pair in _WRITTEN.get(exercise_id, frozenset())


def emails(exercise_id: str) -> tuple[Email, ...]:
    """Every template the exercise's Process makes owed, in timeline
    order: the form's, then each outcome's per audience (ruling 16). One
    is written once its card saved a subject and a body (segment AD2L);
    one never saved, as the sample has it (an ordinary exercise's, owed)."""
    plan = stages.plan_of(exercise_id)
    stored = _stored_templates(exercise_id)
    ticked = _stored_sends(exercise_id)  # one read for every item (cold read)

    def ticks(item: str, audience: str) -> bool:
        if ticked is not None:
            return (item, audience) in ticked
        return (item, audience) in _SENDS.get(exercise_id, _DEFAULT_SENDS)

    sample: frozenset[tuple[str, str]] = (
        frozenset() if _blank_emails(exercise_id) else _WRITTEN.get(exercise_id, frozenset())
    )

    def is_written(pair: tuple[str, str]) -> bool:
        own = stored.get(pair)
        return own.written if own is not None else pair in sample

    out: list[Email] = []
    for st in plan.stages:
        if st.form:
            for item, (what, when) in _FORM_MAIL.items():
                if ticks(item, APPLICANTS):
                    name = f"{st.label}: {what} · {APPLICANTS}"
                    ok = is_written((item, APPLICANTS))
                    out.append(Email(name, when, ok, item, APPLICANTS))
        for c in st.columns:
            if isinstance(c, stages.Outcome):
                for who in (APPLICANTS, EVALUATORS):
                    if ticks(c.key, who):
                        name = f"{st.label}: Outcome · {who}"
                        when = f"When {c.label} is released"
                        out.append(Email(name, when, is_written((c.key, who)), c.key, who))
    return tuple(out)


def usual_emails(exercise_id: str) -> tuple[Email, ...]:
    """The templates Process does not tick (``GATE_MAIL``, each gate's, and
    ``USUAL``): always written, as the default until saved. A corrected
    result's needs an outcome."""
    columns = stages.plan_of(exercise_id).columns
    outcomes = any(isinstance(c, stages.Outcome) for c in columns)
    gates = tuple(
        Email(
            f"Gate {c.number}{f', {c.label}' if c.label else ''}: {what} · {EVALUATORS}",
            when,
            True,
            gate_item(kind, c.key),
            EVALUATORS,
        )
        for c in columns
        if isinstance(c, stages.Gate)
        for kind, (what, when) in GATE_MAIL.items()
    )
    return gates + tuple(
        Email(f"{name} · {APPLICANTS}", when, True, item, APPLICANTS)
        for item, (name, when) in USUAL.items()
        if outcomes or item != "correction"
    )


def tag_rows(emails: tuple[Email, ...]) -> tuple[tuple[str, str, tuple[str, ...]], ...]:
    """The Emails side card's merge tags (author, 2026-11-19): each tag some
    email on the page can take, its description and the kinds that take
    it, in ``TAG_HELP``'s order."""
    kinds = [k for k in EMAIL_FIELDS if any(e.kind == k for e in emails)]
    return tuple(
        (tag, help, tuple(KIND_LABELS[k] for k in kinds if tag in EMAIL_FIELDS[k]))
        for tag, help in TAG_HELP.items()
        if any(tag in EMAIL_FIELDS[k] for k in kinds)
    )


def sample_values(exercise: Exercise, email: Email) -> dict[str, str]:
    """What Preview fills a template's fields with (segment AD1L): the
    exercise's first submitted application, the outcome's value in its row
    (to an applicant) or its tally (to an evaluator), and the evaluator
    the first member of the first panel evaluating at the gates the
    outcome reads.
    ``exercise_url`` is the participant page's app path; the route adds
    the mount.
    Only the email's kind's fields."""
    plan = stages.plan_of(exercise.public_id)
    # A usual email is about no one outcome: the first stands for it.
    # A gate's reads its own gate.
    item = email.item
    if email.kind in GATE_MAIL:
        item = item.removeprefix(f"{email.kind}-")
    elif email.usual:
        item = next((c.key for c in plan.columns if isinstance(c, stages.Outcome)), "")
    held = next(
        (
            (r, a)
            for r in plan.rows
            if (a := r.dossier.answered) is not None and a.state == "Submitted"
        ),
        None,
    )
    row = held[0] if held else None
    stage = next((st for st in plan.stages if any(c.key == item for c in st.columns)), None)
    outcome = next((c for c in plan.columns if c.key == item), None)
    panels = {p.key: p for p in sample_data.panels_of(exercise.public_id)}
    # The gates an outcome reads, which sit in the stages before its own
    # (segment AD2Z: an outcome is a stage of its own).
    gates = (
        stages.scope(plan, outcome)
        if isinstance(outcome, stages.Outcome)
        else (outcome,)
        if isinstance(outcome, stages.Gate)
        else tuple(c for c in (stage.columns if stage else ()) if isinstance(c, stages.Gate))
    )
    refs = [
        s.ref
        for c in gates
        for s in stages.sources_of(exercise.public_id, c)[0]
        if s.kind == "panel" and s.ref in panels and panels[s.ref].members
    ]
    member = panels[refs[0]].members[0] if refs else None
    value = row.cells[item].value if row and item in row.cells else ""
    every = {
        "applicant_name": row.dossier.name if row else "",
        "exercise_name": exercise.name,
        "application_id": held[1].public_id if held else "",
        "closes": stages.closes_text(exercise.public_id),
        "stage_name": stage.label if stage else "",
        "change": "corrected",
        "changes": "- Results expected set to “March 2027”\n"
        "- The application form's questions changed",
        "title": "Interviews",
        "text": "Interviews will be held in the week of 9 March.",
        "date": "9 Mar 2027",
        "outcome": (
            stages.counts(plan, outcome)
            if isinstance(outcome, stages.Outcome) and email.audience == EVALUATORS
            else value or "Pending"
        ),
        "evaluator_name": member.name if member else "",
        "exercise_url": f"/me/exercises/{exercise.public_id}",
        "gate_name": (outcome.label or f"Gate {outcome.number}")
        if isinstance(outcome, stages.Gate)
        else "",
        **reviews(12, 9),
        "review_robin_url": "",  # the route's, beside Apply Desk on the host
        "help_contact": sample_data.help_contact(exercise),
    }
    return {f: every[f] for f in EMAIL_FIELDS[email.kind]}


def outcome_emails(exercise_id: str, outcome_key: str) -> tuple[Email, ...]:
    """The emails an outcome's release sends, as Process sets them."""
    return tuple(e for e in emails(exercise_id) if e.item == outcome_key)


@dataclass(frozen=True)
class Counts:
    """An exercise's applications by state, the one count every page uses
    (AD-41): the lobby, Home's form line and the status row."""

    submitted: int
    drafts: int
    withdrawn: int


def after_form(plan: stages.Plan) -> list[stages.Gate]:
    """The gates after the Form, in order."""
    form = next((n for n, st in enumerate(plan.stages) if st.form), -1)
    return [c for st in plan.stages[form + 1 :] for c in st.columns if isinstance(c, stages.Gate)]


def _completed_after_form(exercise_id: str, plan: stages.Plan) -> list[stages.Gate]:
    """The gates after the Form whose results are in, in order."""
    return [c for c in after_form(plan) if gate_sent(exercise_id, c.key)[0] == "Results in"]


def concluded_after_form(exercise_id: str) -> str:
    """The first gate after the Form whose results are in, by its label,
    else "": from then on a closed form stays closed (segment AD3)."""
    done = _completed_after_form(exercise_id, stages.plan_of(exercise_id))
    return (done[0].label or f"Gate {done[0].number}") if done else ""


def closed_by(exercise_id: str) -> dict[str, str]:
    """Rulings 45 and 49: a submitted application may be withdrawn, or
    returned to draft by the operator, until a gate holding its dossier
    completes (*Results in*), as the gate itself may go back to draft until
    then (ruling 48). By application: the first such gate's label, for
    every submitted application it has closed. Only a gate after the Form
    counts: one before a later Form (segment AD4F) held the dossier before
    there was an application."""
    plan = stages.plan_of(exercise_id)
    return _held_at(plan, _completed_after_form(exercise_id, plan))


def sent_with(exercise_id: str) -> dict[str, str]:
    """Each submitted application whose dossier is at a gate already sent,
    by its ID: the first such gate's label. *Return to draft* then warns
    that evaluators may have read it (segment AD3, R4)."""
    plan = stages.plan_of(exercise_id)
    sent = [c for c in after_form(plan) if gate_sent(exercise_id, c.key)[0] != "Not sent"]
    return _held_at(plan, sent)


def _held_at(plan: stages.Plan, gates: list[stages.Gate]) -> dict[str, str]:
    """Each submitted application entered at one of ``gates``, by its ID:
    the first such gate's label."""
    out: dict[str, str] = {}
    for r in plan.rows:
        app = r.dossier.answered
        if app is None or app.state != "Submitted":
            continue
        for c in gates:
            cell = r.cells.get(c.key)
            if cell and cell.value == "Entered":
                out[app.public_id] = c.label or f"Gate {c.number}"
                break
    return out


def withdrawal_closed_by(exercise_id: str, public_id: str) -> str:
    """The gate that closed this application's withdrawal, else ""."""
    return closed_by(exercise_id).get(public_id, "")


def counts_of(exercise_id: str) -> Counts:
    apps = sample_data.applications_of(exercise_id)
    return Counts(
        sum(a.state == "Submitted" for a in apps),
        sum(a.state == "Draft" for a in apps),
        sum(a.state == "Withdrawn" for a in apps),
    )


def plural(n: int, one: str, many: str = "") -> str:
    """ "1 draft", "3 drafts": the one pluralizer (AD-41)."""
    return f"{n:,} {one if n == 1 else (many or one + 's')}"


def status_row(exercise: Exercise) -> tuple[Pill, ...]:
    """The chrome's status row: the exercise, then the form, gates,
    outcomes and emails, then applications received."""
    plan = stages.plan_of(exercise.public_id)
    gates = [c for c in plan.columns if isinstance(c, stages.Gate)]
    outcomes = [c for c in plan.columns if isinstance(c, stages.Outcome)]
    counted = counts_of(exercise.public_id)
    submitted, drafts = counted.submitted, counted.drafts
    # The exercise's status follows its stages (segment AD1K); imported
    # here, as locks reads this module.
    from applydesk import locks

    ex_status = locks.exercise_status(exercise)
    form = form_state(exercise)
    done = sum(gate_sent(exercise.public_id, g.key)[0] == "Results in" for g in gates)
    released = sum(bool(o.released) for o in outcomes)
    mail = emails(exercise.public_id)
    kept = sum(e.ok for e in mail)
    return (
        # As each stage's chip on Process and Home (locks.STATUS_CHIP).
        Pill("Exercise", ex_status, tones.tone(ex_status)),
        Pill("Form", form, tones.tone(form)),
        Pill(
            "Gates",
            f"{done} of {len(gates)} done" if gates else "none",
            "info" if gates else "warn",
        ),
        Pill(
            "Outcomes",
            f"{released} of {len(outcomes)} released" if outcomes else "none",
            "info" if outcomes else "warn",
        ),
        Pill(
            "Emails",
            f"{kept} of {len(mail)}" if mail else "none",
            "info" if mail and kept == len(mail) else "warn",
        ),
        # With the drafts, as Home's Counts card had them (segment AD1I).
        Pill(
            "Applications",
            f"{submitted:,} submitted" + (f" · {plural(drafts, 'draft')}" if drafts else ""),
            "info" if submitted else "mute",
        ),
    )


@dataclass(frozen=True)
class Step:
    """One step of the timeline: the form, a gate, an outcome or the
    close, in timeline order (ruling 14)."""

    group: str  # the stage it sits in, by its label, or "Close"
    kind: str  # "Gate 1", "Outcome 2", "" for the form and the close
    title: str
    state: str
    when: str
    line: str  # progress, or what it waits on
    action: str  # what the step's button would do; inert until AD2
    done: bool
    blocked: str = ""  # why it is not ready, when it is not
    link: str = ""  # a page to open instead of an action, e.g. "evaluations"
    stage: int = 0  # the stage's number; 0 for the close (segment AD1T)


def steps(exercise: Exercise) -> tuple[Step, ...]:
    """The exercise's timeline, step by step: each
    stage's application form, gates and outcomes in their set order, then
    the close (ruling 15). An exercise whose applications came from
    elsewhere has no form step."""
    plan = stages.plan_of(exercise.public_id)
    form = form_state(exercise)
    out: list[Step] = []
    for r in plan.stages:
        if r.form:  # the form, where its stage sits in the timeline
            out.append(
                Step(
                    r.label,
                    "",
                    "Application form",
                    form,
                    r.dates,
                    f"{counts_of(exercise.public_id).submitted:,} submitted"
                    if form != "Draft"
                    else "Not open yet",
                    {"Draft": "Open form…", "Open": "Close form…"}.get(form, ""),
                    form == "Closed",
                    stage=r.number,
                )
            )
        for c in r.columns:
            if isinstance(c, stages.Gate):
                state, line = gate_state(exercise.public_id, c.key)
                out.append(
                    Step(
                        r.label,
                        f"Gate {c.number}",
                        c.label,
                        state,
                        r.dates,
                        line,
                        "" if state in SENT_STATES else "Send…",
                        state == "Results in",
                        link="evaluations" if state in ("Sent", "Closed", "Detached") else "",
                        stage=r.number,
                    )
                )
            else:
                released = bool(c.released)
                # An owed email holds back a release still to come (ruling 16).
                owed = [
                    e.audience.lower()
                    for e in outcome_emails(exercise.public_id, c.key)
                    if not e.ok and not released
                ]
                # So does reaching nobody (segment AD7A, R8), as
                # `locks.release_lock` refuses it.
                nobody = not released and not c.reaches
                blocked = (
                    "Not ready: it reaches nobody"
                    if nobody
                    else f"Not ready: its {'email' if len(owed) == 1 else 'emails'} to"
                    f" {' and '.join(owed)} {'is' if len(owed) == 1 else 'are'} not written"
                    if owed
                    else ""
                )
                out.append(
                    Step(
                        r.label,
                        f"Outcome {c.number}",
                        c.label,
                        "Released" if released else "Pending",
                        c.released or (f"Opens {c.opens}" if c.opens else f"Due {c.due}"),
                        "" if released else "Decided on Dossiers",
                        "" if released else "Release…",
                        released,
                        blocked,
                        stage=r.number,
                    )
                )
    # The close follows the last stage with something to decide: one
    # holding only the application gives no date for it.
    decided = [st for st in plan.stages if st.columns]
    last_when = decided[-1].when if decided else None
    last = clock.short(last_when.end) if last_when else ""
    out.append(
        Step(
            "Close",
            "",
            "Close and archive",
            exercise.state if exercise.state in ("Closed", "Archived") else "—",
            f"After {last}" if last else "After the last outcome",
            "Extract data first",
            "Close…",
            exercise.state == "Archived",
        )
    )
    return tuple(out)


def next_step(all_steps: tuple[Step, ...]) -> Step | None:
    """The earliest step not yet done: it names the current stage."""
    return next((s for s in all_steps if not s.done), None)


def current_stage(exercise: Exercise) -> str:
    """The stage the exercise is in: the one holding its next step, or
    its last once every step is done (ruling 15)."""
    all_steps = steps(exercise)
    now = next_step(all_steps)
    if now is not None and now.group != "Close":
        return now.group
    plan = stages.plan_of(exercise.public_id)
    return plan.stages[-1].label if plan.stages else ""


def stage_position(exercise: Exercise) -> tuple[int, int, str]:
    """Where the exercise stands on Process, as the Operator Lobby's Status
    prints it (segment AD1T): the number of the stage holding its next
    step, or the last once every step is done (as `current_stage`); how
    many stages; and that stage's name ("" when unnamed), e.g.
    (3, 3, "Interviews"). Found by number, as two stages may share a name."""
    plan = stages.plan_of(exercise.public_id)
    if not plan.stages:
        return (0, 0, "")
    now = next_step(steps(exercise))
    at = next((st for st in plan.stages if now and st.number == now.stage), plan.stages[-1])
    return (plan.stages.index(at) + 1, len(plan.stages), at.name)


def panels_sent(exercise_id: str) -> dict[str, tuple[str, ...]]:
    """The opened gates each panel evaluates, by panel key (AD1F
    Semantics, ruling 29): a gate whose Review Robin session has opened
    keeps the roster it opened with, which the Panels page says, e.g.
    {"panel-a": ("Gate 1",)}. Every panel source counts (AD-49)."""
    sent: dict[str, list[str]] = {}
    for c in stages.plan_of(exercise_id).columns:
        if isinstance(c, stages.Gate) and gate_opened(*gate_sent(exercise_id, c.key)):
            for key in stages.gate_panels(exercise_id, c):
                sent.setdefault(key, []).append(f"Gate {c.number}")
    return {k: tuple(v) for k, v in sent.items()}
