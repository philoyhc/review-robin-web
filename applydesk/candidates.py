"""An exercise's *Create dossiers* entries (`candidates` in code; rulings 77, 83;
segments AD2C rung 9, AD2K): entries kept by hand, added through the people
search (ruling 75) or a CSV upload, removed in the list. A Form after it
invites from these dossiers (ruling 84); where the item is the first, each
entry's dossier is minted once the exercise is published (rulings 81, 83,
`dossiers`).

Each entry is one dossier, so a person may hold several, as many as are
added (author, 2026-11-27: *Max dossiers per person* is the Form's alone);
an entry added without a title is *Dossier n*, numbered after the ones the
person holds. Removing an
entry sets ``removed_at``; adding the person again is a new entry, never
the old one back (ruling 83). A CSV upload is `dossier_upload`'s (segment
AD4G): *Upsert* or *Replace*, matched by address and title, refused whole
for a bad row. `read_csv` is the Form's invitees' reader, which saves its
good rows and lists the rest back. A row's address the directory resolves
is its account's person (`directory_check`, segment AD2Y); any other is
matched to a person on record, else stored as a pending person
(``people.pending``). Each add and removal is audited, and each upload with
its directory counts.
"""

from __future__ import annotations

import csv
import io
import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from applydesk import audit, directory_check, dossiers, people, standing
from applydesk.models import Candidate, Exercise, Person, Stage

#: How a candidate came: picked in the search, or a CSV row.
VIA = ("search", "csv")
#: The most rows one CSV adds.
MAX_ROWS = 2000
#: The most dossiers one person may hold in an exercise (segment AD2K).
MAX_PER_PERSON = 20
#: The longest title an entry holds (``Candidate.title``).
MAX_TITLE = 300
#: The longest address a person row holds (``Person.email``, ``String(320)``):
#: a longer one is a bad row, not a failed insert (Codex on #4161).
MAX_EMAIL = 320
_EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")


class Refused(Exception):
    """A change that cannot be made, said to the operator."""


@dataclass(frozen=True)
class Listed:
    """One entry as the list shows it."""

    id: int
    person_id: int
    name: str
    email: str
    via: str
    added_at: datetime
    title: str = ""
    #: Bound to a directory account (author, 2026-11-27: shown as a pill, as
    #: Panels shows a verified address).
    verified: bool = False


@dataclass(frozen=True)
class Imported:
    """What a CSV did: how many it added, how many were listed already as
    often as the exercise allows, and each row it could not read, as said
    back to the operator."""

    added: int
    already: int
    bad: tuple[str, ...]
    #: What the directory said of the file's addresses (segment AD2Y).
    directory: directory_check.Counts = directory_check.Counts()
    unchecked_reason: str = ""


def _exercise(session: Session, public_id: str, *, lock: bool = False) -> Exercise:
    query = select(Exercise).where(Exercise.public_id == public_id, Exercise.deleted_at.is_(None))
    # Locked while an add counts a person's entries, so two adds at once
    # cannot both pass the per-person limit: the row lock on Postgres, and a
    # no-op write on SQLite, which has no row locks but serializes writers
    # (as `panels_store.lock`, cold read).
    # Read afresh under it, as `panels_store._exercise`: a copy the session
    # holds may predate a close.
    found = session.scalar(
        query.with_for_update().execution_options(populate_existing=True) if lock else query
    )
    if found is not None and lock:
        session.execute(
            update(Exercise)
            .where(Exercise.id == found.id)
            .values(dossiers_per_person=Exercise.dossiers_per_person)
            .execution_options(synchronize_session=False)
        )
    if found is None:
        raise Refused("That exercise is no longer on record.")
    if (no := standing.read_only(found)) is not None:
        raise Refused(no.message)
    return found


