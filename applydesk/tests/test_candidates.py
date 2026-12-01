"""Create dossiers' list (`candidates` in code; rulings 77, 83;
segments AD2C rung 9, AD2K; `applydesk/candidates.py`): entries added
through the search or a CSV, one dossier each, numbered per person; each
change audited; the item placed on one stage by Process's
Save."""

from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from applydesk import candidates, db, dossier_upload, people, stages
from applydesk.models import AuditEvent, Candidate, Person
from applydesk.tests._host import host_with

MODEL = "wa9juxbc2t"
LOBBY = "/applydesk/operator/exercises"


def _client() -> TestClient:
    return TestClient(host_with(("applydesk",))[0], follow_redirects=False)


def _post(client: TestClient, body: dict[str, Any]) -> Any:
    return client.post(f"{LOBBY}/{MODEL}/candidates", json=body)


def test_an_entry_a_dossier_numbered_per_person_and_no_revival() -> None:
    """Each add is an entry, titled Dossier n after the ones the person
    holds when no title is given; there is no most per person on Create
    dossiers (author, 2026-11-27); removing an entry and adding the person
    again makes a new one, not the old one back (ruling 83)."""
    session = db.new_session()
    try:
        ann = people.pending(session, "ann@example.edu", None)
        assert candidates.add(session, MODEL, ann, "search", None)
        assert candidates.add(session, MODEL, ann, "search", None)
        assert [c.title for c in candidates.listing(session, MODEL)] == ["Dossier 1", "Dossier 2"]
        assert candidates.full(session, MODEL) == frozenset()  # the search leaves no one out
        first = candidates.listing(session, MODEL)[0].id
        assert candidates.remove(session, MODEL, first, None)
        assert not candidates.remove(session, MODEL, first, None)
        assert candidates.add(session, MODEL, ann, "csv", None, title="Second project")
        assert session.scalar(select(func.count()).select_from(Candidate)) == 3  # a new entry
        assert first not in [c.id for c in candidates.listing(session, MODEL)]
        assert candidates.add_many(session, MODEL, ann, "search", None, 2) == 2
        assert [c.title for c in candidates.listing(session, MODEL)] == [
            "Dossier 2",
            "Second project",
            "Dossier 3",
            "Dossier 4",
        ]
        events = list(session.scalars(select(AuditEvent.event_type).order_by(AuditEvent.id)))
        assert events.count("candidate.added") == 5 and events.count("candidate.removed") == 1
        session.commit()
    finally:
        session.close()


def test_a_csv_row_a_dossier_with_its_title() -> None:
    session = db.new_session()
    try:
        text = (
            "Email,Title\neve@example.edu,Project A\neve@example.edu,Project B\neve@example.edu,\n"
        )
        done = dossier_upload.apply(session, MODEL, text, "upsert", None)
        assert (done.added, done.unchanged, done.removed) == (3, 0, 0)
        assert [c.title for c in candidates.listing(session, MODEL)] == [
            "Project A",
            "Project B",
            "Dossier 3",
        ]
        session.commit()
    finally:
        session.close()


def test_a_csv_with_a_bad_row_saves_nothing_and_a_good_one_matches() -> None:
    """Segment AD4G: a bad row refuses the file whole, listed back; a row
    without a title is *Dossier n* by its place among the person's rows,
    so it matches the entry the search made."""
    session = db.new_session()
    try:
        bob = people.pending(session, "bob@example.edu", None)
        candidates.add(session, MODEL, bob, "search", None)
        text = (
            "\ufeffName,EMAIL\n"
            "Ada Lovelace,ada@example.edu\n"
            ",bob@example.edu\n"
            "Not one,nobody\n"
            "Ada again,ADA@example.edu\n"
            "\n"
        )
        with pytest.raises(dossier_upload.BadRows) as refused:
            dossier_upload.apply(session, MODEL, text, "upsert", None)
        assert refused.value.rows == ("Row 4: “nobody” is not an email address.",)
        assert len(candidates.listing(session, MODEL)) == 1
        good = text.replace("Not one,nobody\n", "")
        done = dossier_upload.apply(session, MODEL, good, "upsert", None)
        assert (done.added, done.unchanged) == (2, 1)  # Ada twice is two dossiers
        ada = session.scalar(select(Person).where(Person.email_key == "ada@example.edu"))
        assert ada is not None and ada.display_name == "Ada Lovelace"
        session.commit()
    finally:
        session.close()


