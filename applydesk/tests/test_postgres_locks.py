"""The row locks AD2O's moves rely on, which SQLite cannot show (AD-128,
segment AD2C): on Postgres, while one session holds an exercise's lock, a
second session's ownership move or Revoke waits on it. Each wait is cut
short by a ``lock_timeout``, so the test sees the block rather than hangs.
Two of one person's submits sent at once are run through to their end
instead (segment AD4D): the second waits, then finds the maximum reached.
So is an application written, or a people list rechecked, while its
exercise is being closed (AD3), and an email two servers' clocks claim at
once is sent by one (AD7B).
Skipped on SQLite, where the whole file is the lock."""

from __future__ import annotations

import json
import time
from collections.abc import Callable, Iterator
from concurrent.futures import Future, ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any, cast

import pytest
from sqlalchemy import text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from applydesk import (
    candidates,
    db,
    directory_check,
    exercise_lock,
    ids,
    invitees,
    mail_clock,
    operators,
    people,
    routes_operator,
    standing,
    submissions,
)
from applydesk.models import Application, Exercise, Message, Person
from applydesk.operators import Actor
from applydesk.tests.test_submissions import _anyone, _applicant, _exercise, _keys, _valid
from applydesk.tests.test_submissions import open_form as open_form  # the fixture
from cordware.app_mail import FakeAppMailer
from cordware.identity import Identity

pytestmark = pytest.mark.usefixtures("unseeded")

SUPER = Actor(person=None, is_super_admin=True, platform=True)


@pytest.fixture
def session(applydesk_db: None) -> Iterator[Session]:
    if db.engine().dialect.name != "postgresql":
        pytest.skip("row locks: Postgres only (TEST_DATABASE_URL, ci-postgres)")
    s = db.new_session()
    yield s
    s.close()


def _person(session: Session, oid: str) -> Person:
    person = people.resolve(
        session, Identity(principal_id=oid, email=f"{oid}@x.edu", name=oid, tenant_id="t")
    )
    assert person is not None
    operators.admit(session, SUPER, person)
    session.flush()
    return person


def _blocked_by_the_lock(
    holder: Session, exercise: Exercise, move: Callable[[Session], None]
) -> None:
    """``move(other, exercise_there, ...)`` run in a second session while
    ``holder`` holds the exercise's row lock: it must wait, so it times out."""
    operators._lock(holder, exercise)
    other = db.new_session()
    try:
        other.execute(text("SET lock_timeout = '300ms'"))
        with pytest.raises(OperationalError, match="lock timeout"):
            move(other)
    finally:
        other.rollback()
        other.close()
        holder.rollback()


def test_a_step_down_waits_on_the_exercise_lock(session: Session) -> None:
    ann, ben = _person(session, "ann"), _person(session, "ben")
    exercise = operators.create_exercise(session, Actor(ann), "ex0000lck1")
    operators.add_operator(session, exercise, Actor(ann), ben)
    operators.make_owner(session, exercise, Actor(ann), ben)
    session.commit()
    ids = (exercise.id, ann.id)

    def step_down(other: Session) -> None:
        there = other.get(Exercise, ids[0])
        me = other.get(Person, ids[1])
        assert there is not None and me is not None
        operators.demote_owner(other, there, Actor(me), me)

    _blocked_by_the_lock(session, exercise, step_down)


def test_revoke_waits_on_the_lock_of_an_exercise_it_owns(session: Session) -> None:
    """Revoke locks each live exercise the person owns before counting its
    Owners (AD2O, Codex on #4145)."""
    ann, ben = _person(session, "ann"), _person(session, "ben")
    exercise = operators.create_exercise(session, Actor(ann), "ex0000lck2")
    operators.add_operator(session, exercise, Actor(ann), ben)
    operators.make_owner(session, exercise, Actor(ann), ben)
    session.commit()
    ben_id = ben.id

    def revoke(other: Session) -> None:
        target = other.get(Person, ben_id)
        assert target is not None
        operators.revoke(other, SUPER, target)

    _blocked_by_the_lock(session, exercise, revoke)


def _wait_until_blocked(session: Session, pid: int, sending: Future[str]) -> None:
    """Returns once the backend ``pid``, running ``sending``, waits on a
    lock; fails after 10 s, or at once when it ends without waiting."""
    waits = text("SELECT cardinality(pg_blocking_pids(:pid)) > 0")
    until = time.monotonic() + 10
    while not session.scalar(waits, {"pid": pid}):
        ended = sending.result() if sending.done() else None  # raises what it raised
        assert ended is None, f"the second submit did not wait: {ended}"
        assert time.monotonic() < until, "the second submit never waited"
        time.sleep(0.02)


