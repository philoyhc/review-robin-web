"""A reviewer's own End on the reviewer side (segment 20S rung 5).

Once an operator sets a reviewer's End on a closed session, that
reviewer alone saves, submits and recalls until it: the write gate, the
surface's banner and the Invitations table's note. Everyone else's view
of the session stays closed, and a release that starts ends it
(`guide/segment_20S_reviewer_end.md`)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.identity import AuthenticatedUser
from app.db.models import Response, Reviewer, ReviewSession

from ._answer_form import answer_form
from .test_reviewer_refused_writes import RAE, TYPED, _assignment_of, _ready_session

SAM = AuthenticatedUser(principal_id="sam-oid", email="sam@example.edu", name="Sam", provider="aad")


def _closed_with_rae_extended(
    client: TestClient, db: Session, code: str, *, hours: float = 24
) -> ReviewSession:
    review_session = _ready_session(client, db, code=code)
    client.post(f"/operator/sessions/{review_session.public_id}/workflow/close")
    db.refresh(review_session)
    assert review_session.status == "expired"
    rae = db.execute(
        select(Reviewer).where(
            Reviewer.session_id == review_session.id, Reviewer.email == "rae@example.edu"
        )
    ).scalar_one()
    rae.end_at = datetime.now(UTC) + timedelta(hours=hours)
    db.commit()
    return review_session


def _save(make_client, who: AuthenticatedUser, db: Session, review_session: ReviewSession):  # noqa: ANN001, ANN202
    aid = _assignment_of(db, review_session, who.email or "").id
    return make_client(who).post(
        f"/me/sessions/{review_session.public_id}/1/save",
        data=answer_form(db, {f"response[{aid}][comments]": TYPED}),
        follow_redirects=False,
    )


def _saved(db: Session, review_session: ReviewSession, email: str) -> bool:
    aid = _assignment_of(db, review_session, email).id
    return db.execute(select(Response).where(Response.assignment_id == aid)).first() is not None


def test_the_extended_reviewer_saves_in_the_closed_session(
    client: TestClient, db: Session, make_client
) -> None:
    review_session = _closed_with_rae_extended(client, db, "own-end-save")
    assert _save(make_client, RAE, db, review_session).status_code != 403
    assert _saved(db, review_session, "rae@example.edu")


def test_everyone_else_stays_closed(client: TestClient, db: Session, make_client) -> None:
    review_session = _closed_with_rae_extended(client, db, "own-end-others")
    assert _save(make_client, SAM, db, review_session).status_code == 403
    assert not _saved(db, review_session, "sam@example.edu")


def test_a_passed_own_end_closes_again(client: TestClient, db: Session, make_client) -> None:
    review_session = _closed_with_rae_extended(client, db, "own-end-passed", hours=-1)
    assert _save(make_client, RAE, db, review_session).status_code == 403
    assert not _saved(db, review_session, "rae@example.edu")


def test_a_release_that_starts_ends_the_extension(
    client: TestClient, db: Session, make_client
) -> None:
    review_session = _closed_with_rae_extended(client, db, "own-end-release")
    review_session.responses_release_at = datetime.now(UTC) - timedelta(minutes=1)
    db.commit()
    assert _save(make_client, RAE, db, review_session).status_code == 403


def test_the_surface_gives_the_reviewers_own_end(
    client: TestClient, db: Session, make_client
) -> None:
    review_session = _closed_with_rae_extended(client, db, "own-end-banner")
    rae_page = make_client(RAE).get(f"/me/sessions/{review_session.public_id}/1").text
    assert "data-rs-own-end" in rae_page and "extended for you" in rae_page
    sam_page = make_client(SAM).get(f"/me/sessions/{review_session.public_id}/1").text
    assert "data-rs-own-end" not in sam_page


def test_the_invitations_table_notes_a_running_own_end(client: TestClient, db: Session) -> None:
    review_session = _closed_with_rae_extended(client, db, "own-end-table")
    page = client.get(f"/operator/sessions/{review_session.public_id}/invitations").text
    assert page.count("data-own-end") == 1
    row = page[page.index("<strong>Rae</strong>") :]
    row = row[: row.index("</tr>")]
    assert "data-own-end" in row and "until " in row


def test_the_extended_reviewer_submits(client: TestClient, db: Session, make_client) -> None:
    review_session = _closed_with_rae_extended(client, db, "own-end-submit")
    aid = _assignment_of(db, review_session, "rae@example.edu").id
    resp = make_client(RAE).post(
        f"/me/sessions/{review_session.public_id}/submit?page=1",
        data=answer_form(db, {f"response[{aid}][comments]": TYPED}),
        follow_redirects=False,
    )
    assert resp.status_code != 403
    assert _saved(db, review_session, "rae@example.edu")
