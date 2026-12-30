"""The applicant's pages (segment AD4C rung 4): *Start an application*, the
draft drawn as a form from its version, *Save draft* and *Submit* posted
from the page, a refused submit redrawn with its problems, and *Select
people*'s typeahead; as the signed-in person (the local fake account)."""

from __future__ import annotations

import re
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.exc import OperationalError

from applydesk import db, local_seed, submissions
from applydesk.models import Application
from applydesk.tests._host import host_with

pytestmark = pytest.mark.usefixtures("applydesk_db")

HERE = "http://testserver"
POST: dict[str, str] = {}  # the host's client posts same-origin


@pytest.fixture
def open_form() -> str:
    """The local seed's open Form: published, open, anyone signed in;
    the local operator has not applied."""
    return next(m for m in local_seed.seed_local() if m.name == local_seed.OPEN_FORM).public_id


@pytest.fixture
def client() -> TestClient:
    return TestClient(host_with(("applydesk",))[0], follow_redirects=False)


def _start(client: TestClient, exercise: str) -> str:
    page = client.get(f"/applydesk/me/exercises/{exercise}").text
    assert "data-ap-start" in page and "Start an application" in page
    made = client.post(f"/applydesk/me/exercises/{exercise}/applications", headers=POST)
    assert made.status_code == 303
    return made.headers["location"]


def _keys(app_id: str) -> dict[str, str]:
    session = db.new_session()
    try:
        row = session.scalars(select(Application).where(Application.public_id == app_id)).one()
        return {c.label: c.key for c in submissions.cards(session, row) if c.kind == "field"}
    finally:
        session.close()


def _row(app_id: str) -> Application:
    session = db.new_session()
    try:
        return session.scalars(select(Application).where(Application.public_id == app_id)).one()
    finally:
        session.close()


def _mentor(exercise: str, pool: str) -> str:
    members = submissions.pool_members(exercise, pool)
    assert members
    return members[0][1]


def test_start_save_and_submit_from_the_page(client: TestClient, open_form: str) -> None:
    where = _start(client, open_form)
    app_id = where.rsplit("/", 1)[-1]
    page = client.get(where.removeprefix(HERE)).text
    keys = _keys(app_id)
    assert f'name="{keys["Project title"]}"' in page and "data-ap-form" in page
    # An optional choose-one can be cleared; a required one cannot (Codex on #4300).
    area = re.search(r'data-ap-q="' + keys["Area"] + r'".*?</div>', page, re.S)
    # A choose-one has Clear (shown by script); a required one no "No answer".
    assert area is not None and "data-ap-clear" in area.group(0)
    assert "data-ap-none" not in area.group(0)
    # The form keeps two columns of three; a long answer grows; people are pills.
    assert "hm-grid ap-grid" in page and "data-ap-side" in page
    assert "data-ap-grow" in page and "data-ap-tokens" in page
    # Without script, a saved people answer is the box's editable text (Codex on #4302).
    assert 'class="token"' not in page
    # Save draft keeps answers the browser would refuse (Codex on #4300).
    assert 'value="save" formnovalidate' in page
    assert 'name="revision" value="0"' in page
    # The lobby links it as a pill on the exercise's row (segment AD4H).
    lobby = client.get("/applydesk/me").text
    assert f'/applications/{app_id}" data-me-pill>' in lobby
    # Started again, the same draft: one per applicant.
    again = client.post(f"/applydesk/me/exercises/{open_form}/applications", headers=POST)
    assert again.headers["location"] == where
    saved = client.post(
        where.removeprefix(HERE),
        data={"action": "save", "revision": "0", keys["Project title"]: "Herb garden"},
        headers=POST,
    )
    assert saved.status_code == 303 and saved.headers["location"].endswith("said=saved")
    assert _row(app_id).answers == {keys["Project title"]: "Herb garden"}
    # A submit with Area missing is redrawn with the problem, kept a draft.
    refused = client.post(
        where.removeprefix(HERE),
        data={"action": "submit", "revision": "1", keys["Project title"]: "Herb garden"},
        headers=POST,
    )
    assert refused.status_code == 200
    assert re.search(
        r'data-ap-q="' + keys["Area"] + r'".*?An answer is required', refused.text, re.S
    )
    assert _row(app_id).state == "draft"
    pool = _mentor_pool(app_id)
    done = client.post(
        where.removeprefix(HERE),
        data={
            "action": "submit",
            "revision": "2",
            keys["Project title"]: "Herb garden",
            keys["Area"]: "Environment",
            keys["Weeks it will run"]: "6",
            keys["Mentor"]: _mentor(open_form, pool),
        },
        headers=POST,
    )
    assert done.status_code == 303 and done.headers["location"].endswith("said=submitted")
    assert _row(app_id).state == "submitted"
    read = client.get(done.headers["location"].removeprefix(HERE)).text
    assert "data-ap-form" not in read and "Herb garden" in read and "Submitted." in read