def test_two_submits_at_once_make_no_more_than_the_maximum(
    session: Session, open_form: str
) -> None:
    """*Max dossiers per person* 1, and two drafts of one person submitted
    together (AD4D). The pages allow one draft at a time, so the second is
    made here. The first submit is not yet committed when the second is
    sent; the second waits for it, then is refused and stays a draft."""
    exercise = _exercise(session, open_form)
    exercise.dossiers_per_person = 1
    person = _applicant(session)
    first = submissions.start(session, exercise, person)
    second = Application(
        public_id=ids.generate_public_id(),
        exercise_id=exercise.id,
        person_id=person.id,
        name=first.name,
        title="",
        state="draft",
        form_version_id=first.form_version_id,
        answers={},
        revision=0,
    )
    session.add(second)
    session.commit()
    sent = _valid(_keys(session, first))
    exercise_id, person_id, second_id = exercise.id, person.id, second.id

    other = db.new_session()
    pid = other.scalar(text("SELECT pg_backend_pid()"))
    assert pid is not None

    def submit_second() -> str:
        there = other.get(Exercise, exercise_id)
        me = other.get(Person, person_id)
        draft = other.get(Application, second_id)
        assert there is not None and me is not None and draft is not None
        try:
            submissions.submit(other, there, draft, me, sent, 0, _anyone)
        except submissions.Refused as refused:
            other.commit()  # as the route does, keeping the save
            return refused.key
        other.commit()
        return "submitted"

    try:
        with ThreadPoolExecutor(max_workers=1) as pool:
            try:
                assert submissions.submit(session, exercise, first, person, sent, 0, _anyone) == {}
                sending = pool.submit(submit_second)
                _wait_until_blocked(session, pid, sending)
                session.commit()
                assert sending.result(timeout=10) == "at_most"
            finally:
                session.rollback()  # lets a waiting second submit go
    finally:  # once its thread has ended; left open, it blocks the next test
        other.rollback()
        other.close()

    session.expire_all()
    assert submissions.held(session, exercise, person) == 1
    assert (first.state, second.state) == ("submitted", "draft")


def test_two_resubmissions_at_once_take_turns(session: Session, open_form: str) -> None:
    """Codex on #4561: a resubmission takes the exercise's lock in full, and
    from `guard` on, as the route calls it. Shared there and in full later,
    each of two would wait for the other. The second waits at its own guard,
    then goes in."""
    exercise = _exercise(session, open_form)
    asked: list[tuple[int, int, int]] = []
    sent: dict[str, Any] = {}
    for address in ("one@example.edu", "two@example.edu"):
        person = _applicant(session, address)
        mine = submissions.start(session, exercise, person)
        sent = _valid(_keys(session, mine))
        assert submissions.submit(session, exercise, mine, person, sent, 0, _anyone) == {}
        submissions.return_to_draft(session, exercise, mine, None, "")
        asked.append((mine.id, person.id, mine.revision))
    session.commit()
    exercise_id = exercise.id

    def guarded(on: Session, which: int) -> tuple[Exercise, Application, Person, int]:
        mine, me, opened = asked[which]
        there = on.get_one(Exercise, exercise_id)
        row = submissions.guard(on, there, on.get_one(Application, mine), opened, submitting=True)
        return there, row, on.get_one(Person, me), opened

    def resubmit(on: Session, which: int) -> str:
        there, row, me, opened = guarded(on, which)
        assert submissions.submit(on, there, row, me, sent, opened, _anyone) == {}
        on.commit()
        return "submitted"

    other = db.new_session()
    try:
        pid = other.scalar(text("SELECT pg_backend_pid()"))
        assert pid is not None
        with ThreadPoolExecutor(1) as pool:
            try:
                there, row, me, opened = guarded(session, 0)
                sending = pool.submit(resubmit, other, 1)
                _wait_until_blocked(session, pid, sending)
                assert submissions.submit(session, there, row, me, sent, opened, _anyone) == {}
                session.commit()
                assert sending.result(timeout=10) == "submitted"
            finally:
                session.rollback()  # lets a waiting second go
    finally:
        other.rollback()
        other.close()


