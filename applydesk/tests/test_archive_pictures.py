"""Archiving deletes an exercise's pictures for good (segment AD3, R9;
ruling 85): only when the Owner was told how many, only of an exercise
closed or never published, every ticked one or none; each picture's record
stays, the pages say it is deleted, and *Restore* does not bring it back."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from applydesk import db, photos, versions
from applydesk.models import Application, ApplicationPhoto, AuditEvent, Exercise
from applydesk.tests.test_photo_answer import PHOTO, SCAN, _picture, _started, _url
from applydesk.tests.test_photo_read import _submitted
from applydesk.tests.test_submissions import open_form as open_form  # the fixture

pytestmark = pytest.mark.usefixtures("applydesk_db")

LOBBY = "/applydesk/operator/exercises"
RA = "wa9juxbc2t"  # published
AT = datetime(2026, 12, 1, tzinfo=UTC)


def _set(public_id: str, **values: datetime | None) -> None:
    session = db.new_session()
    try:
        row = session.scalars(select(Exercise).where(Exercise.public_id == public_id)).one()
        for name, value in values.items():
            setattr(row, name, value)
        session.commit()
    finally:
        session.close()


def _archive(client: TestClient, *ids: str, pictures: str = "") -> str:
    data = {"action": "archive", "id": list(ids), "pictures": pictures}
    reply = client.post(f"{LOBBY}/panel", data=data)
    assert reply.status_code == 303
    return client.get(reply.headers["location"]).text


def _delete(client: TestClient, *ids: str, pictures: str = "") -> str:
    data = {"action": "delete", "id": list(ids), "pictures": pictures, "confirm": "yes"}
    reply = client.post(f"{LOBBY}/panel", data=data)
    assert reply.status_code == 303
    return client.get(reply.headers["location"]).text


def _rows() -> list[ApplicationPhoto]:
    session = db.new_session()
    try:
        return list(session.scalars(select(ApplicationPhoto).order_by(ApplicationPhoto.id)))
    finally:
        session.close()


def _archived(public_id: str) -> bool:
    session = db.new_session()
    try:
        found = select(Exercise.archived_at).where(Exercise.public_id == public_id)
        return session.scalar(found) is not None
    finally:
        session.close()


def test_the_lobby_gives_what_an_archive_would_delete(open_form: str) -> None:
    client, *_ = _submitted(open_form)
    held = _rows()
    size = sum(len(p.content or b"") for p in held)
    assert photos.tally([open_form, RA]) == {open_form: (2, size)}
    page = client.get(LOBBY).text
    row = page.split(f'data-id="{open_form}"', 1)[1].split(">", 1)[0]
    assert f'data-archivable="false" data-pictures="2" data-bytes="{size}"' in row
    _set(open_form, closed_at=AT)
    row = client.get(LOBBY).text.split(f'data-id="{open_form}"', 1)[1].split(">", 1)[0]
    assert 'data-archivable="true"' in row


@pytest.mark.parametrize("told", ["", "1", "3", "x", "-2"])
def test_an_archive_not_told_how_many_deletes_nothing(open_form: str, told: str) -> None:
    client, *_ = _submitted(open_form)
    _set(open_form, closed_at=AT)
    assert "Not archived: its pictures are deleted with it." in _archive(
        client, open_form, pictures=told
    )
    assert not _archived(open_form)
    assert all(p.content and p.deleted_at is None for p in _rows())


def test_archiving_deletes_the_pictures_and_keeps_their_records(open_form: str) -> None:
    client, app_id, dossier_id = _submitted(open_form)
    before = {p.question_key: (p.file_name, p.width, p.height, p.sha256) for p in _rows()}
    _set(open_form, closed_at=AT)
    assert "Archived: see Go to Archive." in _archive(client, open_form, pictures="2")
    after = _rows()
    assert [p.content for p in after] == [None, None]
    assert all(p.deleted_at is not None for p in after)
    kept = {p.question_key: (p.file_name, p.width, p.height, p.sha256) for p in after}
    assert kept == before
    session = db.new_session()
    try:
        event = session.scalars(
            select(AuditEvent).where(AuditEvent.event_type == "exercise.archived")
        ).one()
        assert event.detail["counts"] == {"pictures_deleted": 2}
    finally:
        session.close()

    # *Restore* brings the exercise back closed, without them.
    client.post(f"{LOBBY}/archived/restore", data={"id": open_form})
    assert not _archived(open_form)
    assert [p.content for p in _rows()] == [None, None]
    me = _url(open_form, app_id)
    operator = f"{LOBBY}/{open_form}/dossiers/{dossier_id}"
    reader = f"/applydesk/me/exercises/{open_form}/dossiers/{dossier_id}"
    for base in (me, operator, reader):
        assert client.get(f"{base}/photos/{SCAN}.jpg").status_code == 404
    page = client.get(me).text
    assert "data-picture-gone>Picture deleted " in page and "(me.jpg, 480 × 600)" in page
    assert f"{PHOTO}.jpg" not in page and f"{SCAN}.jpg" not in page
    page = client.get(operator).text
    assert page.count("data-picture-gone>Picture deleted ") == 2
    # A file's name could name a blind exercise's applicant.
    assert "me.jpg" not in page and "page.jpg" not in page
    # Archived again, there is nothing left to be told of.
    assert "Archived: see Go to Archive." in _archive(client, open_form)


@pytest.mark.parametrize("told", ["", "1", "3"])
def test_a_delete_not_told_how_many_deletes_nothing(open_form: str, told: str) -> None:
    client, *_ = _submitted(open_form)
    page = _delete(client, open_form, RA, pictures=told)
    assert "Not deleted: its pictures are deleted with it." in page
    assert open_form in page and RA in page
    assert all(p.content and p.deleted_at is None for p in _rows())


def test_deleting_an_exercise_deletes_its_pictures(open_form: str) -> None:
    """The author, 2026-12-31: a published one, which needs no closing."""
    client, *_ = _submitted(open_form)
    page = _delete(client, open_form, RA, pictures="2")
    assert "Deleted." in page and open_form not in page
    after = _rows()
    assert [p.content for p in after] == [None, None]
    assert all(p.deleted_at is not None and p.file_name for p in after)
    session = db.new_session()
    try:
        deleted = select(AuditEvent).where(AuditEvent.event_type == "exercise.deleted")
        counts = [e.detail.get("counts") for e in session.scalars(deleted)]
        assert sorted(counts, key=str) == [None, {"pictures_deleted": 2}]
    finally:
        session.close()


def test_one_published_unclosed_exercise_refuses_the_lot_and_is_named(open_form: str) -> None:
    client, *_ = _submitted(open_form)
    _set(open_form, closed_at=AT)
    page = _archive(client, open_form, RA, pictures="2")
    said = page.split("data-nx-said>", 1)[1].split("</p>", 1)[0]
    assert said.startswith("Not archived: a published exercise is closed on its Home first.")
    assert said.endswith("Still to close: Recruitment and Selection of Residential Assistants.")
    assert not _archived(open_form) and not _archived(RA)
    assert all(p.content for p in _rows())


def test_the_lobby_names_only_the_viewers_own_exercises() -> None:
    from applydesk.tests._host import host_with

    client = TestClient(host_with(("applydesk",))[0])
    page = client.get(f"{LOBBY}?said=archive_unclosed&on=zzzzzzzzzz&on=<b>x").text
    said = page.split("data-nx-said>", 1)[1].split("</p>", 1)[0]
    assert said.endswith("Still to close:")


def test_one_archived_before_this_keeps_its_pictures_until_archived_again(open_form: str) -> None:
    client, *_ = _submitted(open_form)
    _set(open_form, archived_at=AT)  # as an archive before AD3 left it
    client.post(f"{LOBBY}/archived/restore", data={"id": open_form})
    assert not _archived(open_form) and all(p.content for p in _rows())


def test_a_draft_whose_picture_was_deleted_is_asked_for_it_again(open_form: str) -> None:
    """Restored and reopened, the form may be open: a required picture that
    is gone does not count as given, and a new one takes its place."""
    client, draft_id, valid = _started(open_form, required=True)
    url = _url(open_form, draft_id)
    files = {f"{PHOTO}__file": ("me.jpg", _picture(), "image/jpeg")}
    client.post(url, data={"revision": "0", "action": "save", **valid}, files=files)
    _set(open_form, closed_at=AT)
    assert "Archived: see" in _archive(client, open_form, pictures="1")
    _set(open_form, closed_at=None, archived_at=None)

    page = client.get(url).text
    assert "Picture deleted " in page and "Choose it again." in page
    assert "data-ap-held" not in page.split("<script", 1)[0]
    reply = client.post(url, data={"revision": "1", "action": "submit", **valid})
    assert reply.status_code != 303  # refused: the picture is required
    revision = _revision(draft_id)
    reply = client.post(url, data={"revision": revision, "action": "submit", **valid}, files=files)
    assert reply.status_code == 303, reply.text
    (row,) = _rows()
    assert row.content and row.deleted_at is None


def _revision(application_id: str) -> str:
    session = db.new_session()
    try:
        found = select(Application.revision).where(Application.public_id == application_id)
        return str(session.scalar(found))
    finally:
        session.close()


def test_an_earlier_version_says_its_picture_was_deleted(open_form: str) -> None:
    from applydesk import extract, sample_data

    client, app_id, dossier_id = _submitted(open_form)
    _set(open_form, closed_at=AT)
    _archive(client, open_form, pictures="2")
    exercise = sample_data.exercise(open_form)
    assert exercise is not None
    (kept,) = versions.earlier(dossier_id, "")
    said = extract.version_answers(exercise, kept, photos.held_by(app_id))
    assert [text for _, text, _ in said if text.startswith("Picture")] == ["Picture deleted"] * 2