def test_a_csv_address_too_long_to_store_is_a_bad_row() -> None:
    """Codex on #4161: an address longer than a person row holds is listed
    back with the bad rows, refusing the file (segment AD4G)."""
    long = "a" * 315 + "@x.edu"  # 321 characters: matches the pattern, too long
    session = db.new_session()
    try:
        text = f"Email\n{long}\nok@example.edu\n"
        with pytest.raises(dossier_upload.BadRows) as refused:
            dossier_upload.apply(session, MODEL, text, "upsert", None)
        (row,) = refused.value.rows
        assert row.startswith("Row 2: “aaa") and "is not an email address" in row
        assert candidates.listing(session, MODEL) == ()
    finally:
        session.close()


def test_a_csv_field_past_the_parser_s_limit_refuses_the_file() -> None:
    """Codex on #4161: a field longer than ``csv``'s limit raises
    ``csv.Error``; the file is refused, its rows unsaved (segment AD4G)."""
    huge = "x" * 140_000
    session = db.new_session()
    try:
        text = f"Email,Name\nok@example.edu,Ok\nlate@example.edu,{huge}\nafter@example.edu,\n"
        with pytest.raises(dossier_upload.BadRows) as refused:
            dossier_upload.apply(session, MODEL, text, "upsert", None)
        assert refused.value.rows == ("Row 3 could not be read; the rows after it were not read.",)
    finally:
        session.close()


def test_a_csv_without_an_email_column_is_refused() -> None:
    session = db.new_session()
    try:
        with pytest.raises(candidates.Refused, match="Email column"):
            dossier_upload.apply(session, MODEL, "Name\nAda\n", "upsert", None)
    finally:
        session.close()


def test_the_routes_add_remove_and_upload() -> None:
    client = _client()
    session = db.new_session()
    try:
        cy = people.pending(session, "cy@example.edu", None)
        session.commit()
        cy_id = cy.id
    finally:
        session.close()
    found = client.get(f"{LOBBY}/{MODEL}/candidates/search", params={"q": "cy@ex"}).json()
    assert [p["id"] for p in found["on_record"]] == [cy_id]
    added = _post(client, {"action": "add", "person_id": cy_id})
    assert added.status_code == 200 and added.json()["said"] == "Added."
    assert [c["email"] for c in added.json()["candidates"]] == ["cy@example.edu"]
    # Anyone may be given more: still found, and Add with a count makes that
    # many, each numbered (author, 2026-11-27).
    again = client.get(f"{LOBBY}/{MODEL}/candidates/search", params={"q": "cy@ex"}).json()
    assert [p["id"] for p in again["on_record"]] == [cy_id]
    more = _post(client, {"action": "add", "person_id": cy_id, "count": 2})
    assert more.json()["said"] == "Added 2 dossiers."
    assert [c["title"] for c in more.json()["candidates"]] == [
        "Dossier 1",
        "Dossier 2",
        "Dossier 3",
    ]
    # Codex on #4265: a count that is not a whole number from 1 to 20 adds
    # nothing.
    for count in (2.5, "2", True, 0, 21):
        odd = _post(client, {"action": "add", "person_id": cy_id, "count": count})
        assert odd.status_code == 400 and "1 to 20" in odd.json()["error"], count
    refused = _post(client, {"action": "csv", "text": "Email\ndee@example.edu\nbad\n"})
    assert refused.status_code == 400 and len(refused.json()["bad"]) == 1  # segment AD4G
    upload = _post(client, {"action": "csv", "text": "Email\ndee@example.edu\n"})
    assert upload.status_code == 200
    assert upload.json()["said"].startswith("1 added. Directory: ")  # segment AD2Y
    entry = added.json()["candidates"][0]
    assert entry["person_id"] == cy_id and entry["title"] == "Dossier 1"
    removed = _post(client, {"action": "remove", "entry_id": entry["id"]})
    assert "dee@example.edu" in [c["email"] for c in removed.json()["candidates"]]
    assert len(removed.json()["candidates"]) == 3
    for bad in ({"action": "add"}, {"action": "nothing"}, {"action": "csv", "text": 3}):
        refused = _post(client, bad)
        assert refused.status_code == 400 and "malformed" in refused.json()["error"]


def test_process_places_candidates_on_one_stage() -> None:
    """The item's place is saved with Process; two stages holding it is
    ruling 77 broken, refused."""
    from applydesk.tests.test_new_exercise import _create, _post_process, _stage

    client = _client()
    # An exercise of its own: the samples' timelines are stored with
    # published stages (segment AD2H), which a save may not remove.
    made = _create(client)
    form = {"from": "", "to": "", "receipt": False, "reminder": False}
    # Create dossiers is a stage of its own, the first (segment AD2Z).
    sent = {
        "stages": [
            _stage("People", candidates=True),
            _stage("Applications", form=form),
            _stage("Review"),
        ]
    }
    saved = _post_process(client, made, sent)
    assert saved.status_code == 200, saved.text
    assert [st.candidates for st in stages.plan_of(made).stages] == [True, False, False]
    page = client.get(f"{LOBBY}/{made}/process").text
    assert (
        page.count('class="pc-item" data-item="candidates"') == 2
    )  # the stage's, and the template
    assert "Create dossiers (another stage holds Create dossiers)</option>" in page
    both = {
        "stages": [
            _stage("People", candidates=True),
            _stage("Review", candidates=True),
        ]
    }
    refused = _post_process(client, made, both)
    assert (
        refused.status_code == 400
        and "More than one stage holds Create dossiers" in refused.json()["error"]
    )