def test_one_s_applications_are_told_apart(client: TestClient, open_form: str) -> None:
    """Named by the form's title, numbered when there are several, each with
    when it came to its state, in the exercise's timezone (author, 2026-12-30)."""
    here = f"/applydesk/me/exercises/{open_form}"

    def listed() -> list[str]:
        """The Apply card's applications, as text."""
        page = client.get(here).text
        lines = re.findall(r'<p><a href="[^"]*/applications/.*?</p>', page, re.S)
        return [" ".join(re.sub(r"<[^>]+>", " ", line).split()) for line in lines]

    def dated(where: str, **at: object) -> None:
        session = db.new_session()
        row = session.scalars(
            select(Application).where(Application.public_id == where.rsplit("/", 1)[-1])
        ).one()
        for column, value in at.items():
            setattr(row, column, value)
        session.commit()
        session.close()

    first = _start(client, open_form)
    dated(first, started_at=datetime(2026, 12, 29, 1, 0, tzinfo=UTC))
    (alone,) = listed()
    title = alone.partition(" Draft ")[0]
    assert title and alone == f"{title} Draft · started 29 Dec 2026, 09:00"
    page = client.get(first.removeprefix(HERE)).text
    assert f"<h1>{title}</h1>" in page and f'aria-current="page">{title}</span>' in page

    # 17:05 UTC on the 29th is the 30th in Singapore.
    sent, gone = (datetime(2026, 12, 29, h, 5, tzinfo=UTC) for h in (6, 17))
    dated(first, state="submitted", submitted_at=sent)
    assert listed() == [f"{title} Submitted · 29 Dec 2026, 14:05"]
    dated(first, state="withdrawn", withdrawn_at=gone)
    second = _start(client, open_form)
    dated(second, started_at=datetime(2026, 12, 30, 2, 0, tzinfo=UTC))
    assert listed() == [
        f"{title} 1 Withdrawn · 30 Dec 2026, 01:05",
        f"{title} 2 Draft · started 30 Dec 2026, 10:00",
    ]
    page = client.get(second.removeprefix(HERE)).text
    assert f"<h1>{title} 2</h1>" in page and f'aria-current="page">{title} 2</span>' in page
    lobby = client.get("/applydesk/me").text
    assert f"{title} 1" in lobby and f"{title} 2" in lobby


def test_a_stale_page_is_refused(client: TestClient, open_form: str) -> None:
    where = _start(client, open_form).removeprefix(HERE)
    client.post(where, data={"action": "save", "revision": "0"}, headers=POST)
    stale = client.post(where, data={"action": "save", "revision": "0"}, headers=POST)
    assert stale.status_code == 409 and "Reload to see it" in stale.text


def test_a_post_from_elsewhere_is_refused(client: TestClient, open_form: str) -> None:
    made = client.post(
        f"/applydesk/me/exercises/{open_form}/applications",
        headers={"sec-fetch-site": "cross-site"},
    )
    assert made.status_code == 403


def test_someone_else_s_application_is_404(client: TestClient, open_form: str) -> None:
    session = db.new_session()
    try:
        theirs = session.scalars(select(Application.public_id).limit(1)).first()
    finally:
        session.close()
    assert theirs is not None
    answer = client.post(
        f"/applydesk/me/exercises/{open_form}/applications/{theirs}",
        data={"action": "save", "revision": "0"},
        headers=POST,
    )
    assert answer.status_code == 404


def test_the_typeahead_lists_a_panel_and_searches_the_institution(
    client: TestClient, open_form: str
) -> None:
    where = _start(client, open_form)
    pool = _mentor_pool(where.rsplit("/", 1)[-1])
    mentor = _mentor(open_form, pool)
    panel = client.get(
        f"/applydesk/me/exercises/{open_form}/people",
        params={"pool": pool, "q": mentor[:4]},
    ).json()
    assert any(p[1] == mentor for p in panel["people"])
    # Only a pool the published form's questions name (the cold read).
    other = client.get(
        f"/applydesk/me/exercises/{open_form}/people", params={"pool": "institution", "q": "arun"}
    )
    assert other.status_code == 404
    assert (
        client.get(
            f"/applydesk/me/exercises/{open_form}/people", params={"pool": "zz-none", "q": "ar"}
        ).status_code
        == 404
    )


def test_the_institution_is_the_directory_s_people_only() -> None:
    from cordware.graph import FakeDirectory

    found = submissions.pool_search("wa9juxbc2t", "institution", "jane", FakeDirectory())
    assert found and all(len(p) == 2 for p in found)
    assert submissions.pool_search("wa9juxbc2t", "institution", "j", FakeDirectory()) == []
    assert submissions.pool_search("wa9juxbc2t", "institution", "jane", None) == []


