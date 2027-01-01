"""Every post that changes an exercise, sent while the exercise is being
closed, waits for the close and is then refused by it.

A route's own check that the exercise is open passes here, since the close
is not yet committed: only a save that takes the exercise's lock and asks
again under it can refuse. `test_postgres_locks.py` holds the first such
finds (Codex on #4552). The lock is Postgres's, so on SQLite only the list
is checked: a route added with neither a case nor a reason fails there. A
new action on a listed route does not, so add its case with it."""

from __future__ import annotations

import time
from collections.abc import Callable, Iterator
from concurrent.futures import Future, ThreadPoolExecutor
from datetime import UTC, datetime
from typing import Any, NamedTuple
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from applydesk import (
    candidates,
    cells,
    db,
    exercise_lock,
    exercises,
    form_store,
    invitees,
    local_seed,
    operators,
    pairs,
    panels_store,
    people,
    routes_admin,
    routes_me,
    routes_operator,
    rr_store,
    stages,
    standing,
    visibility,
    workflow,
)
from applydesk.models import Application, AuditEvent, Exercise, Person
from applydesk.tests._host import host_with
from applydesk.tests.test_changes import _details
from applydesk.tests.test_new_exercise import _stage
from cordware.identity import Identity
from cordware.settings import identity_settings

LOBBY = "/applydesk/operator/exercises"
ME = "/applydesk/me/exercises"
#: The published sample: its g3 is ready to be set up in Review Robin.
EX = "wa9juxbc2t"


class Post(NamedTuple):
    url: str
    json: Any = None
    data: dict[str, str] | None = None


def _json(path: str, body: dict[str, Any], public_id: str = EX) -> Post:
    return Post(f"{LOBBY}/{public_id}/{path}", json=body)


def _person(session: Session, name: str) -> Person:
    who = Identity(principal_id=f"o-{name}", email=f"{name}@x.edu", name=name, tenant_id="t")
    person = people.resolve(session, who)
    assert person is not None
    return person


def _team(session: Session, move: str, *, owner: bool = False, me: bool = False) -> Post:
    """An operator move on someone else's row, or on the viewer's own."""
    super_admin = operators.Actor(None, is_super_admin=True, platform=True)
    there = session.scalars(select(Exercise).where(Exercise.public_id == EX)).one()
    if me:
        identity = Identity(
            principal_id=identity_settings.fake_auth_principal_id,
            email=identity_settings.fake_auth_email,
            name="",
            tenant_id=identity_settings.fake_auth_tenant_id,
        )
        person = people.resolve(session, identity)
        assert person is not None
    else:
        person = _person(session, "ben")
    if not operators.may_operate(person):
        operators.admit(session, super_admin, person)
    now = dict(operators.current_operators(session, there))
    if move != "add" and person not in now:
        operators.add_operator(session, there, super_admin, person)
    if owner and not now.get(person):
        operators.make_owner(session, there, super_admin, person)
    if me:  # beside another Owner, so the move would leave the exercise one
        _team(session, "remove", owner=True)
        if move == "leave" and now.get(person):
            operators.demote_owner(session, there, super_admin, person)
    if move == "add":
        return Post(f"{LOBBY}/{EX}/operators/add", data={"person_id": str(person.id)})
    return Post(f"{LOBBY}/{EX}/operators/{person.id}/{move}", data={})


def _email(client: TestClient, session: Session) -> Post:
    owed = workflow.emails(EX)[0]
    held = {"item": owed.item, "audience": owed.audience, "name": owed.name}
    _, _, version = workflow.template_text(EX, owed)
    now = {"revision": workflow.process_revision(EX), "version": version}
    return _json("emails", {**held, **now, "subject": "News", "body": "Dear all,"})


def _panels(client: TestClient, session: Session) -> Post:
    readers = {"key": "made-1", "name": "Readers"}
    ann = {"name": "Ann", "email": "ann@x.edu", "note": "", "panels": ["made-1"]}
    now = panels_store.revision(EX)
    return _json("panels", {"revision": now, "panels": [readers], "people": [ann]})