def listing(session: Session, public_id: str) -> tuple[Listed, ...]:
    """The exercise's current entries, in the order they were added."""
    exercise = session.scalar(select(Exercise).where(Exercise.public_id == public_id))
    if exercise is None:
        return ()
    rows = session.execute(
        select(Candidate, Person)
        .join(Person, Person.id == Candidate.person_id)
        .where(Candidate.exercise_id == exercise.id, Candidate.removed_at.is_(None))
        .order_by(Candidate.added_at, Candidate.id)
    )
    return tuple(
        Listed(
            c.id,
            p.id,
            p.display_name or "",
            p.email or "",
            c.via,
            c.added_at,
            c.title,
            verified=p.object_id is not None,
        )
        for c, p in rows
    )


def held(session: Session, exercise: Exercise, person_id: int) -> int:
    """How many live entries ``person_id`` holds in ``exercise``."""
    return (
        session.scalar(
            select(func.count())
            .select_from(Candidate)
            .where(
                Candidate.exercise_id == exercise.id,
                Candidate.person_id == person_id,
                Candidate.removed_at.is_(None),
            )
        )
        or 0
    )


def full(session: Session, public_id: str) -> frozenset[int]:
    """The people the search leaves out: none, since anyone may be given
    more dossiers (author, 2026-11-27)."""
    return frozenset()


def set_per_person(session: Session, public_id: str, most: int, actor: Person | None) -> bool:
    """Set the Form's *Max dossiers per person* (segment AD2K), saved with
    Process. Create dossiers' entries do not count against it (author,
    2026-11-27: Create dossiers has no most per person; Codex on #4265), so
    entries kept from an earlier timeline never refuse it. Refused while
    the Form's stage is published as stored, so called before the save's
    timeline is written, as `exercises.set_eligibility` refuses (FA2). True
    if it changed. Flushes."""
    if not 1 <= most <= MAX_PER_PERSON:
        raise Refused(f"Dossiers per person is a whole number from 1 to {MAX_PER_PERSON}.")
    exercise = _exercise(session, public_id, lock=True)
    was = exercise.dossiers_per_person
    if most == was:
        return False
    published = session.scalar(
        select(Stage.id).where(
            Stage.exercise_id == exercise.id,
            Stage.kind == "form",
            Stage.status == "published",
            Stage.retired_at.is_(None),
        )
    )
    if published is not None:
        raise Refused(
            "The Form is published: Max dossiers per person stays as it is until its stage"
            " is reverted to draft and saved."
        )
    exercise.dossiers_per_person = most
    session.flush()
    audit.write_event(
        session,
        event_type="exercise.dossiers_per_person_set",
        actor=actor,
        exercise=exercise,
        payload=audit.changes({"dossiers_per_person": [was, most]}),
    )
    return True


def per_person(session: Session, public_id: str) -> int:
    """How many dossiers one person may hold in the exercise (1 if it is
    not on record)."""
    found = session.scalar(
        select(Exercise.dossiers_per_person).where(Exercise.public_id == public_id)
    )
    return found or 1


def already(session: Session, public_id: str) -> str:
    """What an add past the limit says."""
    most = _exercise(session, public_id).dossiers_per_person
    return "Already listed." if most == 1 else f"Already listed {most} times, the most allowed."


def add(
    session: Session,
    public_id: str,
    person: Person,
    via: str,
    actor: Person | None,
    *,
    mint: bool = True,
    title: str = "",
    fields: dict[str, Any] | None = None,
) -> bool:
    """Add an entry for ``person``, titled *Dossier n* after the ones they
    hold when no title is given; True. Flushes. With ``mint``, its dossier
    is given where Create dossiers is the first item (rulings 81, 83); a
    CSV mints once, after its rows."""
    if via not in VIA:
        raise ValueError(via)
    exercise = _exercise(session, public_id, lock=True)
    title = title.strip() or f"Dossier {held(session, exercise, person.id) + 1}"
    row = Candidate(
        exercise_id=exercise.id,
        person_id=person.id,
        via=via,
        title=title[:MAX_TITLE],
        fields=fields or None,
        added_by_id=_id(actor),
        added_at=datetime.now(UTC),
    )
    session.add(row)
    session.flush()
    audit.write_event(
        session,
        event_type="candidate.added",
        actor=actor,
        exercise=exercise,
        refs={"person_id": person.id, "candidate_id": row.id},
        context={"via": via},
    )
    if mint:
        dossiers.sync_candidates(session, exercise, actor)  # ruling 81: on each add
    return True


