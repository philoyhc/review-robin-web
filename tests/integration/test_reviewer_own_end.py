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


def _submit_rae(make_client, db: Session, review_session: ReviewSession, comments: str = "fine"):  # noqa: ANN001, ANN202
    """Save a complete answer, then submit it, as Rae; returns her client."""
    rae = make_client(RAE)
    aid = _assignment_of(db, review_session, "rae@example.edu").id
    rae.post(
        f"/me/sessions/{review_session.public_id}/1/save",
        data=answer_form(
            db, {f"response[{aid}][rating]": "5", f"response[{aid}][comments]": comments}, page_n=1
        ),
        follow_redirects=False,
    )
    submitted = rae.post(f"/me/sessions/{review_session.public_id}/submit", follow_redirects=False)
    assert submitted.status_code == 303, submitted.status_code
    rows = db.execute(select(Response).where(Response.assignment_id == aid)).scalars().all()
    for row in rows:
        db.refresh(row)
    assert rows and all(row.submitted_at is not None for row in rows)
    return rae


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
    _submit_rae(make_client, db, review_session)


def test_the_extended_reviewer_recalls_and_clears(
    client: TestClient, db: Session, make_client
) -> None:
    """Recall and Clear take the same gate (`recall_allowed`,
    `require_accepting_responses`)."""
    review_session = _closed_with_rae_extended(client, db, "own-end-recall")
    rae = _submit_rae(make_client, db, review_session)
    recalled = rae.post(f"/me/sessions/{review_session.public_id}/recall", follow_redirects=False)
    assert recalled.status_code == 303
    aid = _assignment_of(db, review_session, "rae@example.edu").id
    rows = db.execute(select(Response).where(Response.assignment_id == aid)).scalars().all()
    for row in rows:
        db.refresh(row)
    assert rows and all(row.submitted_at is None for row in rows)
    cleared = rae.post(
        f"/me/sessions/{review_session.public_id}/clear",
        data=answer_form(db, {"confirm": "true"}),
        follow_redirects=False,
    )
    assert cleared.status_code == 303
    assert not _saved(db, review_session, "rae@example.edu")


def test_an_end_closed_session_opens_for_the_extended_reviewer(
    client: TestClient, db: Session, make_client
) -> None:
    """Closed by End passing (`observe_deadline` on the request), not by
    the operator: the extension still applies."""
    review_session = _ready_session(client, db, code="own-end-by-end")
    review_session.deadline = datetime.now(UTC) - timedelta(minutes=5)
    rae = db.execute(
        select(Reviewer).where(
            Reviewer.session_id == review_session.id, Reviewer.email == "rae@example.edu"
        )
    ).scalar_one()
    rae.end_at = datetime.now(UTC) + timedelta(hours=4)
    db.commit()
    assert _save(make_client, RAE, db, review_session).status_code != 403
    db.refresh(review_session)
    assert review_session.status == "expired"
    assert _saved(db, review_session, "rae@example.edu")
    assert _save(make_client, SAM, db, review_session).status_code == 403


def test_an_extension_before_the_sessions_end_does_not_count(
    client: TestClient, db: Session, make_client
) -> None:
    """One left over from an earlier run, before a later End, does not
    reopen anything (cold read, 20S rung 5)."""
    review_session = _closed_with_rae_extended(client, db, "own-end-stale", hours=24)
    review_session.deadline = datetime.now(UTC) + timedelta(hours=48)
    db.commit()
    assert _save(make_client, RAE, db, review_session).status_code == 403


def test_revert_keeps_the_extension(client: TestClient, db: Session) -> None:
    """Author's ruling (2026-12-05): revert to draft keeps `end_at`."""
    review_session = _closed_with_rae_extended(client, db, "own-end-revert")
    client.post(
        f"/operator/sessions/{review_session.public_id}/revert",
        data={"confirm": "true"},
        follow_redirects=False,
    )
    db.refresh(review_session)
    assert review_session.status == "draft"
    rae = db.execute(
        select(Reviewer).where(
            Reviewer.session_id == review_session.id, Reviewer.email == "rae@example.edu"
        )
    ).scalar_one()
    assert rae.end_at is not None


def test_the_dashboard_says_open_to_the_extended_reviewer(
    client: TestClient, db: Session, make_client
) -> None:
    _closed_with_rae_extended(client, db, "own-end-me")
    assert '<span class="pill pill-success">Open</span>' in make_client(RAE).get("/me").text
    assert '<span class="pill pill-success">Open</span>' not in make_client(SAM).get("/me").text


def test_a_passed_extension_names_the_reviewers_own_end(
    client: TestClient, db: Session, make_client
) -> None:
    review_session = _closed_with_rae_extended(client, db, "own-end-notice", hours=-1)
    review_session.deadline = datetime.now(UTC) - timedelta(hours=5)
    db.commit()
    resp = _save(make_client, RAE, db, review_session)
    assert resp.status_code == 403
    assert "Your extended deadline" in resp.text


def test_another_sessions_operator_cannot_reach_the_end_routes(
    client: TestClient, db: Session
) -> None:
    mine = _ready_session(client, db, code="own-end-scope-a")
    theirs = _ready_session(client, db, code="own-end-scope-b")
    other = db.execute(
        select(Reviewer).where(
            Reviewer.session_id == theirs.id, Reviewer.email == "rae@example.edu"
        )
    ).scalar_one()
    base = f"/operator/sessions/{mine.public_id}/invitations/reviewers/{other.id}"
    for tail in ("/end", "/end/remove", "/resend"):
        assert client.post(base + tail, data={"end_at": "2030-01-01 10:00"}).status_code == 404


def test_the_summary_and_its_csv_keep_the_extended_reviewers_answers(
    client: TestClient, db: Session, make_client
) -> None:
    """After a submit, the summary shows what the extended reviewer can
    still recall and edit, and its CSV carries it (Codex on #4382)."""
    review_session = _closed_with_rae_extended(client, db, "own-end-summary")
    rae = _submit_rae(make_client, db, review_session, comments="A distinctive answer")
    summary = rae.get(f"/me/sessions/{review_session.public_id}/summary").text
    assert "A distinctive answer" in summary
    csv = rae.get(f"/me/sessions/{review_session.public_id}/summary.csv")
    assert csv.status_code == 200 and "A distinctive answer" in csv.text


def test_the_banners_offset_is_taken_at_the_reviewers_end(
    client: TestClient, db: Session, make_client
) -> None:
    """Across a daylight-saving change, the banner's offset is the one in
    force at the reviewer's own End (Codex on #4382)."""
    review_session = _ready_session(client, db, code="own-end-dst")
    review_session.display_timezone = "America/New_York"
    review_session.deadline = datetime(2027, 3, 13, 17, 0, tzinfo=UTC)  # GMT-5
    db.commit()
    client.post(f"/operator/sessions/{review_session.public_id}/workflow/close")
    db.refresh(review_session)
    rae = db.execute(
        select(Reviewer).where(
            Reviewer.session_id == review_session.id, Reviewer.email == "rae@example.edu"
        )
    ).scalar_one()
    rae.end_at = datetime(2099, 3, 15, 17, 0, tzinfo=UTC)  # far ahead, in GMT-4
    db.commit()
    page = make_client(RAE).get(f"/me/sessions/{review_session.public_id}/1").text
    banner = page[page.index("data-rs-own-end") :]
    banner = banner[: banner.index("</span>")]
    assert "GMT-4" in banner and "GMT-5" not in banner