def _cell(client: TestClient, session: Session) -> Post:
    row = stages.plan_of(EX).rows[0].dossier.key
    change = {"row": row, "key": "o2", "value": "Selected", "how": "hand"}
    return _json("dossiers/cells", {"revision": cells.revision(EX), "cells": [change]})


def _rr(client: TestClient, session: Session) -> Post:
    now = rr_store.card(EX, "g3").revision
    sent = {"step": "set_up", "revision": now, "name": "RA interviews", "code": f"{EX}-g3"}
    return _json("evaluations/g3/rr", sent)


def _rr_answer(client: TestClient, session: Session) -> Post:
    up = _rr(client, session)
    transfer = client.post(up.url, json=up.json).json()["pending"]["transfer"]
    return _json("evaluations/g3/rr/answer", {"transfer": transfer, "answer": "created"})


def _entry(svc: Any, path: str) -> Callable[[TestClient, Session], Post]:
    """Removing someone from Create dossiers' list, or the Form's."""

    def build(client: TestClient, session: Session) -> Post:
        svc.add(session, EX, _person(session, "cal"), "search", None)
        session.commit()
        entry = next(r for r in svc.listing(session, EX) if r.email == "cal@x.edu")
        return _json(path, {"action": "remove", "entry_id": entry.id})

    return build


def _add(path: str) -> Callable[[TestClient, Session], Post]:
    return lambda _, s: _json(path, {"action": "add", "person_id": _person(s, "cal").id})


def _csv(path: str) -> Callable[[TestClient, Session], Post]:
    return lambda _, s: _json(path, {"action": "csv", "text": "Email\ncal@x.edu\n"})


def _tag(session: Session) -> str:
    there = session.scalars(select(Exercise).where(Exercise.public_id == EX)).one()
    exercises.retag(session, [EX], ["old"], None, add=True)
    return exercises.tags_of(session, there)[-1]


def _redraft(client: TestClient, session: Session) -> Post:
    name = session.scalars(
        select(Application.public_id)
        .join(Exercise, Exercise.id == Application.exercise_id)
        .where(Exercise.public_id == _open(), Application.state == "submitted")
    ).first()
    return _json("dossiers/redraft", {"applications": [name], "reason": ""}, _open())


def _open() -> str:
    """The local seed's open Form, which applicants write to."""
    made = local_seed.seed_local()
    return next(m for m in made if m.name == local_seed.OPEN_FORM).public_id


def _application(action: str) -> Callable[[TestClient, Session], Post]:
    """The viewer's own application, to be saved or, once submitted, withdrawn."""

    def build(client: TestClient, session: Session) -> Post:
        started = client.post(f"{ME}/{_open()}/applications").headers["location"]
        if action == "save":
            return Post(started, data={"revision": "0", "action": "save"})
        row = session.scalars(
            select(Application).where(Application.public_id == started.rsplit("/", 1)[1])
        ).one()
        row.state = "submitted"
        return Post(f"{started}/withdraw", data={"reason": ""})

    return build