def add_many(
    session: Session,
    public_id: str,
    person: Person,
    via: str,
    actor: Person | None,
    count: int,
) -> int:
    """Add ``count`` entries for ``person`` (author, 2026-11-27: Create
    dossiers' *Dossiers per person* beside Add), each *Dossier n* after the
    ones they hold, minting once after the last; how many were added."""
    if not 1 <= count <= MAX_PER_PERSON:
        raise Refused(f"Dossiers per person is a whole number from 1 to {MAX_PER_PERSON}.")
    for i in range(count):
        add(session, public_id, person, via, actor, mint=i == count - 1)
    return count


def remove(session: Session, public_id: str, entry_id: int, actor: Person | None) -> bool:
    """Take one entry off the list, retiring its dossier; False if it was
    not on it. Flushes."""
    exercise = _exercise(session, public_id, lock=True)
    row = session.scalar(
        select(Candidate).where(
            Candidate.exercise_id == exercise.id,
            Candidate.id == entry_id,
            Candidate.removed_at.is_(None),
        )
    )
    if row is None:
        return False
    row.removed_at = datetime.now(UTC)
    session.flush()
    audit.write_event(
        session,
        event_type="candidate.removed",
        actor=actor,
        exercise=exercise,
        refs={"person_id": row.person_id, "candidate_id": row.id},
    )
    dossiers.retire_for(session, exercise, row, actor)
    return True


def _id(person: Person | None) -> int | None:
    return person.id if person is not None else None


def is_address(text: str) -> bool:
    """Whether ``text`` reads as an email address (`dossier_upload`)."""
    return _EMAIL.fullmatch(text) is not None


def on_record(session: Session, address: str) -> Person | None:
    """The person on record with this address (`dossier_upload`)."""
    return _on_record(session, address)


def _on_record(session: Session, address: str) -> Person | None:
    """The person on record with this address: a bound one by its address
    snapshot, else a pending one."""
    key = people.email_key(address)
    if key is None:
        return None
    return session.scalar(
        select(Person)
        .where(Person.email_key == key)
        .order_by(Person.object_id.is_(None), Person.id)
    )


def exercise_row(session: Session, public_id: str, *, lock: bool = False) -> Exercise:
    """The live, unarchived exercise a list belongs to, else Refused: for
    the Form's invitees too (segment AD2I); with ``lock``, held as an add
    holds it (`dossier_upload`)."""
    return _exercise(session, public_id, lock=lock)


