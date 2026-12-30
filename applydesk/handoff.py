"""The bundle a gate is sent to Review Robin with (segment AD1M; ruling
24; `spec/handoffs.md` §4): reviewers, reviewees, relationships and a
Settings CSV, built from the gate's pairs and its card on Process. Pure
functions over the sample; AD6 posts these same files.

- **Reviewers**: each paired evaluator by name and email; no tags.
- **Reviewees**: each dossier entered at the gate, keyed by its
  application ID, its ``ProfileLink`` the dossier's page. A blind
  exercise or a confidential gate (rulings 42, 43) sends the Dossier ID as
  the key and the name redacted.
- **Relationships**: each pair, tagged with its evaluator's source
  (``PairContextTag1.Apply-Desk-Link``), never holding a comma.
- **Settings**: the gate's description, the exercise's help contact and
  timezone, the gate's window, the ``applydesk`` tag, and one instrument
  holding the gate's response fields (``stages.fields_of``: a sample gate
  listing none reads one per result, as Process shows it). Never observers, release,
  branching, rules or layouts.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from zoneinfo import ZoneInfo

from applydesk import sample_data, stages

PROTOCOL = "cordware.csv-handoff"
SOURCE_APP = "applydesk"
#: The relationship tag's friendly label (author, 2026-11-16), as the
#: Utilities proof of concept sends it.
PAIR_LABEL = "Apply-Desk-Link"
#: Every Apply Desk session's tag (author, 2026-11-16).
TAG = "applydesk"
#: What a confidential reviewee is called (23F, ruling 43).
REDACTED = "Name redacted"
#: The files, in the order the card lists them.
KINDS = ("reviewers", "reviewees", "relationships", "settings")
#: Review Robin's ``data_type`` per Apply Desk field type.
_DATA_TYPES = {"integer": "Integer", "decimal": "Decimal", "list": "List", "string": "String"}


@dataclass(frozen=True)
class Bundle:
    """A gate's four files, CSV text by kind, and its session's suggested
    name and code (ruling 56)."""

    name: str
    code: str
    files: dict[str, str]
    #: How many response fields its instrument holds (``stages.fields_of``).
    fields: int = 0
    #: The submitted application behind each dossier entered, public IDs
    #: both, for the send's note of versions (segment AD3); not sent, nor
    #: part of what *Changed since sent* compares.
    applications: dict[str, str] = field(default_factory=dict[str, str])

    def digest(self) -> str:
        """What *Changed since sent* compares: the files and the names."""
        body = json.dumps([self.name, self.code, self.files], sort_keys=True)
        return hashlib.sha256(body.encode()).hexdigest()[:16]

    def rows(self, kind: str) -> int:
        """How many rows a file holds, its header aside."""
        return len(list(csv.reader(io.StringIO(self.files[kind])))) - 1

    def envelope(self) -> dict[str, object]:
        """The create's JSON without its per-click ``transfer_id``."""
        return {
            "protocol": PROTOCOL,
            "protocol_version": 1,
            "operation": "reviewrobin.create_draft_session",
            "source_app": SOURCE_APP,
            "session_suggestion": {"name": self.name, "code": self.code},
            "files": dict(self.files),
        }


#: The session settings Apply Desk's linked profile owns, which a re-send
#: may carry (`spec/handoffs.md` §6a; Review Robin's
#: ``linked_apps.SESSION_FIELDS``, copied: no package imports another).
OWNED_SETTINGS = frozenset(
    {
        "session.name",
        "session.code",
        "session.description",
        "session.display_timezone",
        "session.help_contact",
        "session.scheduled_activate_at",
        "session.deadline",
        "session.relationships_enabled",
    }
)


#: The instrument rows Apply Desk's profile owns under the instrument lock
#: (`spec/handoffs.md` §6a; Review Robin's
#: ``linked_instruments.owns_row``): the instrument's name, description and
#: mode, and each response field's definition (Codex on #4444).
OWNED_INSTRUMENT_ROW = re.compile(
    r"^instruments\[1\]\.(name|description|linked_mode)$"
    r"|^instruments\[1\]\.response_fields\[\d+\]\."
    r"(field_key|label|response_type|data_type|min|max|step|list_csv"
    r"|scale|scale_labels|required|help_text|help_text_visible|visible)$"
)