#: Each route that changes an exercise, by name (with an action where more
#: than one is raced), and a post that would succeed were the exercise not
#: closing. Not raced: actions sharing a raced one's code, *Duplicate settings
#: only*, which makes another exercise, and archive and delete, which a close
#: does not refuse.
RACED: dict[str, Callable[[TestClient, Session], Post]] = {
    "applydesk_exercise_form_save": lambda c, s: _json(
        "form",
        {"revision": form_store.revision(EX), "title": "T", "description": "", "cards": []},
    ),
    "applydesk_exercise_process_save": lambda c, s: _json(
        "process", {"revision": workflow.process_revision(EX), "stages": [_stage()]}
    ),
    "applydesk_candidates_change:add": _add("candidates"),
    "applydesk_candidates_change:csv": _csv("candidates"),
    "applydesk_candidates_change:remove": _entry(candidates, "candidates"),
    "applydesk_invitees_change:add": _add("invitees"),
    "applydesk_invitees_change:csv": _csv("invitees"),
    "applydesk_invitees_change:remove": _entry(invitees, "invitees"),
    "applydesk_dossiers_redraft": _redraft,
    "applydesk_dossiers_cells": _cell,
    "applydesk_exercise_panels_save": _panels,
    "applydesk_exercise_email_save": _email,
    "applydesk_exercise_visibility_save": lambda c, s: _json(
        "visibility",
        {"revision": visibility.revision(EX), "items": {}, "modes": {}, "ceilings": {}},
    ),
    "applydesk_exercise_details": lambda c, s: _json("details", _details(EX, name="Renamed")),
    "applydesk_form_move": lambda c, s: Post(f"{LOBBY}/{EX}/form/move", data={"to": "closed"}),
    "applydesk_close": lambda c, s: Post(
        f"{LOBBY}/{EX}/close", data={"anyway": "1", "reason": "Merged"}
    ),
    "applydesk_operators_add": lambda c, s: _team(s, "add"),
    "applydesk_operators_remove": lambda c, s: _team(s, "remove"),
    "applydesk_operators_owner": lambda c, s: _team(s, "owner"),
    "applydesk_operators_make_owner": lambda c, s: _team(s, "make-owner"),
    "applydesk_operators_demote": lambda c, s: _team(s, "demote", owner=True),
    "applydesk_operators_step_down": lambda c, s: _team(s, "step-down", owner=True, me=True),
    "applydesk_operators_leave": lambda c, s: _team(s, "leave", me=True),
    "applydesk_gate_pairs": lambda c, s: _json(
        "evaluations/g3/pairs", {"op": "approve", "revision": pairs.revision(EX, "g3")}
    ),
    "applydesk_gate_rr": _rr,
    "applydesk_gate_rr_answer": _rr_answer,
    "applydesk_gate_mail": lambda c, s: _json(
        "evaluations/g3/mail", {"kind": "gate-invite", "mark": 0}
    ),
    "applydesk_exercises_panel:save": lambda c, s: Post(
        f"{LOBBY}/panel",
        data={
            "action": "save",
            "id": EX,
            "name": "Renamed",
            "code": "",
            "tags": "",
            "revision": str(_details(EX)["revision"]),
        },
    ),
    "applydesk_exercises_panel:add_tags": lambda c, s: Post(
        f"{LOBBY}/panel", data={"action": "add_tags", "id": EX, "tags": "new"}
    ),
    "applydesk_exercises_panel:remove_tags": lambda c, s: Post(
        f"{LOBBY}/panel", data={"action": "remove_tags", "id": EX, "tags": _tag(s)}
    ),
    "applydesk_me_start": lambda c, s: Post(f"{ME}/{_open()}/applications", data={}),
    "applydesk_me_application_save": _application("save"),
    "applydesk_me_application_withdraw": _application("withdraw"),
}

#: Every other route that takes a post, and why a close need not refuse it.
NOT_REFUSED = {
    "applydesk_process_problems": "changes nothing",
    "applydesk_dossiers_proposal": "changes nothing",
    "applydesk_panels_lookup": "changes nothing",
    "applydesk_panels_recheck": "raced in test_postgres_locks.py",
    "applydesk_reopen": "what follows a close",
    "applydesk_changes": "a close is itself a change people are told of (AD7B)",
    "applydesk_timeline_post": "there may be more to say after a close (AD7B)",
    "applydesk_timeline_down": "what is posted may still be taken down (AD7B)",
    "applydesk_messages_again": "a closed exercise's emails still go (AD7B)",
    "applydesk_exercises_restore": "of an archived exercise, which nobody closes",
    "applydesk_exercise_new": "makes another exercise",
    "applydesk_admin_manage": "adopts a closed exercise too",
    "applydesk_admin_bulk": "the operator list's",
    "applydesk_admin_admit": "the operator list's",
}


def test_every_post_is_raced_or_says_why_not() -> None:
    posts = {
        route.name
        for module in (routes_operator, routes_me, routes_admin)
        for route in module.router.routes
        if isinstance(route, APIRoute) and "POST" in (route.methods or ())
    }
    raced = {name.split(":")[0] for name in RACED}
    assert raced | set(NOT_REFUSED) == posts
    assert not raced & set(NOT_REFUSED)