def test_dossiers_per_person_is_saved_with_process_and_refused_below_what_is_held() -> None:
    """Segment AD2K: set on the first stage's populating item, saved with
    Process, audited; lowering it below what someone holds names them."""
    from applydesk.tests.test_new_exercise import _create, _post_process, _stage

    client = _client()
    # An exercise of its own: the samples' timelines are stored with
    # published stages (segment AD2H), which a save may not remove.
    made = _create(client)
    page = client.get(f"{LOBBY}/{made}/process").text
    assert 'data-rel="per-person" value="1"' in page
    sent = {"stages": [_stage("People", candidates=True)], "per_person": 2}
    saved = _post_process(client, made, sent)
    assert saved.status_code == 200, saved.text
    session = db.new_session()
    try:
        assert candidates.per_person(session, made) == 2
        ann = people.pending(session, "ann@example.edu", None)
        ann.display_name = "Ann Lee"
        assert candidates.add(session, made, ann, "search", None)
        assert candidates.add(session, made, ann, "search", None)
        session.commit()
        kinds = list(session.scalars(select(AuditEvent.event_type)))
        assert "exercise.dossiers_per_person_set" in kinds
    finally:
        session.close()
    assert 'data-rel="per-person" value="2"' in client.get(f"{LOBBY}/{made}/process").text
    # Codex on #4265: Create dossiers' entries do not hold the Form's
    # maximum up, so lowering it below what someone was added is saved.
    lowered = _post_process(client, made, {**sent, "per_person": 1})
    assert lowered.status_code == 200, lowered.text
    for bad in (0, 21):
        refused = _post_process(client, made, {**sent, "per_person": bad})
        assert refused.status_code == 400 and "1 to 20" in refused.json()["error"]
    # Left out, it is unchanged.
    assert _post_process(client, made, {"stages": sent["stages"]}).status_code == 200


def test_the_search_names_a_directory_match_s_sign_in_too(monkeypatch: Any) -> None:
    """Codex on #4255: a directory match found by its sign-in name, when
    its address differs, carries that name so the typeahead can offer it."""
    from applydesk import allowlist
    from applydesk.directory import SearchResult
    from cordware.graph import DirectoryUser

    jane = DirectoryUser(
        id="o-9",
        display_name="Jane Tan",
        mail="jane.tan@example.edu",
        user_principal_name="e0123456@u.edu",
    )
    monkeypatch.setattr(allowlist, "search", lambda *a, **k: SearchResult((), (jane,)))
    found = _client().get(f"{LOBBY}/{MODEL}/candidates/search", params={"q": "e0123"}).json()
    assert found["directory"] == [
        {
            "object_id": "o-9",
            "name": "Jane Tan",
            "address": "jane.tan@example.edu",
            "upn": "e0123456@u.edu",
        }
    ]


def test_create_dossiers_is_first_and_a_form_follows_it() -> None:
    """Ruling 84 as amended (author, 2026-11-30): only the first stage
    offers Create dossiers, a Form after it or not; with Create dossiers
    first, a later stage still offers +Form, and no stage before it does."""
    from applydesk.tests.test_new_exercise import _create, _post_process, _stage

    client = _client()
    page = client.get(f"{LOBBY}/{MODEL}/process").text  # the model's first stage holds the Form
    assert "Create dossiers (Create dossiers is the first stage)</option>" in page
    made = _create(client)
    sent = {"stages": [_stage("People", candidates=True), _stage("Applications")]}
    assert _post_process(client, made, sent).status_code == 200
    page = client.get(f"{LOBBY}/{made}/process").text
    cards = page[page.index('id="pc-cards"') : page.index('<template id="pc-new-stage">')]
    # Either stage's Kind may be the Form, no other stage holding it
    # (segment AD2Z rung 7a).
    assert cards.count('<option value="form" data-label="Form">Form</option>') == 2
    moved = {"stages": [_stage("Applications"), _stage("People", candidates=True)]}
    refused = _post_process(client, made, moved)
    assert refused.status_code == 400
    assert "Create dossiers is the first stage." in refused.json()["error"]