def owned(field: str) -> bool:
    """Whether a settings row is one a re-send may carry (§6a)."""
    return (
        field in OWNED_SETTINGS
        or field.startswith("session_tags[")
        or OWNED_INSTRUMENT_ROW.match(field) is not None
    )


def owned_settings(settings: str) -> str:
    """A settings file cut to the rows a re-send may carry (§6a): the
    session fields the profile owns, the session's tags, and the gate's
    instrument (segment AD6), so a changed field or mode reaches the draft."""
    rows = list(csv.reader(io.StringIO(settings)))
    if not rows:
        return settings
    return _csv(rows[0], [r for r in rows[1:] if r and owned(r[0])])


def named(settings: str, name: str, code: str) -> str:
    """A re-send's settings with the session's name and code as rows (§6a:
    written on an update, not filled only when blank), replacing any the
    file held (segment AD6)."""
    rows = list(csv.reader(io.StringIO(settings)))
    if not rows:
        return settings
    kept = [r for r in rows[1:] if r and r[0] not in ("session.name", "session.code")]
    return _csv(
        rows[0], [["session.name", name, "string"], ["session.code", code, "string"], *kept]
    )


def session_name(exercise: sample_data.Exercise, gate: stages.Gate) -> str:
    """Ruling 56: *exercise name — gate label*, at most 255 characters."""
    return f"{exercise.name} — {gate.label or f'Gate {gate.number}'}"[:255]


def session_code(exercise: sample_data.Exercise, gate: stages.Gate) -> str:
    """Ruling 56: *public ID*``-g``*n*."""
    return f"{exercise.public_id}-g{gate.number}"


def _csv(header: list[str], rows: list[list[str]]) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\r\n")
    writer.writerow(header)
    writer.writerows(rows)
    return buffer.getvalue()


def confidential(exercise: sample_data.Exercise, gate: stages.Gate) -> bool:
    """Whether the gate hides who each candidate is (rulings 42, 43)."""
    return exercise.blind or gate.confidential


def reviewee_key(dossier: stages.Dossier, hidden: bool) -> str:
    """A reviewee's ``RevieweeEmail``: the application ID (a candidate's
    dossier, with none, its own ID), or on a confidential gate the Dossier
    ID (ruling 43)."""
    return dossier.public_id if hidden else dossier.key


def reviewers_csv(pairs: tuple[stages.Pair, ...]) -> str:
    """Each paired evaluator once, in the pairs' order; no tags (a linked
    session assigns by its relationships)."""
    seen: dict[str, str] = {}
    for p in pairs:
        if p.email and p.email.casefold() not in seen:
            seen[p.email.casefold()] = p.name
    by_email = {p.email.casefold(): p.email for p in pairs if p.email}
    return _csv(
        ["ReviewerName", "ReviewerEmail"],
        [[name, by_email[key]] for key, name in seen.items()],
    )


def reviewees_csv(
    rows: tuple[stages.Assignment, ...],
    hidden: bool,
    profile_link: Callable[[stages.Dossier], str],
) -> str:
    """Each dossier entered at the gate, its page as ``ProfileLink``."""
    return _csv(
        ["RevieweeName", "RevieweeEmail", "ProfileLink"],
        [
            [
                REDACTED if hidden else a.dossier.name,
                reviewee_key(a.dossier, hidden),
                profile_link(a.dossier),
            ]
            for a in rows
        ],
    )


def relationships_csv(pairs: tuple[stages.Pair, ...], hidden: bool) -> str:
    """Each pair, tagged with its evaluator's source; a tag holds no
    comma (`spec/csv_contracts.md` §1, *Tag commas*)."""
    return _csv(
        ["ReviewerEmail", "RevieweeEmail", f"PairContextTag1.{PAIR_LABEL}"],
        [
            [p.email, reviewee_key(p.of.dossier, hidden), p.source.replace(",", "")]
            for p in pairs
            if p.email
        ],
    )


