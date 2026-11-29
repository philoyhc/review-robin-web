"""The form as published (segment AD4B rung 2, `form_store.freeze`): a
version written when a saved form is frozen, reused while the form is
unedited, the next after an edit; a version read back from its JSON alone,
whatever the live form became; nothing frozen for a form never saved."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import asdict
from typing import Any

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from applydesk import db, form_store, sample_data
from applydesk.models import Application, AuditEvent, Exercise, FormVersion

pytestmark = pytest.mark.usefixtures("applydesk_db")

MODEL = "wa9juxbc2t"


@pytest.fixture
def session() -> Iterator[Session]:
    s = db.new_session()
    yield s
    s.close()


def _exercise(session: Session) -> Exercise:
    found = session.scalar(select(Exercise).where(Exercise.public_id == MODEL))
    assert found is not None
    return found


def _save(session: Session, cards: list[dict[str, Any]]) -> None:
    form = form_store.parse(
        {"title": "Apply", "description": "Tell us", "cards": cards},
        sample_data.people_pools(MODEL),
        {},
    )
    revision = _exercise(session).form_revision
    form_store.save(session, MODEL, form, revision, None, published=lambda: False)
    session.commit()


def _sample() -> list[dict[str, Any]]:
    return [asdict(c) for c in sample_data.sample_form(MODEL)]


def _versions(session: Session) -> int:
    return session.scalar(select(func.count()).select_from(FormVersion)) or 0


def test_a_form_never_saved_freezes_nothing(session: Session) -> None:
    assert form_store.freeze(session, _exercise(session), None) is None
    assert form_store.current_version(session, _exercise(session)) is None
    assert _versions(session) == 0


def test_freezing_writes_version_one_and_reads_back_as_saved(session: Session) -> None:
    _save(session, _sample())
    version = form_store.freeze(session, _exercise(session), None)
    session.commit()
    assert version is not None and version.number == 1
    saved = form_store.load(session, MODEL)
    assert saved is not None and form_store.as_form(version) == saved
    event = session.scalar(
        select(AuditEvent).where(AuditEvent.event_type == "exercise.form_frozen")
    )
    assert event is not None
    detail = event.detail or {}
    assert detail["context"]["version"] == 1
    assert detail["counts"]["cards"] == len(saved.cards)


def test_an_unedited_form_frozen_again_keeps_its_version(session: Session) -> None:
    _save(session, _sample())
    first = form_store.freeze(session, _exercise(session), None)
    again = form_store.freeze(session, _exercise(session), None)
    session.commit()
    assert first is not None and again is not None and again.id == first.id
    assert _versions(session) == 1
    events = session.scalar(
        select(func.count())
        .select_from(AuditEvent)
        .where(AuditEvent.event_type == "exercise.form_frozen")
    )
    assert events == 1


def test_an_edit_then_a_freeze_writes_the_next_and_the_first_stands(session: Session) -> None:
    _save(session, _sample())
    first = form_store.freeze(session, _exercise(session), None)
    session.commit()
    assert first is not None
    before = form_store.as_form(first)
    cards = _sample()
    cards[1] = cards[1] | {"label": "A question reworded"}
    _save(session, cards)
    second = form_store.freeze(session, _exercise(session), None)
    session.commit()
    assert second is not None and second.number == 2
    assert form_store.current_version(session, _exercise(session)) == second
    session.refresh(first)
    assert form_store.as_form(first) == before
    assert form_store.as_form(second).cards[1].label == "A question reworded"


def test_an_application_names_its_version(session: Session) -> None:
    _save(session, _sample())
    version = form_store.freeze(session, _exercise(session), None)
    assert version is not None
    application = session.scalars(
        select(Application).where(Application.exercise_id == _exercise(session).id)
    ).first()
    assert application is not None
    application.form_version_id = version.id
    session.commit()
    assert session.get(FormVersion, application.form_version_id) == version


def test_a_version_ignores_a_field_it_does_not_know() -> None:
    """A later card field, or one retired, never breaks reading an old
    version."""
    version = FormVersion(
        frozen={"title": "T", "description": "", "cards": [{"kind": "field", "gone": 1}]}
    )
    form = form_store.as_form(version)
    assert form.title == "T" and form.cards[0].kind == "field"
