"""A Form question drawn from a dossier field (segment AD4G rung 6):
``form_card.prefill`` names the field and ``prefill_mode`` how (*Pre-fill,
editable* or *Show only*); only a field of the question's type is offered
and kept; a *Show only* question is not required; the link is frozen with
the form's version; one dangling is named."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from applydesk import db, dossier_fields, form_store, local_seed
from applydesk.dossier_fields import Field
from applydesk.models import Exercise
from applydesk.models import Stage as StageRow
from applydesk.sample_data import FormCard
from applydesk.tests._host import host_with

pytestmark = pytest.mark.usefixtures("applydesk_db")

DEPT = Field("d1", "Department", "list", options="Physics, Chemistry", exclusive=True)
NOTE = Field("d2", "Note", "string")


def _q(**kw: Any) -> FormCard:
    return FormCard("field", **{"label": "Q", "type": "string", **kw})


def test_a_link_fits_its_question_s_type() -> None:
    fields = (DEPT, NOTE)
    ok = (
        _q(type="list", options="Chemistry, Physics", prefill="d1", prefill_mode="edit"),
        _q(prefill="d2", prefill_mode="show"),
        _q(),
    )
    assert dossier_fields.prefill_problems(ok, fields) == ()
    bad = (
        _q(label="Dept", type="list", options="Physics", prefill="d1", prefill_mode="edit"),
        _q(label="Any", type="list", options="Physics, Chemistry", exclusive=False, prefill="d1"),
        _q(label="Count", type="integer", prefill="d2", prefill_mode="edit"),
        _q(label="Gone", prefill="d9", prefill_mode="edit"),
        _q(label="Shown", prefill="d2", prefill_mode="show", required=True),
    )
    assert dossier_fields.prefill_problems(bad, fields) == (
        "“Dept” draws on Department, not a dossier field of its type.",
        "“Any” draws on Department, not a dossier field of its type.",
        "“Count” draws on Note, not a dossier field of its type.",
        "“Gone” draws on a dossier field no longer kept.",
        "“Shown” is shown only, so it cannot be required.",
    )


@pytest.fixture
def session() -> Iterator[Session]:
    s = db.new_session()
    yield s
    s.close()


@pytest.fixture
def exercise(session: Session) -> Exercise:
    made = next(m for m in local_seed.seed_local() if m.name == local_seed.CREATE_DOSSIERS)
    found = session.scalars(select(Exercise).where(Exercise.public_id == made.public_id)).one()
    session.execute(
        update(StageRow)
        .where(StageRow.exercise_id == found.id, StageRow.kind == "candidates")
        .values(status="draft")
    )
    dossier_fields.save(
        session, found, [Field("", "Department", "list", options="Physics, Chemistry")], None
    )
    session.commit()
    return found


def _card(**kw: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "kind": "field",
        "type": "list",
        "key": "",
        "label": "Department",
        "help": "",
        "min": "",
        "max": "",
        "step": "",
        "options": "Chemistry, Physics",
        "ratio_w": "",
        "ratio_h": "",
        "pool": "",
        "exclusive": True,
        "required": False,
        "shown": True,
    }
    return base | kw


def _save(session: Session, exercise: Exercise, *cards: dict[str, Any]) -> int:
    form = form_store.parse(
        {"title": "T", "description": "", "cards": list(cards)}, ("institution",), {}
    )
    return form_store.save(
        session,
        exercise.public_id,
        form,
        exercise.form_revision,
        None,
        published=lambda: False,
    )


def test_saved_checked_and_frozen(session: Session, exercise: Exercise) -> None:
    _save(session, exercise, _card(prefill="d1", prefill_mode="show"), _card(label="Plain"))
    kept = form_store.load(session, exercise.public_id)
    assert kept is not None
    assert [(c.prefill, c.prefill_mode) for c in kept.cards] == [("d1", "show"), ("", "")]
    version = form_store.freeze(session, exercise, None)
    assert version is not None
    assert form_store.as_form(version).cards[0].prefill_mode == "show"
    # A mode alone, with no field, is dropped; a field alone is editable.
    _save(session, exercise, _card(prefill_mode="show"), _card(label="B", prefill="d1"))
    kept = form_store.load(session, exercise.public_id)
    assert kept is not None
    assert [(c.prefill, c.prefill_mode) for c in kept.cards] == [("", ""), ("d1", "edit")]
    with pytest.raises(form_store.Refused) as refused:
        _save(session, exercise, _card(options="Physics", prefill="d1"))
    assert refused.value.key == "prefill" and "not a dossier field of its type" in str(
        refused.value
    )
    for odd in ({"prefill": "q1"}, {"prefill": "d1", "prefill_mode": "copy"}, {"prefill": 3}):
        with pytest.raises(form_store.Refused):
            form_store.parse(
                {"title": "", "description": "", "cards": [_card(**odd)]}, ("institution",), {}
            )


def test_the_builder_offers_the_fields(exercise: Exercise) -> None:
    client = TestClient(host_with(("applydesk",))[0], follow_redirects=False)
    page = client.get(f"/applydesk/operator/exercises/{exercise.public_id}/form").text
    assert "From the dossier" in page
    assert 'value="d1" data-df-type="list" data-df-options="Physics, Chemistry"' in page
    assert 'data-v="show"' in page and ">Pre-fill, editable<" in page


def test_a_link_kept_with_its_fields_gone_still_draws(session: Session, exercise: Exercise) -> None:
    """Codex on #4339: with every dossier field removed, a question's link
    still draws, "(removed)", so a Save names it rather than dropping it."""
    _save(session, exercise, _card(prefill="d1", prefill_mode="edit"))
    dossier_fields.save(session, exercise, [], None)
    session.commit()
    client = TestClient(host_with(("applydesk",))[0], follow_redirects=False)
    page = client.get(f"/applydesk/operator/exercises/{exercise.public_id}/form").text
    assert '<option value="d1" selected>(removed)</option>' in page