def read_csv(
    session: Session,
    public_id: str,
    text: str,
    actor: Person | None,
    *,
    most: int,
    add: Callable[[Person, str], bool],
    lookup: directory_check.Lookup | None = None,
    tenant_id: str = "",
    event_type: str = "",
) -> Imported:
    """A people CSV read and added row by row through ``add(person,
    title)``: an *Email* column and, if given, *Name* and *Title* ones (any
    case, any order); a person at most ``most`` times; each bad row listed
    back by number. A Form's invitees' (segment AD2I); Create dossiers'
    upload is `dossier_upload`'s (segment AD4G). An address ``lookup``
    resolved is bound to its account's person first
    (`directory_check.bind`, segment AD2Y), and ``event_type`` records the
    file's counts with the directory's. Flushes."""
    exercise = _exercise(session, public_id, lock=True)  # before any person is bound
    lookup = lookup or directory_check.Lookup()
    bound = directory_check.bind(session, lookup, tenant_id, actor)
    reader = csv.reader(io.StringIO(text.lstrip("\ufeff")))
    try:
        header = next(reader, None)
    except csv.Error as error:  # a field past the parser's limit (Codex on #4161)
        raise Refused("The file could not be read as a CSV.") from error
    if header is None:
        raise Refused("The file is empty.")
    names = [h.strip().casefold() for h in header]
    if "email" not in names:
        raise Refused("The file has no Email column.")
    at_email = names.index("email")
    at_name = names.index("name") if "name" in names else None
    at_title = names.index("title") if "title" in names else None
    bad: list[str] = []
    seen: dict[str, int] = {}
    added = already = 0
    n = 1
    while True:
        n += 1
        try:
            row = next(reader)
        except StopIteration:
            break
        except csv.Error:  # a field past the parser's limit: the rest is not read
            bad.append(f"Row {n} could not be read; the rows after it were not read.")
            break
        if not any(cell.strip() for cell in row):
            continue
        if n - 1 > MAX_ROWS:
            bad.append(f"Rows past {MAX_ROWS} were not read.")
            break
        address = row[at_email].strip() if at_email < len(row) else ""
        name = row[at_name].strip() if at_name is not None and at_name < len(row) else ""
        title = row[at_title].strip() if at_title is not None and at_title < len(row) else ""
        if len(address) > MAX_EMAIL or not _EMAIL.fullmatch(address):
            shown = address if len(address) <= 60 else address[:57] + "…"
            bad.append(f"Row {n}: “{shown}” is not an email address.")
            continue
        key = people.email_key(address) or ""
        if seen.get(key, 0) >= most:
            bad.append(
                f"Row {n}: {address} is in the file twice."
                if most == 1
                else f"Row {n}: {address} is in the file more than {most} times."
            )
            continue
        seen[key] = seen.get(key, 0) + 1
        person = (
            bound.get(key)
            or _on_record(session, address)
            or people.pending(session, address, actor)
        )
        if name and not person.display_name and person.object_id is None:
            person.display_name = name[:200]  # a pending person's name, from the file
        if add(person, title):
            added += 1
        else:
            already += 1
    if event_type:
        audit.write_event(
            session,
            event_type=event_type,
            actor=actor,
            exercise=exercise,
            payload=audit.counts(
                added=added, already=already, bad=len(bad), **lookup.counts.as_dict()
            ),
            context=(
                {"directory_unchecked": lookup.unchecked_reason}
                if lookup.unchecked_reason
                else None
            ),
        )
    return Imported(added, already, tuple(bad), lookup.counts, lookup.unchecked_reason)


def csv_addresses(text: str) -> list[str]:
    """The *Email* column's values, for the directory to look up before
    the file is read (segment AD2Y); none from a file `read_csv` would
    refuse, which then says why."""
    reader = csv.reader(io.StringIO(text.lstrip("\ufeff")))
    try:
        header = next(reader, None)
    except csv.Error:
        return []
    if header is None:
        return []
    names = [h.strip().casefold() for h in header]
    if "email" not in names:
        return []
    at = names.index("email")
    found: list[str] = []
    # Row by row as `read_csv` reads, so the lookup takes exactly the rows
    # it may save: those before an unreadable one (Codex on #4287), and
    # none past `MAX_ROWS` by row number, blank and bad rows counted.
    n = 1
    while True:
        n += 1
        try:
            row = next(reader)
        except (StopIteration, csv.Error):
            break
        if not any(cell.strip() for cell in row):
            continue
        if n - 1 > MAX_ROWS:
            break
        address = row[at].strip() if at < len(row) else ""
        if address and len(address) <= MAX_EMAIL and _EMAIL.fullmatch(address):
            found.append(address)
    return found


def person_ids(session: Session, public_id: str) -> list[int]:
    """The people the exercise's live entries are for: what *Recheck*
    looks at (segment AD2Y)."""
    exercise = session.scalar(select(Exercise.id).where(Exercise.public_id == public_id))
    if exercise is None:
        return []
    return list(
        session.scalars(
            select(Candidate.person_id).where(
                Candidate.exercise_id == exercise, Candidate.removed_at.is_(None)
            )
        )
    )
