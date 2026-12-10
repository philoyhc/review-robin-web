"""A photo question's *Kept as* in the Form builder (segment AD4E rung 3):
*Photo* or *Document*, saved with the form and frozen with its version, read
in the summary and the card's note; a bad value refused; a page from before
the setting keeps a photo."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import asdict
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from applydesk import db, form_store, sample_data
from applydesk.form_store import Refused
from applydesk.models import Exercise
from applydesk.sample_data import FormCard, card_summary
from applydesk.tests._host import host_with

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


def _photo(**over: Any) -> dict[str, Any]:
    return {**asdict(FormCard("field", type="photo", label="Proof of address")), **over}


def _save(session: Session, cards: list[dict[str, Any]]) -> None:
    form = form_store.parse(
        {"title": "Apply", "description": "", "cards": cards},
        sample_data.people_pools(MODEL),
        {},
    )
    form_store.save(
        session, MODEL, form, _exercise(session).form_revision, None, published=lambda: False
    )
    session.commit()


def test_a_document_is_saved_and_frozen_with_the_version(session: Session) -> None:
    _save(session, [_photo(kept_as="document", ratio_w="210", ratio_h="297"), _photo()])
    stored = form_store.load(session, MODEL)
    assert stored is not None
    assert [c.kept_as for c in stored.cards] == ["document", "photo"]
    version = form_store.freeze(session, _exercise(session), None)
    assert version is not None
    assert [c.kept_as for c in form_store.as_form(version).cards] == ["document", "photo"]


def test_a_page_from_before_keeps_a_photo() -> None:
    card = _photo()
    del card["kept_as"]
    form = form_store.parse({"title": "", "description": "", "cards": [card]}, ("institution",), {})
    assert form["cards"][0]["kept_as"] == "photo"


def test_an_unknown_kept_as_is_refused() -> None:
    with pytest.raises(Refused, match="Kept as is not one of the choices"):
        form_store.parse(
            {"title": "", "description": "", "cards": [_photo(kept_as="scan")]},
            ("institution",),
            {},
        )


def test_a_version_frozen_before_the_setting_reads_as_a_photo(session: Session) -> None:
    _save(session, [_photo()])
    version = form_store.freeze(session, _exercise(session), None)
    assert version is not None
    frozen = dict(version.frozen)
    frozen["cards"] = [{k: v for k, v in c.items() if k != "kept_as"} for c in frozen["cards"]]
    version.frozen = frozen
    assert form_store.as_form(version).cards[0].kept_as == "photo"


@pytest.mark.parametrize(
    ("card", "summary"),
    [
        (FormCard("field", type="photo"), "Photo · 4:5, kept 480 × 600"),
        (
            FormCard("field", type="photo", kept_as="document", ratio_w="210", ratio_h="297"),
            "Document · 210:297, kept 1240 × 1754",
        ),
        (
            FormCard("field", type="photo", kept_as="document", ratio_w=""),
            "Document · ratio not set",
        ),
    ],
)
def test_the_summary_names_how_it_is_kept(card: FormCard, summary: str) -> None:
    assert card_summary(card) == summary


def test_the_card_offers_kept_as_with_its_note(session: Session) -> None:
    _save(session, [_photo(kept_as="document", ratio_w="210", ratio_h="297")])
    client = TestClient(host_with(("applydesk",))[0])
    page = client.get(f"/applydesk/operator/exercises/{MODEL}/form").text
    assert 'data-f="kept_as" data-v="document" aria-pressed="true"' in page
    assert 'data-f="kept_as" data-v="photo" aria-pressed="false"' in page
    assert "Kept as a 1240 × 1754 JPEG: 1754 px on its longer side, a readable A4 page." in page


@pytest.mark.parametrize(("w", "h"), [("4.5", "5"), ("²", "5"), ("0", "5"), ("4", "")])
def test_a_photo_ratio_that_is_not_two_whole_numbers_is_refused(w: str, h: str) -> None:
    """The cumulative read: such a ratio could be published and never answered."""
    card = _photo(ratio_w=w, ratio_h=h)
    if h == "":
        # A blank side is filled in (a page from before the box); "4" with it is 4:5.
        form_store.parse({"title": "", "description": "", "cards": [card]}, ("institution",), {})
        return
    with pytest.raises(Refused, match="ratio is not two whole numbers"):
        form_store.parse({"title": "", "description": "", "cards": [card]}, ("institution",), {})


@pytest.mark.parametrize("kept_as", ["photo", "document"])
def test_a_photo_ratio_too_long_to_keep_is_refused(kept_as: str) -> None:
    """A ratio whose short side rounds to no pixel (Codex on cordware#246):
    every upload would be refused, so the form cannot take it."""
    card = _photo(ratio_w="10000", ratio_h="1", kept_as=kept_as)
    with pytest.raises(Refused, match="too long and thin"):
        form_store.parse({"title": "", "description": "", "cards": [card]}, ("institution",), {})


def test_how_thin_a_ratio_may_be_depends_on_kept_as() -> None:
    """2000:1 keeps no pixel as a 600 px photo but one as a 1754 px
    document; 1200:1 is the thinnest a photo keeps."""

    def parse(**over: str) -> None:
        card = _photo(**over)
        form_store.parse({"title": "", "description": "", "cards": [card]}, ("institution",), {})

    parse(ratio_w="2000", ratio_h="1", kept_as="document")
    parse(ratio_w="1200", ratio_h="1", kept_as="photo")
    with pytest.raises(Refused, match="too long and thin"):
        parse(ratio_w="2000", ratio_h="1", kept_as="photo")