def _said(reply: Any) -> str:
    """What the post answered: its page's words, or its redirect's key."""
    if "location" in reply.headers:
        asked = parse_qs(urlsplit(reply.headers["location"]).query)
        return next((v[0] for k, v in asked.items() if k.endswith("said")), "")
    if reply.headers["content-type"].startswith("application/json"):
        return str(reply.json().get("error", reply.json()))
    return reply.text


def _refused(post: Post, said: str) -> bool:
    """``said`` is the close's refusal. An applicant is told in words of
    their own; ``closed`` anywhere else is what a close that worked says."""
    if post.url.startswith(ME):
        return any(w in said for w in ("Applications are closed.", "This exercise is closed, so"))
    return standing.CLOSED.message in said or said in (standing.CLOSED.key, "closed_already")


@pytest.fixture
def session(applydesk_db: None) -> Iterator[Session]:
    if db.engine().dialect.name != "postgresql":
        pytest.skip("row locks: Postgres only (TEST_DATABASE_URL, ci-postgres)")
    s = db.new_session()
    yield s
    s.close()


def _wait_until_waiting(session: Session, sending: Future[Any]) -> None:
    """Returns once some connection waits on ``session``'s; fails after 10 s,
    or at once with what the post answered when it ends without waiting."""
    waits = text(
        "SELECT count(*) > 0 FROM pg_locks"
        " WHERE NOT granted AND pg_backend_pid() = ANY(pg_blocking_pids(pid))"
    )
    until = time.monotonic() + 10
    while not session.scalar(waits):
        if sending.done():
            reply = sending.result()  # raises what it raised
            pytest.fail(f"the post did not wait: {reply.status_code} {_said(reply)}")
        assert time.monotonic() < until, "the post never waited"
        time.sleep(0.02)


def _sent_during(session: Session, client: TestClient, post: Post, public_id: str, at: str) -> Any:
    """What ``post`` answers, sent while a close or a delete (the column
    ``at``) is not yet committed; nothing it did may be kept."""

    def events() -> list[int]:
        return list(session.scalars(select(AuditEvent.id)))

    before = events()
    moving = exercise_lock.take(session, public_id)
    assert moving is not None
    setattr(moving, at, datetime.now(UTC))
    session.flush()
    with ThreadPoolExecutor(1) as pool:
        sending = pool.submit(client.post, post.url, json=post.json, data=post.data)
        try:
            _wait_until_waiting(session, sending)
        finally:
            session.commit()  # which the post then sees
        reply = sending.result(timeout=20)
    assert events() == before, (
        f"something was audited, so kept: {reply.status_code} {_said(reply)[:300]}"
    )
    return reply


def test_a_save_sent_during_a_delete_keeps_nothing(session: Session) -> None:
    """It could keep a picture the delete did not see."""
    client = TestClient(host_with(("applydesk",))[0], follow_redirects=False)
    post = _application("save")(client, session)
    session.commit()
    reply = _sent_during(session, client, post, _open(), "deleted_at")
    assert "location" not in reply.headers, _said(reply)


@pytest.mark.parametrize("name", list(RACED))
def test_a_post_sent_during_a_close_waits_and_is_refused(
    session: Session, name: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    # g3 as a gate Review Robin holds, so its answer has something to answer.
    monkeypatch.setattr(rr_store, "simulated", lambda public_id: False)
    client = TestClient(host_with(("applydesk",))[0], follow_redirects=False)
    client.get(LOBBY)  # the viewer signed in, and on record
    post = RACED[name](client, session)
    session.commit()
    public_id = EX if f"/{EX}" in post.url or "panel" in post.url else _open()

    reply = _sent_during(session, client, post, public_id, "closed_at")
    said = _said(reply)
    if post.url.startswith(ME) and "location" in reply.headers:
        said = routes_me.START_SAID.get(said, said)
    assert _refused(post, said), f"{reply.status_code} {said[:300]}"
