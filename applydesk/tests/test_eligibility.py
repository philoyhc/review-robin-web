"""Who may apply (segment AD4A; ruling 84): `eligibility.may_apply` follows
the Form's *Who may apply* as stored: anyone signed in, the invite list, or
the people Create dossiers holds a dossier for."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from sqlalchemy import select

from applydesk import candidates, db, eligibility, exercises, invitees, operators, people
from applydesk.models import Exercise, Person
from applydesk.models import Stage as StageRow

pytestmark = pytest.mark.usefixtures("applydesk_db")


def _exercise(eligibility_: str | None = None, *, create_dossiers: bool = False) -> str:
    session = db.new_session()
    owner = session.scalars(select(Person).where(Person.may_operate)).first()
    assert owner is not None
    made = exercises.make(session, operators.Actor(owner), "Who may apply")
    row = session.scalars(select(Exercise).where(Exercise.public_id == made.public_id)).one()
    row.eligibility = eligibility_
    session.add(
        StageRow(
            exercise_id=row.id,
            key="s1",
            position=1,
            kind="candidates" if create_dossiers else "form",
        )
    )
    if create_dossiers:
        session.add(StageRow(exercise_id=row.id, key="s2", position=2, kind="form"))
    session.commit()
    public_id = row.public_id
    session.close()
    return public_id


def _why(public_id: str, address: str | None) -> str | None:
    session = db.new_session()
    try:
        row = session.scalars(select(Exercise).where(Exercise.public_id == public_id)).one()
        person = people.pending(session, address, None) if address else None
        return eligibility.may_apply(session, row, person)
    finally:
        session.rollback()
        session.close()


def _add(public_id: str, address: str, svc: object) -> None:
    """Put ``address`` on the invite list or Create dossiers' entries."""
    session = db.new_session()
    # The person on record (bound, as the fake identity is), else pending.
    person = session.scalars(
        select(Person).where(Person.email_key == address).order_by(Person.id)
    ).first() or people.pending(session, address, None)
    if svc is invitees:
        invitees.add(session, public_id, person, "search", None)
    else:
        candidates.add(session, public_id, person, "search", None)
    session.commit()
    session.close()


@pytest.mark.parametrize("stored", ["open", None])
def test_anyone_signed_in_may_apply(stored: str | None) -> None:
    ex = _exercise(stored)
    assert _why(ex, "ann@example.edu") == "open"


def test_no_one_signed_in_may_not() -> None:
    assert _why(_exercise("open"), None) is None


def test_invitees_only_the_invited_and_not_once_removed() -> None:
    ex = _exercise("invitation")
    _add(ex, "ann@example.edu", invitees)
    assert _why(ex, "ann@example.edu") == "invited"
    assert _why(ex, "bob@example.edu") is None
    session = db.new_session()
    entry = invitees.listing(session, ex)[0].id
    invitees.remove(session, ex, entry, None)
    session.commit()
    session.close()
    assert _why(ex, "ann@example.edu") is None


def test_create_dossiers_admits_the_people_it_holds_dossiers_for() -> None:
    """With Create dossiers on the timeline the Form writes to its dossiers
    (ruling 83), whatever the stored eligibility says."""
    ex = _exercise("invitation", create_dossiers=True)
    _add(ex, "ann@example.edu", candidates)
    assert _why(ex, "ann@example.edu") == "dossier"
    assert _why(ex, "bob@example.edu") is None
    session = db.new_session()
    candidates.remove(session, ex, candidates.listing(session, ex)[0].id, None)
    session.commit()
    session.close()
    assert _why(ex, "ann@example.edu") is None


def test_an_archived_exercise_admits_no_one() -> None:
    ex = _exercise("open")
    session = db.new_session()
    row = session.scalars(select(Exercise).where(Exercise.public_id == ex)).one()
    row.archived_at = datetime.now(UTC)
    session.commit()
    session.close()
    assert _why(ex, "ann@example.edu") is None


def test_open_to_me_lists_only_what_admits_the_viewer() -> None:
    """Segment AD4A: the User Lobby's *Open to me* follows *Who may apply*:
    an invitation-only exercise shows, chipped, once the viewer (the fake
    identity, admin@example.edu) is invited."""
    from fastapi.testclient import TestClient

    from applydesk.tests._host import host_with

    ex = _exercise("invitation")
    session = db.new_session()
    row = session.scalars(select(Exercise).where(Exercise.public_id == ex)).one()
    row.name = "Invited Fellowship"
    row.process_revision = 1  # saved by Process, so its stages are read
    for stage in session.scalars(select(StageRow).where(StageRow.exercise_id == row.id)):
        stage.status = "published"
    session.commit()
    session.close()
    client = TestClient(host_with(("applydesk",))[0])
    assert "Invited Fellowship" not in client.get("/applydesk/me").text
    _add(ex, "admin@example.edu", invitees)
    lobby = client.get("/applydesk/me").text
    shown = lobby[lobby.index("Invited Fellowship") :]
    assert "data-me-pill" in shown[: shown.index("</tr>")]


