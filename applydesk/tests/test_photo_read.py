"""Reading a photo answer back (segment AD4E rung 5): the applicant reads
their own; the exercise's operators read every picture on a dossier; a
dossier's `/me` page shows only pictures whose question is *Shown to
evaluators*; each served `private, no-store` with an ETag, never at a public
URL; the pages draw the picture where its file name would be."""

from __future__ import annotations

from typing import Any

import pytest
from sqlalchemy import select

from applydesk import db, participant
from applydesk.models import Application, Dossier, FormVersion
from applydesk.tests.test_photo_answer import PHOTO, SCAN, _picture, _started, _url
from applydesk.tests.test_submissions import open_form as open_form  # the fixture

pytestmark = pytest.mark.usefixtures("applydesk_db")


def _submitted(open_form: str) -> tuple[Any, str, str]:
    """A submitted application holding a picture for each photo question,
    the document one shown to evaluators; the client, application and
    dossier IDs."""
    client, draft_id, valid = _started(open_form)
    session = db.new_session()
    try:
        draft = session.scalars(select(Application).where(Application.public_id == draft_id)).one()
        version = session.get(FormVersion, draft.form_version_id)
        assert version is not None
        frozen = dict(version.frozen)
        frozen["cards"] = [
            {**c, "shown": True} if c.get("key") == SCAN else c for c in frozen["cards"]
        ]
        version.frozen = frozen
        session.commit()
    finally:
        session.close()
    reply = client.post(
        _url(open_form, draft_id),
        data={"revision": "0", "action": "submit", **valid},
        files={
            f"{PHOTO}__file": ("me.jpg", _picture(), "image/jpeg"),
            f"{SCAN}__file": ("page.jpg", _picture((2100, 2970)), "image/jpeg"),
        },
    )
    assert reply.status_code == 303, reply.text
    session = db.new_session()
    try:
        dossier = session.scalars(
            select(Dossier)
            .join(Application, Application.id == Dossier.application_id)
            .where(Application.public_id == draft_id)
        ).one()
        return client, draft_id, dossier.public_id
    finally:
        session.close()


def test_the_applicant_reads_their_own_picture(open_form: str) -> None:
    client, app_id, _ = _submitted(open_form)
    url = f"{_url(open_form, app_id)}/photos/{PHOTO}.jpg"
    reply = client.get(url)
    assert reply.status_code == 200 and reply.headers["content-type"] == "image/jpeg"
    assert reply.headers["cache-control"] == "private, no-store"
    again = client.get(url, headers={"if-none-match": reply.headers["etag"]})
    assert again.status_code == 304
    # A key that is no question's, and one with no picture, are not there.
    assert client.get(f"{_url(open_form, app_id)}/photos/q999.jpg").status_code == 404
    assert client.get(f"{_url(open_form, app_id)}/photos/..%2Fx.jpg").status_code == 404
    page = client.get(_url(open_form, app_id)).text
    assert (
        f'src="/applydesk/me/exercises/{open_form}/applications/{app_id}/photos/{PHOTO}.jpg"'
        in page
    )


def test_someone_else_cannot_read_an_applicants_picture(
    open_form: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, app_id, _ = _submitted(open_form)
    monkeypatch.setattr(participant, "owns", lambda person, public_id: False)
    assert client.get(f"{_url(open_form, app_id)}/photos/{PHOTO}.jpg").status_code == 404


def test_operators_read_every_picture_on_a_dossier(open_form: str) -> None:
    client, _, dossier_id = _submitted(open_form)
    base = f"/applydesk/operator/exercises/{open_form}/dossiers/{dossier_id}"
    for key in (PHOTO, SCAN):
        assert client.get(f"{base}/photos/{key}.jpg").status_code == 200
    page = client.get(base).text
    assert f'src="{base}/photos/{SCAN}.jpg"' in page  # shown to evaluators


def test_a_dossiers_me_page_shows_only_pictures_shown_to_evaluators(open_form: str) -> None:
    client, _, dossier_id = _submitted(open_form)
    base = f"/applydesk/me/exercises/{open_form}/dossiers/{dossier_id}"
    assert client.get(f"{base}/photos/{SCAN}.jpg").status_code == 200
    assert client.get(f"{base}/photos/{PHOTO}.jpg").status_code == 404  # not shown
    page = client.get(base).text
    assert f'src="{base}/photos/{SCAN}.jpg"' in page and f"{PHOTO}.jpg" not in page


def test_a_draft_holds_its_picture_as_a_thumbnail(open_form: str) -> None:
    client, draft_id, _ = _started(open_form)
    client.post(
        _url(open_form, draft_id),
        data={"revision": "0", "action": "save"},
        files={f"{PHOTO}__file": ("me.jpg", _picture(), "image/jpeg")},
    )
    page = client.get(_url(open_form, draft_id)).text
    assert (
        f'<img src="/applydesk/me/exercises/{open_form}/applications/{draft_id}/photos/{PHOTO}.jpg"'
        in page
    )
