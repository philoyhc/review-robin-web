"""A *Create dossiers* CSV upload (segment AD4G rung 5): its rows matched to
the exercise's live entries by address and *Title*, its columns filling the
dossier fields by label (`dossier_fields`), read whole before anything is
written.

- **Upsert**: a matched entry's fields take the row's values; an unmatched
  row adds an entry; nothing is removed.
- **Replace**: as *Upsert*, and each live entry no row matches is removed,
  as by hand (`candidates.remove`, ruling 83).

A file with any bad row is refused whole, nothing changed (author,
2026-12-01): with *Replace* removing what the file lacks, a file read in
part would remove entries its bad rows meant to keep. `preview` reads the
file and says what each mode would do, writing nothing; `apply` does it.

A row without a title is *Dossier n*, ``n`` its place among that person's
rows in the file, so the same file uploaded again matches the same
entries. A column a field's label names (any case, trimmed) fills that
field: a blank cell clears it, a column absent leaves a matched entry's
value as it was, and a *Required* field's column absent refuses the file.
Unknown columns are ignored, and said back. A List cell holds its options
separated by commas.
"""

from __future__ import annotations

import csv
import io
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Literal

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from applydesk import audit, candidates, directory_check, dossier_fields, dossiers, people
from applydesk.models import Candidate, Exercise, Person
from applydesk.submissions import Value

Mode = Literal["upsert", "replace"]
MODES: tuple[Mode, ...] = ("upsert", "replace")
_OWN = ("email", "name", "title")


class BadRows(candidates.Refused):
    """A file refused whole for its bad rows, each listed back."""

    def __init__(self, rows: tuple[str, ...], ignored: tuple[str, ...] = (), read: int = 0) -> None:
        n = len(rows)
        super().__init__(
            f"Nothing saved: {n} {'row does' if n == 1 else 'rows do'} not read. "
            "Fix the file and upload it again."
        )
        self.rows = rows
        #: The columns not read, and the rows read well, for the preview.
        self.ignored = ignored
        self.read = read


@dataclass(frozen=True)
class _Row:
    n: int
    address: str
    key: str
    name: str
    title: str
    #: Each field with a column, by key: its value, "" for a blank cell.
    values: dict[str, Value]
    #: Whom it names: ``p<person id>`` on record, else ``a<address>``.
    who: str = ""


@dataclass(frozen=True)
class _Read:
    rows: tuple[_Row, ...]
    bad: tuple[str, ...]
    ignored: tuple[str, ...]
    #: Row index → the live entry it matches.
    matched: dict[int, Candidate]
    #: Row index → the matched entry's fields after the row.
    merged: dict[int, dict[str, Value]]
    #: Live entries no row matches: what *Replace* removes.
    stale: tuple[Candidate, ...]

    @property
    def adds(self) -> int:
        return len(self.rows) - len(self.matched)

    @property
    def changes(self) -> int:
        return sum(
            1 for i, entry in self.matched.items() if self.merged[i] != dict(entry.fields or {})
        )


@dataclass(frozen=True)
class Preview:
    """What an upload would do, by mode, before anything is written."""

    rows: int
    bad: tuple[str, ...]
    ignored: tuple[str, ...]
    adds: int = 0
    changes: int = 0
    removes: int = 0


@dataclass(frozen=True)
class Done:
    """What an upload did."""

    added: int
    changed: int
    unchanged: int
    removed: int
    ignored: tuple[str, ...] = ()
    directory: directory_check.Counts = field(default_factory=directory_check.Counts)
    unchecked_reason: str = ""


def _value(f: dossier_fields.Field, cell: str) -> Value:
    if f.type != "list" or not cell:
        return cell
    parts = [p.strip() for p in cell.split(",") if p.strip()]
    return parts[0] if f.exclusive and len(parts) == 1 else parts