def _publish(public_id: str, name: str) -> None:
    session = db.new_session()
    row = session.scalars(select(Exercise).where(Exercise.public_id == public_id)).one()
    row.name = name
    row.process_revision = 1
    for stage in session.scalars(select(StageRow).where(StageRow.exercise_id == row.id)):
        stage.status = "published"
    session.commit()
    session.close()


def test_the_lobby_reads_the_stored_form_state() -> None:
    """Codex on #4273: an exercise made with New exercise says
    Applications open or closed as its form is stored, not by the
    placeholder's flag."""
    from fastapi.testclient import TestClient

    from applydesk.tests._host import host_with

    ex = _exercise("invitation")
    session = db.new_session()
    row = session.scalars(select(Exercise).where(Exercise.public_id == ex)).one()
    row.name = "Stored Form"
    row.process_revision = 1
    for stage in session.scalars(select(StageRow).where(StageRow.exercise_id == row.id)):
        stage.status = "published"
        stage.form_state = "closed"
    session.commit()
    session.close()
    client = TestClient(host_with(("applydesk",))[0])
    _add(ex, "admin@example.edu", invitees)
    # Invited, so listed (segment AD4H); its form stored closed, so the
    # pill says Closed.
    lobby = client.get("/applydesk/me").text
    shown = lobby[lobby.index("Stored Form") :]
    shown = shown[: shown.index("</tr>")]
    assert "· Closed</span>" in shown
    page = client.get(f"/applydesk/me/exercises/{ex}").text
    assert "Start an application" not in page
    assert "Applications have closed." in page
    # FA1: never opened is not closed, as the lobby has it.
    session = db.new_session()
    held = session.scalars(select(StageRow).where(StageRow.exercise_id == row.id))
    for stage in held:
        stage.form_state = "draft"
    session.commit()
    session.close()
    page = client.get(f"/applydesk/me/exercises/{ex}").text
    assert "Applications have not opened yet." in page and "have closed" not in page


def test_the_lobby_hides_drafts_archived_and_what_does_not_admit() -> None:
    """Cold read (AD4A): an exercise made with New exercise shows once
    published and open to all; a draft, an archived one, and one whose
    Form does not admit the viewer do not, nor does its page answer. Archiving is read from the row,
    as its state reads Draft whatever is stored (Codex on #4273)."""
    from fastapi.testclient import TestClient

    from applydesk.tests._host import host_with

    client = TestClient(host_with(("applydesk",))[0])
    open_ex = _exercise("open")
    _publish(open_ex, "Open Bursary")
    draft = _exercise("open")
    invited_only = _exercise("invitation")
    _publish(invited_only, "Closed Circle")
    lobby = client.get("/applydesk/me").text
    # An open call is reached by its link, not listed (segment AD4H).
    assert "Open Bursary" not in lobby and "Closed Circle" not in lobby
    assert client.get(f"/applydesk/me/exercises/{open_ex}").status_code == 200
    assert client.get(f"/applydesk/me/exercises/{draft}").status_code == 404
    assert client.get(f"/applydesk/me/exercises/{invited_only}").status_code == 404
    session = db.new_session()
    row = session.scalars(select(Exercise).where(Exercise.public_id == open_ex)).one()
    row.archived_at = datetime.now(UTC)
    session.commit()
    session.close()
    assert "Open Bursary" not in client.get("/applydesk/me").text
    assert client.get(f"/applydesk/me/exercises/{open_ex}").status_code == 404


def test_a_dossier_held_shows_its_chip() -> None:
    from fastapi.testclient import TestClient

    from applydesk.tests._host import host_with

    ex = _exercise(None, create_dossiers=True)
    _publish(ex, "Held For You")
    client = TestClient(host_with(("applydesk",))[0])
    assert "Held For You" not in client.get("/applydesk/me").text
    _add(ex, "admin@example.edu", candidates)
    lobby = client.get("/applydesk/me").text
    shown = lobby[lobby.index("Held For You") :]
    assert "data-me-pill" in shown[: shown.index("</tr>")]


def test_a_retired_create_dossiers_stage_falls_back_to_the_stored_choice() -> None:
    ex = _exercise("open", create_dossiers=True)
    assert _why(ex, "ann@example.edu") is None
    session = db.new_session()
    row = session.scalars(select(Exercise).where(Exercise.public_id == ex)).one()
    for stage in session.scalars(select(StageRow).where(StageRow.exercise_id == row.id)):
        if stage.kind == "candidates":
            stage.retired_at = datetime.now(UTC)
    session.commit()
    session.close()
    assert _why(ex, "ann@example.edu") == "open"


def test_an_unbound_identity_is_no_one() -> None:
    from applydesk import participant
    from cordware.identity import Identity

    unbound = Identity(name="Nobody", email="nobody@example.edu", principal_id=None, tenant_id=None)
    assert participant.signed_in(unbound) is None
    assert participant.lobby(None, ()) == ((), ())
