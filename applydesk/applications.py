"""An exercise's applications (segment AD2J; AD-38), kept in the
`application` table: each one's applicant a person (ruling 73), its state
`draft`, `submitted` or `withdrawn`, and the time of each move.

Applicants submit from AD4. Until then the only applications are the
samples', which the localhost seed records (ruling 74)."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from sqlalchemy import Select, select
from sqlalchemy.orm import Session, aliased

from applydesk import audit, db, form_store, people, sample_data
from applydesk.form_store import Form
from applydesk.models import Application, Dossier, Exercise, FormVersion, Person

#: A sample's state, as `sample_data` words it, and the stored one.
_STATES = {"Draft": "draft", "Submitted": "submitted", "Withdrawn": "withdrawn"}
_SAID = {stored: said for said, stored in _STATES.items()}


def day(when: datetime, zone: str) -> str:
    """A stored time as the pages show an application's day (``3 Sep
    2026``), in ``zone``, the exercise's own; the samples' noon UTC keeps
    its day there."""
    return f"{when.astimezone(ZoneInfo(zone)):%d %b %Y}".lstrip("0")


def from_row(
    row: Application,
    person: Person,
    exercise_id: str,
    zone: str | None,
    dossier_id: str | None,
    for_dossier: str | None,
) -> sample_data.Application:
    """A stored application in the shape the pages read: ``dossier_id`` the
    dossier it made, ``for_dossier`` the live one it is for (segment AD4F)."""
    started = row.started_at.replace(tzinfo=row.started_at.tzinfo or UTC)
    submitted = (
        row.submitted_at.replace(tzinfo=row.submitted_at.tzinfo or UTC)
        if row.submitted_at is not None
        else None
    )
    withdrawn = (
        row.withdrawn_at.replace(tzinfo=row.withdrawn_at.tzinfo or UTC)
        if row.withdrawn_at is not None
        else None
    )
    return sample_data.Application(
        public_id=row.public_id,
        exercise_id=exercise_id,
        applicant=row.name,
        email=person.email or "",
        title=row.title,
        state=_SAID[row.state],
        submitted=day(submitted or started, zone or sample_data.DEFAULT_TIMEZONE),
        # A draft has none to show (ruling 32); one returned to draft keeps
        # its row for its next submit (segment AD4D rung 5).
        dossier_id=(dossier_id or "") if row.state != "draft" else "",
        for_dossier=(for_dossier or "") if row.dossier_id is not None else None,
        started_at=started,
        submitted_at=submitted,
        withdrawn_at=withdrawn,
        answers=row.answers,
    )


def _read(
    query: Select[Application, Person, str, str | None, str, str],
) -> tuple[sample_data.Application, ...]:
    session = db.new_session()
    try:
        return tuple(
            from_row(row, person, exercise_id, zone, dossier_id, for_dossier)
            for row, person, exercise_id, zone, dossier_id, for_dossier in session.execute(query)
        )
    finally:
        session.close()


def _query() -> Select[Application, Person, str, str | None, str, str]:
    linked = aliased(Dossier)
    return (
        select(
            Application,
            Person,
            Exercise.public_id,
            Exercise.timezone,
            Dossier.public_id,
            linked.public_id,
        )
        .join(Person, Person.id == Application.person_id)
        .outerjoin(Dossier, Dossier.application_id == Application.id)
        .outerjoin(linked, (linked.id == Application.dossier_id) & linked.retired_at.is_(None))
        .join(Exercise, Exercise.id == Application.exercise_id)
        .order_by(Application.id)
    )


def of(exercise_id: str) -> tuple[sample_data.Application, ...]:
    """The exercise's applications, in the order they came in, read in a
    session of their own (the readers in `sample_data`, which no route hands
    a session); none for an exercise not on record."""
    return _read(_query().where(Exercise.public_id == exercise_id))


def in_session(session: Session, exercise_id: int) -> tuple[sample_data.Application, ...]:
    """The exercise's applications, in the order they came in, read in
    ``session``: for a write that reads what it has not yet committed
    (segment AD2P's reconcile)."""
    return tuple(
        from_row(row, person, public_id, zone, dossier_id, for_dossier)
        for row, person, public_id, zone, dossier_id, for_dossier in session.execute(
            _query().where(Application.exercise_id == exercise_id)
        )
    )


def by_dossier(
    apps: Iterable[sample_data.Application],
) -> dict[str, sample_data.Application]:
    """Each Create dossiers dossier's application (segment AD4F), by Dossier
    ID: its draft or submitted one, of which it has at most one, else its
    last withdrawn. ``apps`` are in the order they came in."""
    out: dict[str, sample_data.Application] = {}
    for app in apps:
        if app.for_dossier and (
            app.state != "Withdrawn"
            or app.for_dossier not in out
            or out[app.for_dossier].state == "Withdrawn"
        ):
            out[app.for_dossier] = app
    return out


def with_ids(public_ids: Iterable[str]) -> tuple[sample_data.Application, ...]:
    """The applications with these public IDs, wherever they are."""
    return _read(_query().where(Application.public_id.in_(list(public_ids))))


def sample_day(text: str) -> datetime:
    """A sample's day (``"3 Sep 2026"``) as a time: noon UTC, which keeps
    its date in every zone from UTC-11 to UTC+11."""
    day = datetime.strptime(text, "%d %b %Y")
    return day.replace(hour=12, tzinfo=UTC)


def record_samples(
    session: Session,
    exercise: Exercise,
    samples: tuple[sample_data.Application, ...],
    actor: Person | None,
) -> int:
    """Record `samples` on `exercise` (the seed), in their order; one
    already on record is left alone. Each applicant is the pending person
    of their address, as Create dossiers' CSV makes them. Returns how many were
    added, and audits them as one event when any were."""
    known = set(
        session.scalars(select(Application.public_id).where(Application.exercise_id == exercise.id))
    )
    new = [sample for sample in samples if sample.public_id not in known]
    # Each answers the form as last published, if it was (segment AD4B).
    version = form_store.current_version(session, exercise)
    applicants = people.pending_many(session, (sample.email for sample in new), actor)
    added = 0
    for sample in new:
        state = _STATES[sample.state]
        when = sample_day(sample.submitted)
        session.add(
            Application(
                public_id=sample.public_id,
                exercise_id=exercise.id,
                person_id=applicants[people.email_key(sample.email) or ""].id,
                name=sample.applicant,
                title=sample.title,
                state=state,
                started_at=when,
                submitted_at=None if state == "draft" else when,
                withdrawn_at=when if state == "withdrawn" else None,
                form_revision=None if state == "draft" else exercise.form_revision,
                form_version_id=version.id if version else None,
            )
        )
        added += 1
    if added:
        session.flush()
        audit.write_event(
            session,
            event_type="application.seeded",
            actor=actor,
            exercise=exercise,
            payload=audit.counts(added=added),
        )
    return added


def answered_form(public_id: str) -> Form | None:
    """The form an application answers, as it was published (segment
    AD4B): its version's, else None (an application from before versions,
    or a sample's), which reads the live form."""
    session = db.new_session()
    try:
        version = session.scalar(
            select(FormVersion)
            .join(Application, Application.form_version_id == FormVersion.id)
            .where(Application.public_id == public_id)
        )
        return form_store.as_form(version) if version is not None else None
    finally:
        session.close()
