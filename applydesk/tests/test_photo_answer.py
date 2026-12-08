"""The applicant's photo answer through the page (segment AD4E rung 4):
a picture sent with *Save draft* and its frame kept as the frame shows it,
or fitted and centered with none; replaced, removed, and required at
*Submit*; a refused picture said under its question while the rest saves;
a body larger than the version's pictures allow refused before it is read."""

from __future__ import annotations

import io
from collections.abc import Iterator
from dataclasses import asdict
from typing import Any

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import select

from applydesk import db, photos, submissions
from applydesk.models import Application, ApplicationPhoto, FormVersion
from applydesk.sample_data import FormCard
from applydesk.tests._host import host_with
from applydesk.tests.test_submissions import _keys, _valid
from applydesk.tests.test_submissions import open_form as open_form  # the fixture

pytestmark = pytest.mark.usefixtures("applydesk_db")

PHOTO, SCAN = "q901", "q902"


def _picture(size: tuple[int, int] = (800, 1000)) -> bytes:
    image = Image.new("RGB", size, (200, 30, 30))
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG")
    return buffer.getvalue()


def _started(open_form: str, *, required: bool = False) -> tuple[TestClient, str, dict[str, Any]]:
    """A draft on the open form, its version given a photo question and a
    document one; the client, the draft's ID and its valid text answers."""
    client = TestClient(host_with(("applydesk",))[0], follow_redirects=False)
    base = f"/applydesk/me/exercises/{open_form}"
    assert client.post(f"{base}/applications").status_code == 303
    session = db.new_session()
    try:
        draft = session.scalars(
            select(Application).where(Application.state == "draft").order_by(Application.id.desc())
        ).first()
        assert draft is not None
        version = session.get(FormVersion, draft.form_version_id)
        assert version is not None
        frozen = dict(version.frozen)
        frozen["cards"] = [
            *frozen["cards"],
            asdict(FormCard("field", type="photo", label="Photo", key=PHOTO, required=required)),
            asdict(
                FormCard(
                    "field",
                    type="photo",
                    label="Proof of address",
                    key=SCAN,
                    kept_as="document",
                    ratio_w="210",
                    ratio_h="297",
                )
            ),
        ]
        version.frozen = frozen
        session.commit()
        valid = {k: v for k, v in _valid(_keys(session, draft)).items() if isinstance(v, str)}
        return client, draft.public_id, valid
    finally:
        session.close()


def _url(open_form: str, draft_id: str) -> str:
    return f"/applydesk/me/exercises/{open_form}/applications/{draft_id}"


def _held(draft_id: str) -> dict[str, ApplicationPhoto]:
    session = db.new_session()
    try:
        rows = session.scalars(
            select(ApplicationPhoto)
            .join(Application, Application.id == ApplicationPhoto.application_id)
            .where(Application.public_id == draft_id)
        ).all()
        for row in rows:
            session.expunge(row)
        return {r.question_key: r for r in rows}
    finally:
        session.close()


def _state(draft_id: str) -> tuple[str, dict[str, Any], int]:
    session = db.new_session()
    try:
        row = session.scalars(select(Application).where(Application.public_id == draft_id)).one()
        return row.state, dict(row.answers or {}), row.revision
    finally:
        session.close()


def test_the_page_offers_the_picture_field(open_form: str) -> None:
    client, draft_id, _ = _started(open_form)
    page = client.get(_url(open_form, draft_id)).text
    assert 'enctype="multipart/form-data"' in page
    assert f'name="{PHOTO}__file"' in page and f'name="{SCAN}__frame"' in page
    assert "Choose a picture of the page" in page and "10 MB at most" in page
    assert "Photo upload comes later" not in page


def test_a_saved_picture_is_kept_as_framed_and_named_in_the_answers(open_form: str) -> None:
    client, draft_id, _ = _started(open_form)
    reply = client.post(
        _url(open_form, draft_id),
        data={"revision": "0", "action": "save", f"{PHOTO}__frame": "400,500,800,0"},
        files={f"{PHOTO}__file": ("me.jpg", _picture(), "image/jpeg")},
    )
    assert reply.status_code == 303
    held = _held(draft_id)[PHOTO]
    assert (held.file_name, held.width, held.height) == ("me.jpg", 480, 600)
    assert _state(draft_id)[1][PHOTO] == "me.jpg"
    page = client.get(_url(open_form, draft_id)).text
    assert "Kept: <strong>me.jpg</strong>" in page


