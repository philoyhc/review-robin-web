"""The record of a downloaded file (segment AD3 rung 8): who took which of an
exercise's files, and how many rows it held, never what they said."""

from __future__ import annotations

import csv
import io
import zipfile

from sqlalchemy import select

from applydesk import audit, db, people
from applydesk.models import Exercise
from cordware.identity import Identity


def rows_in(body: bytes) -> int:
    """The rows a CSV holds, its header aside; a ZIP's, over its files, as its
    manifest counts them."""
    if body.startswith(b"PK"):
        with zipfile.ZipFile(io.BytesIO(body)) as z:
            files = csv.DictReader(io.StringIO(z.read("manifest.csv").decode("utf-8-sig")))
            return sum(int(f["rows"]) for f in files if f["rows"])
    # Counted by its line ends outside quotes, not read by `csv`, which
    # refuses a field over 131,072 characters (a gate's joined comments).
    rows, within = 0, False
    for line in body.splitlines(keepends=True):
        within ^= line.count(b'"') % 2 == 1
        rows += not within and line.endswith(b"\n")
    return max(rows - 1, 0)


def record(
    exercise_id: str, identity: Identity | None, body: bytes, file: str, **said: str | bool
) -> None:
    """Audit the download as ``exercise.file_downloaded`` in a session of its
    own, committed before the file is sent, so none leaves unrecorded.
    ``said`` is what else tells one file from another: its gate, what a ZIP
    carries, whether applicants are named."""
    session = db.new_session()
    try:
        audit.write_event(
            session,
            event_type="exercise.file_downloaded",
            actor=people.resolve(session, identity) if identity is not None else None,
            exercise=session.scalar(select(Exercise).where(Exercise.public_id == exercise_id)),
            payload=audit.counts(rows=rows_in(body)),
            context={"file": file, **said},
        )
        session.commit()
    finally:
        session.close()
