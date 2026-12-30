"""An application's submitted versions (segment AD3, R3): each submit
keeps a numbered copy of the answers, never changed, and a gate's send
notes which version each dossier entered with. Evaluators read the latest
one, the application's own row, not these copies."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from applydesk import clock
from applydesk.models import (
    Application,
    ApplicationPhoto,
    ApplicationVersion,
    Dossier,
    Exercise,
    FormVersion,
    Gate,
    GateTransfer,
)

if TYPE_CHECKING:  # its readers import this module
    from applydesk.sample_data import Form


def keep(session: Session, application: Application) -> ApplicationVersion:
    """Keep the application as just submitted, in the submit's own
    transaction and under its lock, so two submits never share a number."""
    assert application.submitted_at is not None
    last = session.scalar(
        select(func.max(ApplicationVersion.number)).where(
            ApplicationVersion.application_id == application.id
        )
    )
    pictures = session.execute(
        select(ApplicationPhoto.question_key, ApplicationPhoto.sha256).where(
            ApplicationPhoto.application_id == application.id,
            ApplicationPhoto.deleted_at.is_(None),
        )
    )
    row = ApplicationVersion(
        application_id=application.id,
        number=(last or 0) + 1,
        answers=dict(application.answers or {}),
        pictures={key: sha for key, sha in pictures},
        form_version_id=application.form_version_id,
        submitted_at=application.submitted_at,
    )
    session.add(row)
    session.flush()
    return row


def entered(session: Session, dossiers: Mapping[str, str]) -> dict[str, dict[str, Any]]:
    """A send's note, for ``GateTransfer.versions``: each dossier's
    application and its latest version, given the dossiers' submitted
    applications, public IDs both. One with no version kept is left out."""
    if not dossiers:
        return {}
    latest: dict[str, int] = {}
    # In parts: a gate may take thousands, and a query's binds are limited.
    ids = sorted(set(dossiers.values()))
    for at in range(0, len(ids), 500):
        for public_id, number in session.execute(
            select(Application.public_id, func.max(ApplicationVersion.number))
            .join(ApplicationVersion, ApplicationVersion.application_id == Application.id)
            .where(Application.public_id.in_(ids[at : at + 500]))
            .group_by(Application.public_id)
        ):
            latest[public_id] = number
    return {
        dossier: {"application": application, "version": latest[application]}
        for dossier, application in dossiers.items()
        if application in latest
    }


@dataclass(frozen=True)
class Newer:
    """A dossier whose application was submitted after its gate was sent
    (R4): the version the send noted and the latest, with its day. ``again``
    is False where another application is the dossier's now (the noted one
    withdrawn, segment AD4F), whose numbers do not compare."""

    dossier: str
    sent: int
    now: int
    day: str
    again: bool = True

    @property
    def numbers(self) -> str:
        """The two versions, "" where they are two applications'."""
        return f"version {self.sent} sent, version {self.now} now" if self.again else ""

    @property
    def said(self) -> str:
        if not self.again:
            return f"A new application was submitted on {self.day}, after this gate was sent"
        return f"Submitted again on {self.day}, after this gate was sent ({self.numbers})"


def newer(exercise_id: str) -> dict[str, dict[str, Newer]]:
    """R4's warnings, by gate key then Dossier ID, read in a session of
    their own: each dossier the gate's latest send noted whose submitted
    application has a later version, or is another one. None while it is a
    draft again, for a gate not sent in its current session, or for one sent
    before versions were kept, which has no note."""
    from applydesk import db, rr_store  # a reader's own session; it imports this module

    session = db.new_session()
    try:
        last = (
            select(func.max(GateTransfer.id))
            .join(Gate, Gate.id == GateTransfer.gate_id)
            .join(Exercise, Exercise.id == Gate.exercise_id)
            .where(
                Exercise.public_id == exercise_id,
                GateTransfer.kind.in_(("send", "resend")),
                GateTransfer.status.in_(rr_store.RECEIVED),
                GateTransfer.session_round == Gate.rr_round,
            )
            .group_by(GateTransfer.gate_id)
        )
        notes = {
            key: noted
            for key, noted in session.execute(
                select(Gate.key, GateTransfer.versions)
                .join(Gate, Gate.id == GateTransfer.gate_id)
                .where(GateTransfer.id.in_(last))
            )
            if noted
        }
        if not notes:
            return {}
        latest: dict[str, tuple[int, str]] = {}
        holds: dict[str, str] = {}
        for application, dossier, number, at, zone in session.execute(
            select(
                Application.public_id,
                Dossier.public_id,
                ApplicationVersion.number,
                ApplicationVersion.submitted_at,
                Exercise.timezone,
            )
            .join(ApplicationVersion, ApplicationVersion.application_id == Application.id)
            .join(Exercise, Exercise.id == Application.exercise_id)
            .outerjoin(Dossier, Dossier.id == Application.dossier_id)
            .where(Exercise.public_id == exercise_id, Application.state == "submitted")
            .order_by(ApplicationVersion.number)
        ):
            latest[application] = (number, clock.short_at(at, zone))
            if dossier:
                holds[dossier] = application
    finally:
        session.close()
    out: dict[str, dict[str, Newer]] = {}
    for key, noted in notes.items():
        found: dict[str, Newer] = {}
        for dossier, entry in noted.items():
            application = holds.get(dossier, entry["application"])
            if application not in latest:
                continue
            number, day = latest[application]
            again = application == entry["application"]
            if not again or number > entry["version"]:
                found[dossier] = Newer(dossier, entry["version"], number, day, again)
        if found:
            out[key] = found
    return out


@dataclass(frozen=True)
class Earlier:
    """A version the operator's dossier page shows under the current
    answers: ``application`` whose it is, ``form`` the one it answers, None
    for the live form."""

    application: str
    number: int
    submitted: str
    answers: dict[str, Any]
    pictures: dict[str, str]
    form: Form | None


def earlier(dossier_public_id: str, shown: str) -> tuple[Earlier, ...]:
    """Every submitted version of a dossier but the one its page shows, the
    newest first: the latest of the application ``shown``, "" where the page
    shows no answers (a Create dossiers dossier whose application is a draft
    again or withdrawn). Such a dossier's replaced applications count too: a
    gate may have been sent one. Read in a session of its own."""
    from applydesk import db, form_store  # a reader's own session; it imports this module

    session = db.new_session()
    try:
        rows = session.execute(
            select(ApplicationVersion, Application.public_id, Exercise.timezone)
            .join(Application, Application.id == ApplicationVersion.application_id)
            .join(Exercise, Exercise.id == Application.exercise_id)
            .join(
                Dossier,
                or_(Dossier.id == Application.dossier_id, Dossier.application_id == Application.id),
            )
            .where(Dossier.public_id == dossier_public_id)
            .order_by(Application.id.desc(), ApplicationVersion.number.desc())
        ).all()
        current = next((row.id for row, owner, _ in rows if owner == shown), None)
        kept = [found for found in rows if found[0].id != current]
        asked = {row.form_version_id for row, _, _ in kept if row.form_version_id is not None}
        forms = {
            f.id: form_store.as_form(f)
            for f in session.scalars(select(FormVersion).where(FormVersion.id.in_(asked)))
        }
        return tuple(
            Earlier(
                owner,
                row.number,
                clock.day_and_time(row.submitted_at, zone),
                dict(row.answers),
                dict(row.pictures),
                forms.get(row.form_version_id) if row.form_version_id is not None else None,
            )
            for row, owner, zone in kept
        )
    finally:
        session.close()
