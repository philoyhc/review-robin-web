"""An application's submitted versions (segment AD3, R3): each submit
keeps a numbered copy of the answers, never changed, and a gate's send
notes which version each dossier entered with. Evaluators read the latest
one, the application's own row, not these copies."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from applydesk.models import Application, ApplicationPhoto, ApplicationVersion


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
            ApplicationPhoto.application_id == application.id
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