def test_a_stale_page_is_redrawn_from_what_is_saved(client: TestClient, open_form: str) -> None:
    where = _start(client, open_form).removeprefix(HERE)
    keys = _keys(where.rsplit("/", 1)[-1])
    title = keys["Project title"]
    client.post(where, data={"action": "save", "revision": "0", title: "Kept"}, headers=POST)
    stale = client.post(
        where, data={"action": "save", "revision": "0", title: "Overwritten"}, headers=POST
    )
    assert stale.status_code == 409
    assert 'value="Kept"' in stale.text and "Overwritten" not in stale.text
    assert 'name="revision" value="1"' in stale.text


def test_the_exercise_page_says_why_it_offers_no_start(client: TestClient, open_form: str) -> None:
    """The cold read: not admitted and not published say different things."""
    assert submissions.start_refusal(open_form, None) == "not_admitted"
    session = db.new_session()
    try:
        from applydesk.models import Exercise, FormVersion

        row = session.scalars(select(Exercise).where(Exercise.public_id == open_form)).one()
        # The applications' references first, then the versions (Postgres
        # holds the foreign key).
        for app in session.scalars(select(Application).where(Application.exercise_id == row.id)):
            app.form_version_id = None
        session.flush()
        for version in session.scalars(
            select(FormVersion).where(FormVersion.exercise_id == row.id)
        ):
            session.delete(version)  # a test's stand-in for a form never published
        session.commit()
    finally:
        session.close()
    page = client.get(f"/applydesk/me/exercises/{open_form}").text
    assert "the form is not published yet" in page and "data-ap-start" not in page


def _mentor_pool(app_id: str) -> str:
    session = db.new_session()
    try:
        row = session.scalars(select(Application).where(Application.public_id == app_id)).one()
        return next(c.pool for c in submissions.cards(session, row) if c.label == "Mentor")
    finally:
        session.close()


def test_the_typeahead_closes_with_the_form(client: TestClient, open_form: str) -> None:
    """Codex on #4300: once the form no longer takes answers (here closed
    on Home), its pools are not searched."""
    from applydesk import process_store

    pool = _mentor_pool(_start(client, open_form).rsplit("/", 1)[-1])
    session = db.new_session()
    try:
        process_store.move_form(session, open_form, "closed", True, None)
        session.commit()
    finally:
        session.close()
    closed = client.get(
        f"/applydesk/me/exercises/{open_form}/people", params={"pool": pool, "q": "a"}
    )
    assert closed.status_code == 404


def test_a_change_that_loses_a_race_says_so(
    client: TestClient, open_form: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """AP5: a start, save or withdrawal another change beat is said, not a
    500; any other database error stays one."""

    def busy(*_: object) -> None:
        raise OperationalError("UPDATE", {}, Exception("database is locked"))

    with monkeypatch.context() as patched:
        patched.setattr(submissions, "start", busy)
        got = client.post(f"/applydesk/me/exercises/{open_form}/applications", headers=POST)
        assert got.status_code == 303 and got.headers["location"].endswith("said=again")
        assert "Not started" in client.get(got.headers["location"].removeprefix(HERE)).text
    where = _start(client, open_form).removeprefix(HERE)
    with monkeypatch.context() as patched:
        patched.setattr(submissions, "save", busy)
        patched.setattr(submissions, "withdraw", busy)
        saved = client.post(where, data={"action": "save", "revision": "0"}, headers=POST)
        assert saved.status_code == 409 and "changed at the same moment" in saved.text
        key = _keys(where.rsplit("/", 1)[-1])["Project title"]
        # What was typed is kept, no newer save having won.
        typed = {"action": "save", "revision": "0", key: "Typed and kept"}
        assert "Typed and kept" in client.post(where, data=typed, headers=POST).text
        gone = client.post(f"{where}/withdraw", data={}, headers=POST)
        assert gone.status_code == 409 and "changed at the same moment" in gone.text

    def broken(*_: object) -> None:
        raise OperationalError("UPDATE", {}, Exception("disk I/O error"))

    monkeypatch.setattr(submissions, "save", broken)
    with pytest.raises(OperationalError):
        client.post(where, data={"action": "save", "revision": "0"}, headers=POST)


@pytest.mark.parametrize("revision", ["²", "9" * 5000, "-1", ""])
def test_a_malformed_revision_is_refused(client: TestClient, open_form: str, revision: str) -> None:
    where = _start(client, open_form).removeprefix(HERE)
    got = client.post(where, data={"action": "save", "revision": revision}, headers=POST)
    assert got.status_code == 400