def test_without_a_frame_the_picture_is_fitted_and_centered(open_form: str) -> None:
    client, draft_id, _ = _started(open_form)
    client.post(
        _url(open_form, draft_id),
        data={"revision": "0", "action": "save", f"{SCAN}__frame": "not a frame"},
        files={f"{SCAN}__file": ("page.jpg", _picture((2100, 2970)), "image/jpeg")},
    )
    held = _held(draft_id)[SCAN]
    assert (held.width, held.height) == (1240, 1754)


def test_a_refused_picture_is_said_and_the_rest_is_saved(open_form: str) -> None:
    client, draft_id, valid = _started(open_form)
    reply = client.post(
        _url(open_form, draft_id),
        data={"revision": "0", "action": "submit", **valid},
        files={f"{PHOTO}__file": ("me.jpg", b"not a picture", "image/jpeg")},
    )
    assert reply.status_code == 422
    assert "a picture was not kept" in reply.text and "cannot be read as a picture" in reply.text
    state, answers, revision = _state(draft_id)
    # Saved, not submitted: a refused picture keeps the draft a draft.
    assert state == "draft" and revision == 1 and answers and PHOTO not in answers


def test_a_required_picture_is_needed_to_submit(open_form: str) -> None:
    client, draft_id, valid = _started(open_form, required=True)
    reply = client.post(
        _url(open_form, draft_id), data={"revision": "0", "action": "submit", **valid}
    )
    assert reply.status_code == 200 and "A picture is required." in reply.text
    reply = client.post(
        _url(open_form, draft_id),
        data={"revision": "1", "action": "submit", **valid},
        files={f"{PHOTO}__file": ("me.jpg", _picture(), "image/jpeg")},
    )
    assert reply.status_code == 303
    assert _state(draft_id)[0] == "submitted"


def test_a_picture_is_replaced_then_removed(open_form: str) -> None:
    client, draft_id, _ = _started(open_form)
    url = _url(open_form, draft_id)
    client.post(
        url,
        data={"revision": "0", "action": "save"},
        files={f"{PHOTO}__file": ("one.jpg", _picture(), "image/jpeg")},
    )
    client.post(
        url,
        data={"revision": "1", "action": "save"},
        files={f"{PHOTO}__file": ("two.jpg", _picture((1000, 1000)), "image/jpeg")},
    )
    assert _held(draft_id)[PHOTO].file_name == "two.jpg"
    assert f'name="{PHOTO}__remove"' in client.get(url).text
    client.post(url, data={"revision": "2", "action": "save", f"{PHOTO}__remove": "1"})
    assert PHOTO not in _held(draft_id) and PHOTO not in _state(draft_id)[1]


def test_a_body_beyond_the_versions_pictures_is_refused(open_form: str) -> None:
    client, draft_id, _ = _started(open_form)
    # The version's photo questions' limits, whatever the seed asks, plus the
    # form's own allowance: one byte past it is refused unread.
    session = db.new_session()
    try:
        draft = session.scalars(select(Application).where(Application.public_id == draft_id)).one()
        asked = submissions.photo_cards(submissions.cards(session, draft))
    finally:
        session.close()
    limit = 1024 * 1024 + sum(photos.MAX_UPLOAD_BYTES[c.kept_as] for c in asked.values())
    too_big = limit + 1
    reply = client.post(
        _url(open_form, draft_id),
        content=b"x",
        headers={"content-type": "multipart/form-data; boundary=x", "content-length": str(too_big)},
    )
    assert reply.status_code == 413


def test_the_limits_shown_follow_kept_as() -> None:
    assert photos.MAX_UPLOAD_BYTES == {"photo": 5 * 1024 * 1024, "document": 10 * 1024 * 1024}


def test_a_body_without_its_size_is_refused(open_form: str) -> None:
    """Codex on #4440: a chunked body states no size, so its file would be
    spooled whole before any limit; refused before it is read."""
    client, draft_id, _ = _started(open_form)

    def chunks() -> Iterator[bytes]:
        yield b'--x\r\nContent-Disposition: form-data; name="revision"\r\n\r\n0\r\n--x--\r\n'

    reply = client.post(
        _url(open_form, draft_id),
        content=chunks(),
        headers={"content-type": "multipart/form-data; boundary=x"},
    )
    assert reply.status_code == 411
    assert _held(draft_id) == {}


def test_a_stale_page_keeps_no_picture(open_form: str) -> None:
    """Codex on #4440: the application is locked and its revision checked
    before a picture is written, so a stale save writes none."""
    client, draft_id, _ = _started(open_form)
    url = _url(open_form, draft_id)
    client.post(url, data={"revision": "0", "action": "save"})
    reply = client.post(
        url,
        data={"revision": "0", "action": "save"},
        files={f"{PHOTO}__file": ("me.jpg", _picture(), "image/jpeg")},
    )
    assert reply.status_code == 409
    assert _held(draft_id) == {}