def _read(
    session: Session,
    exercise: Exercise,
    text: str,
    resolved: Callable[[str], int | None] = lambda _key: None,
) -> _Read:
    """The file read against the exercise's live entries; ``resolved``
    gives the person the directory names for an address's match key, if it
    names one on record (Codex on #4337), before any stored address."""
    # Strict, so a quote left open is a bad row, not the rows after it read
    # into one cell (Codex on #4337).
    reader = csv.reader(io.StringIO(text.lstrip("﻿")), strict=True)
    try:
        header = next(reader, None)
    except csv.Error as error:
        raise candidates.Refused("The file could not be read as a CSV.") from error
    if header is None:
        raise candidates.Refused("The file is empty.")
    names = [h.strip().casefold() for h in header]
    if "email" not in names:
        raise candidates.Refused("The file has no Email column.")
    at_email = names.index("email")
    at_name = names.index("name") if "name" in names else None
    at_title = names.index("title") if "title" in names else None
    fields = dossier_fields.listing(session, exercise)
    by_label = {f.label.casefold(): f for f in fields}
    columns: dict[str, int] = {}
    ignored: list[str] = []
    for i, name in enumerate(names):
        f = by_label.get(name)
        if f is not None:
            if f.key in columns:
                raise candidates.Refused(f"The file has the {f.label} column twice.")
            columns[f.key] = i
        elif name not in _OWN and name:
            ignored.append(header[i].strip())
    bad = [
        f"The file has no {f.label} column, and it is required."
        for f in fields
        if f.required and f.key not in columns
    ]
    rows: list[_Row] = []
    seen: dict[str, int] = {}
    titles: set[tuple[str, str]] = set()
    found: dict[str, str] = {}

    def who(key: str) -> str:
        """Whom an address names: the person on record by their address or
        their sign-in name, so a file naming someone by an alias matches the
        entries they hold (cold read), else the address itself."""
        if key not in found and (named := resolved(key)) is not None:
            found[key] = f"p{named}"
        if key not in found:
            person = session.scalar(
                select(Person.id)
                .where(or_(Person.email_key == key, func.lower(Person.upn) == key))
                .order_by(Person.object_id.is_(None), Person.id)
                .limit(1)
            )
            found[key] = f"p{person}" if person is not None else f"a{key}"
        return found[key]

    n = 1
    while True:
        n += 1
        try:
            row = next(reader)
        except StopIteration:
            break
        except csv.Error:
            bad.append(f"Row {n} could not be read; the rows after it were not read.")
            break
        if not any(cell.strip() for cell in row):
            continue
        if n - 1 > candidates.MAX_ROWS:
            bad.append(f"The file has more than {candidates.MAX_ROWS} rows.")
            break

        def cell(at: int | None, row: list[str] = row) -> str:
            return row[at].strip() if at is not None and at < len(row) else ""

        address = cell(at_email)
        if len(address) > candidates.MAX_EMAIL or not candidates.is_address(address):
            shown = address if len(address) <= 60 else address[:57] + "…"
            bad.append(f"Row {n}: “{shown}” is not an email address.")
            continue
        key = people.email_key(address) or ""
        person = who(key)
        seen[person] = seen.get(person, 0) + 1
        # Stripped after the cut, as `candidates.add` stores it, so the same
        # file matches again (cold read).
        title = cell(at_title)[: candidates.MAX_TITLE].strip() or f"Dossier {seen[person]}"
        if (person, title.casefold()) in titles:
            bad.append(f"Row {n}: {address}, {title}, is in the file twice.")
            continue
        titles.add((person, title.casefold()))
        values: dict[str, Value] = {}
        wrong = False
        for f in fields:
            if f.key not in columns:
                continue
            value = _value(f, cell(columns[f.key]))
            said = dossier_fields.check(f, value)
            if said:
                bad.append(f"Row {n}, {f.label}: {said}")
                wrong = True
            values[f.key] = value
        if not wrong:
            rows.append(_Row(n, address, key, cell(at_name), title, values, person))
    live = session.scalars(
        select(Candidate)
        .where(Candidate.exercise_id == exercise.id, Candidate.removed_at.is_(None))
        .order_by(Candidate.id)
    )
    # Every live entry under its key, two of one title kept apart, so each
    # the file lacks is one Replace removes (Codex on #4337).
    entries: dict[tuple[str, str], list[Candidate]] = {}
    for entry in live:
        entries.setdefault((f"p{entry.person_id}", entry.title.casefold()), []).append(entry)
    matched: dict[int, Candidate] = {}
    merged: dict[int, dict[str, Value]] = {}
    for i, r in enumerate(rows):
        held = entries.get((r.who, r.title.casefold()))
        if not held:
            continue
        entry = held.pop(0)
        matched[i] = entry
        after = dict(entry.fields or {})
        for k, v in r.values.items():
            if v in ("", []):
                after.pop(k, None)
            else:
                after[k] = v
        merged[i] = after
    stale = tuple(sorted((e for held in entries.values() for e in held), key=lambda e: e.id))
    return _Read(tuple(rows), tuple(bad), tuple(ignored), matched, merged, stale)