@pytest.mark.parametrize("move", ["start", "save", "submit"])
def test_an_application_written_during_a_close_is_refused(
    session: Session, open_form: str, move: str
) -> None:
    """Codex on #4552: the close is not yet committed when the write is
    sent; the write waits for it, then sees the exercise closed."""
    exercise = _exercise(session, open_form)
    person = _applicant(session)
    draft = submissions.start(session, exercise, person)
    session.commit()
    sent = _valid(_keys(session, draft))
    exercise_id, person_id, draft_id = exercise.id, person.id, draft.id

    def write(other: Session) -> str:
        there = other.get_one(Exercise, exercise_id)
        me = other.get_one(Person, person_id)
        mine = other.get_one(Application, draft_id)
        try:
            if move == "start":
                submissions.start(other, there, me)
            elif move == "save":
                submissions.save(other, there, mine, me, sent, 0)
            else:
                submissions.submit(other, there, mine, me, sent, 0, _anyone)
            other.commit()
        except submissions.Refused as refused:
            other.rollback()
            return refused.key
        return "written"

    operators._lock(session, exercise)
    exercise.closed_at = datetime.now(UTC)
    session.flush()
    other = db.new_session()
    try:
        pid = other.scalar(text("SELECT pg_backend_pid()"))
        assert pid is not None
        with ThreadPoolExecutor(1) as pool:
            sending = pool.submit(write, other)
            try:
                _wait_until_blocked(session, pid, sending)
            finally:
                session.commit()  # the close, which the write then sees
            assert sending.result(timeout=10) == "closed"
    finally:
        other.close()


@pytest.mark.parametrize("listed", ["candidates", "invitees", "panels"])
def test_a_directory_recheck_during_a_close_is_refused(
    session: Session, open_form: str, listed: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Codex on #4552: a recheck binds people and is audited, so it waits
    for the close too, then sees the exercise closed."""
    exercise = _exercise(session, open_form)
    operators._lock(session, exercise)
    exercise.closed_at = datetime.now(UTC)
    session.flush()
    other = db.new_session()
    pid = other.scalar(text("SELECT pg_backend_pid()"))
    assert pid is not None
    who = Identity(principal_id="rechecker", email="r@x.edu", name="R", tenant_id="t")
    asked = directory_check.Lookup(counts=directory_check.Counts(not_checked=1))
    for name, stub in {
        "exercise_or_404": lambda _: SimpleNamespace(public_id=open_form),
        "current_identity": lambda _: who,
        "_recheck_lookup": lambda *_: asked,
        "db": SimpleNamespace(new_session=lambda: other, lost_a_race=db.lost_a_race),
    }.items():
        monkeypatch.setattr(routes_operator, name, stub)
    request = cast(Any, None)

    def recheck() -> str:
        if listed == "panels":
            reply = routes_operator._recheck_panels(request, open_form)
        else:
            svc = candidates if listed == "candidates" else invitees
            reply = routes_operator._change_list(request, open_form, {"action": "recheck"}, svc)
        return json.loads(bytes(reply.body)).get("error", "rechecked")

    try:
        with ThreadPoolExecutor(1) as pool:
            sending = pool.submit(recheck)
            try:
                _wait_until_blocked(session, pid, sending)
            finally:
                session.commit()  # the close, which the recheck then sees
            assert sending.result(timeout=10) == standing.CLOSED.message
    finally:
        other.close()


def test_an_email_waits_for_a_save_under_way(session: Session, open_form: str) -> None:
    """Segment AD7B's cold read: written while a Lock was still open, an
    email said what the Lock was changing."""
    exercise = _exercise(session, open_form)
    session.add(
        Message(
            exercise_id=exercise.id,
            person_id=_applicant(session).id,
            kind="receipt",
            item="receipt",
            audience="Applicants",
            occasion="test:waits",
        )
    )
    session.commit()
    exercise_lock.hold(session, exercise)
    exercise.archived_at = datetime.now(UTC)
    session.flush()
    mailer = FakeAppMailer()

    def clock() -> dict[str, int]:
        own = db.new_session()
        try:
            return dict(mail_clock.run_pass(own, lambda: mailer, "https://desk.example.edu"))
        finally:
            own.close()

    with ThreadPoolExecutor(1) as pool:
        passing = pool.submit(clock)
        with pytest.raises(FutureTimeout):
            passing.result(timeout=1)
        session.commit()
        assert passing.result(timeout=10) == {"canceled": 1}
    assert mailer.sent == []


def test_two_clocks_at_once_send_each_email_once(session: Session, open_form: str) -> None:
    """Segment AD7B: the second server's claim of an email waits on the
    first's, then finds it taken and takes the next."""
    exercise = _exercise(session, open_form)
    person = _applicant(session)
    session.add_all(
        Message(
            exercise_id=exercise.id,
            person_id=person.id,
            kind="receipt",
            item="receipt",
            audience="Applicants",
            occasion=f"test:{n}",
        )
        for n in range(20)
    )
    session.commit()

    def claims() -> list[int]:
        own = db.new_session()
        try:
            found: list[int] = []
            while (row := mail_clock._claim(own, datetime.now(UTC))) is not None:
                found.append(row.id)
            return found
        finally:
            own.close()

    with ThreadPoolExecutor(2) as pool:
        one, two = (pool.submit(claims) for _ in range(2))
        taken = one.result(timeout=30) + two.result(timeout=30)
    assert len(taken) == len(set(taken)) == 20
