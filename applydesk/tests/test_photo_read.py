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


def _redrafted(app_id: str) -> None:
    session = db.new_session()
    try:
        row = session.scalars(select(Application).where(Application.public_id == app_id)).one()
        row.state, row.submitted_at = "draft", None
        session.commit()
    finally:
        session.close()


def test_a_returned_to_draft_application_has_no_dossier_pictures(open_form: str) -> None:
    """The cumulative read: a dossier whose application is a draft again
    shows no picture, to evaluators or to operators (ruling 32)."""
    client, app_id, dossier_id = _submitted(open_form)
    _redrafted(app_id)
    me = f"/applydesk/me/exercises/{open_form}/dossiers/{dossier_id}/photos/{SCAN}.jpg"
    operator = f"/applydesk/operator/exercises/{open_form}/dossiers/{dossier_id}/photos/{SCAN}.jpg"
    assert client.get(me).status_code == 404
    assert client.get(operator).status_code == 404
    # The page too, as its pictures (segment AD5).
    page = f"/applydesk/me/exercises/{open_form}/dossiers/{dossier_id}"
    assert client.get(page).status_code == 404


def test_a_viewer_the_dossier_page_refuses_reads_no_picture(
    open_form: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Segment AD5: one who neither operates the exercise nor is paired
    with the dossier is refused its pictures, as its page."""
    client, _, dossier_id = _submitted(open_form)
    from applydesk import routes_me

    monkeypatch.setattr(routes_me, "operates", lambda request, public_id: False)
    url = f"/applydesk/me/exercises/{open_form}/dossiers/{dossier_id}/photos/{SCAN}.jpg"
    assert client.get(url).status_code == 404


def test_operators_see_a_picture_kept_from_evaluators(open_form: str) -> None:
    """The cumulative read: a scan marked *Not shown* is still read by the
    exercise's operators, on the dossier's *Not shown to evaluators* card."""
    client, _, dossier_id = _submitted(open_form)
    base = f"/applydesk/operator/exercises/{open_form}/dossiers/{dossier_id}"
    page = client.get(base).text
    not_shown = page.split('data-od-card="not-shown"', 1)[1]
    assert f'src="{base}/photos/{PHOTO}.jpg"' in not_shown
    assert 'alt="Photo"' in not_shown  # the question, never the file's name


def test_someone_else_cannot_post_to_an_application(
    open_form: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The cumulative read: ownership is checked before the body is read."""
    client, app_id, _ = _submitted(open_form)
    monkeypatch.setattr(participant, "owns", lambda person, public_id: False)
    reply = client.post(_url(open_form, app_id), data={"revision": "0", "action": "save"})
    assert reply.status_code == 404


def test_a_question_no_longer_a_photo_draws_and_serves_no_picture(open_form: str) -> None:
    """A photo question the answered version now asks as a string (an
    operator changed its type and republished, keeping its key): the picture
    kept from before is neither drawn on the dossier pages nor served to
    evaluators (Codex on cordware#246)."""
    client, app_id, dossier_id = _submitted(open_form)
    session = db.new_session()
    try:
        app = session.scalars(select(Application).where(Application.public_id == app_id)).one()
        version = session.get(FormVersion, app.form_version_id)
        assert version is not None
        frozen = dict(version.frozen)
        frozen["cards"] = [
            {**c, "type": "string"} if c.get("key") == SCAN else c for c in frozen["cards"]
        ]
        version.frozen = frozen
        session.commit()
    finally:
        session.close()
    me = f"/applydesk/me/exercises/{open_form}/dossiers/{dossier_id}"
    assert client.get(f"{me}/photos/{SCAN}.jpg").status_code == 404
    assert f"{SCAN}.jpg" not in client.get(me).text
    operator = f"/applydesk/operator/exercises/{open_form}/dossiers/{dossier_id}"
    assert f"{SCAN}.jpg" not in client.get(operator).text
    assert f"{SCAN}.jpg" not in client.get(_url(open_form, app_id)).text


def test_once_views_are_saved_the_photo_route_follows_them(open_form: str) -> None:
    """Segment AD2V (the cumulative read): before a save the dossier's
    photo route serves what *Shown to evaluators* marks; once the views are
    saved and name nothing, it serves nothing."""
    from applydesk import visibility, visibility_grid

    client, _, dossier_id = _submitted(open_form)
    url = f"/applydesk/me/exercises/{open_form}/dossiers/{dossier_id}/photos/{SCAN}.jpg"
    assert client.get(url).status_code == 200
    grid = visibility_grid.grid(open_form)
    session = db.new_session()
    try:
        visibility.save(
            session,
            open_form,
            0,
            {},
            {},
            {},
            None,
            allowed=lambda view, item: visibility_grid.offered(grid, view, item),
            ceilinged=visibility_grid.ceilinged(grid),
            outcome_views=frozenset(v.key for v in grid.views if v.outcome),
        )
        session.commit()
    finally:
        session.close()
    assert client.get(url).status_code == 404
