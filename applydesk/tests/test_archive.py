"""The Archive (segment AD2B rungs 5 and 6): the archived exercises the
viewer operates, newest archived first, each with Restore."""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi.testclient import TestClient
from sqlalchemy import select

from applydesk import db
from applydesk.models import Exercise
from applydesk.tests._host import host_with

LOBBY = "/applydesk/operator/exercises"
ARCHIVE = f"{LOBBY}/archived"


def _client() -> TestClient:
    return TestClient(host_with(("applydesk",))[0])


def _archive(public_id: str, at: datetime) -> None:
    session = db.new_session()
    row = session.scalars(select(Exercise).where(Exercise.public_id == public_id)).one()
    row.archived_at = at
    session.commit()
    session.close()


def test_the_lobby_links_to_the_archive() -> None:
    page = _client().get(LOBBY).text
    assert f'href="{ARCHIVE}">Go to Archive</a>' in page


def test_an_empty_archive_says_so() -> None:
    reply = _client().get(ARCHIVE)
    assert reply.status_code == 200
    assert "<h1>Archived exercises</h1>" in reply.text
    assert "0 archived" in reply.text and "data-ar-empty" in reply.text


def test_archived_exercises_are_listed_newest_first() -> None:
    _archive("wa9juxbc2t", datetime(2026, 11, 20, 1, 0, tzinfo=UTC))  # RA-2027
    _archive("n5wg8tjr3e", datetime(2026, 11, 21, 1, 0, tzinfo=UTC))  # Graduate Travel Grant
    page = _client().get(ARCHIVE).text
    assert "2 archived" in page
    assert page.index("Graduate Travel Grant") < page.index("Recruitment and Selection")
    assert "2026-11-20 09:00" in page  # RA-2027's, in Singapore time
    assert page.count("data-ar-restore>Restore") == 2


def test_an_archived_row_names_the_exercise_and_links_to_its_home() -> None:
    """AD1U Item 4, as Review Robin's archived sessions: the name opens
    the exercise's Home, read-only while it is archived."""
    _archive("wa9juxbc2t", datetime(2026, 11, 20, 1, 0, tzinfo=UTC))
    client = _client()
    page = client.get(ARCHIVE).text
    assert f'<a href="{LOBBY}/wa9juxbc2t">Recruitment and Selection' in page
    home = client.get(f"{LOBBY}/wa9juxbc2t")
    assert home.status_code == 200 and "data-archived" in home.text


# --- Read-only while archived (the author, 2026-11-22) ------------------------


def test_an_archived_exercise_opens_but_cannot_be_changed() -> None:
    """As Review Robin's archived sessions: its pages open, read-only;
    every post to them is refused until it is restored."""
    _archive("wa9juxbc2t", datetime(2026, 11, 20, 1, 0, tzinfo=UTC))
    client = _client()
    home = client.get(f"{LOBBY}/wa9juxbc2t")
    assert home.status_code == 200 and "data-archived" in home.text
    assert 'data-dt-lock disabled title="Archived: restore it to change it."' in home.text
    details = client.post(f"{LOBBY}/wa9juxbc2t/details", json={"revision": 1, "name": "X"})
    assert details.status_code == 409 and "restore it" in details.json()["detail"]
    operators = client.post(f"{LOBBY}/wa9juxbc2t/operators/add", data={"person_id": "1"})
    assert operators.status_code == 409
    # *Add operator* is disabled with the other moves, its search not offered.
    assert "data-ops-add-off" in home.text and "data-ops-add>" not in home.text


def test_a_form_sent_from_a_page_left_open_gets_a_page() -> None:
    """A browser's form is answered by a page saying why and leading back, a
    script's fetch by the same words as JSON."""
    _archive("wa9juxbc2t", datetime(2026, 11, 20, 1, 0, tzinfo=UTC))
    path = f"{LOBBY}/wa9juxbc2t/operators/add"
    page = _client().post(path, data={"person_id": "1"}, headers={"accept": "text/html,*/*"})
    assert page.status_code == 409 and "<h1>Not saved</h1>" in page.text
    assert "Archived: restore it to change it." in page.text
    assert f'href="{LOBBY}/wa9juxbc2t">Back to Exercise Home' in page.text
    fetched = _client().post(path, data={"person_id": "1"})
    assert fetched.json() == {"detail": "Archived: restore it to change it."}


def test_the_panel_refuses_an_archived_exercise_too() -> None:
    _archive("n5wg8tjr3e", datetime(2026, 11, 20, 1, 0, tzinfo=UTC))
    client = TestClient(host_with(("applydesk",))[0], follow_redirects=False)
    session = db.new_session()
    row = session.scalars(select(Exercise).where(Exercise.public_id == "n5wg8tjr3e")).one()
    revision = row.revision
    session.close()
    for fields in (
        {
            "action": "save",
            "id": "n5wg8tjr3e",
            "revision": str(revision),
            "name": "G",
            "code": "",
            "tags": "",
        },
        {"action": "add_tags", "id": "n5wg8tjr3e", "tags": "x"},
    ):
        reply = client.post(f"{LOBBY}/panel", data=fields)
        assert "archived_readonly" in reply.headers["location"], fields


def test_a_restored_exercise_can_be_changed_again() -> None:
    _archive("wa9juxbc2t", datetime(2026, 11, 20, 1, 0, tzinfo=UTC))
    client = TestClient(host_with(("applydesk",))[0], follow_redirects=False)
    assert (
        "restored"
        in client.post(f"{LOBBY}/archived/restore", data={"id": "wa9juxbc2t"}).headers["location"]
    )
    home = client.get(f"{LOBBY}/wa9juxbc2t")
    assert "data-archived" not in home.text
    # And a change goes through again (cold read: not only the banner).
    reply = client.post(
        f"{LOBBY}/panel", data={"action": "add_tags", "id": "wa9juxbc2t", "tags": "Back"}
    )
    assert "tagged" in reply.headers["location"]


def test_an_archived_exercise_is_restored_before_it_is_deleted() -> None:
    """Cold read: read-only means Delete too; the spec says restore first."""
    _archive("n5wg8tjr3e", datetime(2026, 11, 20, 1, 0, tzinfo=UTC))
    client = TestClient(host_with(("applydesk",))[0], follow_redirects=False)
    reply = client.post(
        f"{LOBBY}/panel", data={"action": "delete", "id": "n5wg8tjr3e", "confirm": "yes"}
    )
    assert "archived_readonly" in reply.headers["location"]
    session = db.new_session()
    row = session.scalars(select(Exercise).where(Exercise.public_id == "n5wg8tjr3e")).one()
    session.close()
    assert row.deleted_at is None