def _when(at: datetime, zone: str) -> str:
    """An ISO date-time with its offset, in the exercise's timezone."""
    return (at if at.tzinfo else at.replace(tzinfo=ZoneInfo(zone))).isoformat()


def settings_csv(exercise: sample_data.Exercise, gate: stages.Gate) -> str:
    """The session's settings and the gate's instrument, in Review
    Robin's Settings CSV (`spec/csv_contracts.md` §3.3)."""
    zone = sample_data.timezone(exercise)
    rows = [
        ["session.description", gate.description, "string"],
        ["session.help_contact", sample_data.help_contact(exercise), "string"],
        ["session.display_timezone", zone, "string"],
    ]
    plan = stages.plan_of(exercise.public_id)
    stage = next((s for s in plan.stages if gate in s.columns), None)
    when = stages.window(stage, gate) if stage else None
    if when is not None and when.valid:
        rows += [
            ["session.scheduled_activate_at", _when(when.start, zone), "datetime"],
            ["session.deadline", _when(when.end, zone), "datetime"],
        ]
    rows += [
        ["session_tags[1].tag", TAG, "string"],
        ["instruments[1].name", gate.label or f"Gate {gate.number}", "string"],
        ["instruments[1].description", gate.description, "string"],
    ]
    # Its type, both ways (segment 23G): a gate switched back to the
    # default sends ``locked``, since a re-send leaves the mode as it is
    # when the row is absent (Codex on #4221).
    mode = "custom" if gate.via == stages.CUSTOM else "locked"
    rows.append(["instruments[1].linked_mode", mode, "enum"])
    for m, f in enumerate(stages.fields_of(gate), start=1):
        at = f"instruments[1].response_fields[{m}]"
        rows += [
            [f"{at}.field_key", f.key, "string"],
            [f"{at}.label", f.label, "string"],
            [f"{at}.response_type", f.field.type, "string"],
            [f"{at}.data_type", _DATA_TYPES.get(f.field.type, "String"), "string"],
            [f"{at}.visible", "true", "boolean"],
            [f"{at}.required", "true" if f.required else "false", "boolean"],
            [f"{at}.help_text", f.help, "string"],
            [f"{at}.help_text_visible", "true", "boolean"],
        ]
        if f.field.type == "list":
            rows.append([f"{at}.list_csv", f.field.options, "string"])
        else:
            rows += [
                [f"{at}.{k}", v, "decimal"]
                for k, v in (("min", f.field.min), ("max", f.field.max), ("step", f.field.step))
                if v
            ]
        if f.field.scale:
            # Review Robin's scale (segment 20P Item 1): the flag and its
            # labels; it decides snap or slide from the bounds (AD2S).
            rows.append([f"{at}.scale", "true", "boolean"])
            if f.field.scale_labels:
                rows.append([f"{at}.scale_labels", f.field.scale_labels, "string"])
    return _csv(["field", "value", "data_type"], rows)


def bundle(
    exercise: sample_data.Exercise,
    gate: stages.Gate,
    profile_link: Callable[[stages.Dossier], str],
) -> Bundle:
    """The gate's bundle as its pairs and card stand in the sample."""
    rows, _ = stages.assignments(exercise.public_id, gate)
    pairs = stages.pairs_of(rows)
    hidden = confidential(exercise, gate)
    return Bundle(
        name=session_name(exercise, gate),
        code=session_code(exercise, gate),
        files={
            "reviewers": reviewers_csv(pairs),
            "reviewees": reviewees_csv(rows, hidden, profile_link),
            "relationships": relationships_csv(pairs, hidden),
            "settings": settings_csv(exercise, gate),
        },
        fields=len(stages.fields_of(gate)),
        applications={
            a.dossier.public_id: app.public_id
            for a in rows
            if (app := a.dossier.answered) is not None and app.state == "Submitted"
        },
    )