def preview(
    session: Session,
    public_id: str,
    text: str,
    actor: Person | None = None,
    *,
    lookup: directory_check.Lookup | None = None,
    tenant_id: str = "",
) -> Preview:
    """What the file would do as *Upsert* (adds, changes) and *Replace*
    (removes too), or its bad rows; writes nothing. The upload itself is run
    as *Replace* in a savepoint and rolled back, so the counts are its own,
    the directory's binding included (Codex on #4337); *Upsert* adds and
    changes the same, and removes nothing."""
    # Every check the upload's own, its bad rows included, read with the
    # directory's people as it reads them (Codex on #4337).
    trial = session.begin_nested()
    try:
        done = apply(session, public_id, text, "replace", actor, lookup=lookup, tenant_id=tenant_id)
    except BadRows as why:
        return Preview(why.read, why.rows, why.ignored)
    finally:
        trial.rollback()
    rows = done.added + done.changed + done.unchanged
    return Preview(rows, (), done.ignored, done.added, done.changed, done.removed)


def apply(
    session: Session,
    public_id: str,
    text: str,
    mode: Mode,
    actor: Person | None,
    *,
    lookup: directory_check.Lookup | None = None,
    tenant_id: str = "",
) -> Done:
    """The upload as ``mode``; `BadRows` if any row is bad, nothing
    written. An unmatched row's address the directory resolved is its
    account's person (segment AD2Y); the rest are on record or pending.
    Flushes; the caller commits."""
    if mode not in MODES:
        raise candidates.Refused("Choose Upsert or Replace.")
    # Locked before the file is matched, so a hand add or another upload
    # landing meanwhile is not missed (cold read).
    exercise = candidates.exercise_row(session, public_id, lock=True)
    # The directory's people first, so a row naming one matches the entries
    # they hold whatever address is on record (Codex on #4337); a refusal
    # below rolls the binding back with the rest.
    lookup = lookup or directory_check.Lookup()
    bound = directory_check.bind(session, lookup, tenant_id, actor)
    got = _read(session, exercise, text, lambda key: bound[key].id if key in bound else None)
    if got.bad:
        raise BadRows(got.bad, got.ignored, len(got.rows))
    added = changed = 0
    for i, r in enumerate(got.rows):
        entry = got.matched.get(i)
        if entry is not None:
            if got.merged[i] != dict(entry.fields or {}):
                entry.fields = got.merged[i] or None
                changed += 1
            continue
        # The person the reader named, by the directory or on record by
        # address or sign-in name, so the next upload matches the entry this
        # one adds (Codex on #4337); else a pending one.
        named = session.get(Person, int(r.who[1:])) if r.who.startswith("p") else None
        person = named or people.pending(session, r.address, actor)
        if r.name and not person.display_name and person.object_id is None:
            person.display_name = r.name[:200]  # a pending person's name, from the file
        kept = {k: v for k, v in r.values.items() if v not in ("", [])}
        candidates.add(
            session, public_id, person, "csv", actor, mint=False, title=r.title, fields=kept
        )
        added += 1
    removed = 0
    if mode == "replace":
        for entry in got.stale:
            removed += candidates.remove(session, public_id, entry.id, actor)
    session.flush()
    if added:  # once for the file (ruling 81), not per row
        dossiers.sync_candidates(session, exercise, actor)
    unchanged = len(got.matched) - changed
    audit.write_event(
        session,
        event_type="candidate.imported",
        actor=actor,
        exercise=exercise,
        payload=audit.counts(
            added=added,
            changed=changed,
            already=unchanged,
            removed=removed,
            bad=0,
            **lookup.counts.as_dict(),
        ),
        context={"mode": mode}
        | ({"directory_unchecked": lookup.unchecked_reason} if lookup.unchecked_reason else {}),
    )
    return Done(
        added, changed, unchanged, removed, got.ignored, lookup.counts, lookup.unchecked_reason
    )
