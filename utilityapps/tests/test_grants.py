"""Who may use which tool (segment U8 rung 2): the people the super-admin
adds and the tools ticked for each, bound by object ID, every write
idempotent, each change logged without an address."""

from __future__ import annotations

import logging
from collections.abc import Iterator
from typing import Any

import pytest
from sqlalchemy.orm import Session

from utilityapps import db, grants
from utilityapps.grants import Person, UnknownTool, UnknownUser
from utilityapps.tools import GRANTABLE, TOOLS

ADMIN = "aaaaaaaa-0000-0000-0000-000000000001"
JANE = Person(
    "BBBBBBBB-0000-0000-0000-000000000002", "tenant-1", "jane.tan@example.edu", "Jane Tan"
)
ALEX = Person(
    "cccccccc-0000-0000-0000-000000000003", "tenant-1", "alex.lim@example.edu", "Alex Lim"
)


@pytest.fixture
def session(utility_db: None) -> Iterator[Session]:
    with db._sessions()() as s:  # pyright: ignore[reportPrivateUsage]  -- the test's own session
        yield s


def test_the_registry_offers_all_but_the_interop_and_mail_proofs_of_concept() -> None:
    """The author's Q1 (2026-12-07)."""
    assert GRANTABLE == ("email_check", "calibrator", "photo_poc", "telegram_egress")
    assert len({t.key for t in TOOLS}) == len(TOOLS)


def test_adding_binds_by_object_id_and_is_idempotent(session: Session) -> None:
    first = grants.add_people(session, [JANE, ALEX], actor=ADMIN)
    assert len(first) == 2
    renamed = Person(JANE.object_id.lower(), "tenant-1", "j.tan@example.edu", "Jane T.")
    assert grants.add_people(session, [renamed], actor=ADMIN) == []
    rows = grants.users(session)
    assert [(r.name, r.email) for r in rows] == [
        ("Alex Lim", "alex.lim@example.edu"),
        ("Jane T.", "j.tan@example.edu"),  # the snapshots refresh
    ]
    assert all(r.grants == frozenset() for r in rows)


def test_someone_added_meanwhile_is_skipped_and_the_batch_kept(
    session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Two super-admins add Jane at once: this batch's lookup missed the
    other's row, its insert conflicts, and the rest of the batch stands
    (Codex on #4418)."""
    grants.add_people(session, [JANE], actor=ADMIN)  # the other super-admin
    real_scalar: Any = session.scalar
    misses = iter([True])

    def stale_lookup(statement: object, *args: object, **kwargs: object) -> object:
        if next(misses, False):
            return None  # as if read before the other insert committed
        return real_scalar(statement, *args, **kwargs)

    monkeypatch.setattr(session, "scalar", stale_lookup)
    added = grants.add_people(session, [JANE, ALEX], actor=ADMIN)
    monkeypatch.undo()
    assert len(added) == 1
    assert [r.name for r in grants.users(session)] == ["Alex Lim", "Jane Tan"]


def test_two_people_sharing_an_address_are_not_confused(session: Session) -> None:
    twin = Person("dddddddd-0000-0000-0000-000000000004", None, JANE.email, "Jane Tan (2)")
    grants.add_people(session, [JANE, twin], actor=ADMIN)
    assert len(grants.users(session)) == 2


def test_a_person_without_an_object_id_is_refused(session: Session) -> None:
    with pytest.raises(ValueError):
        grants.add_people(session, [Person("  ", None, "x@example.edu", "X")], actor=ADMIN)


def test_grant_and_revoke_are_idempotent(session: Session) -> None:
    (jane,) = grants.add_people(session, [JANE], actor=ADMIN)
    grants.set_grant(session, jane, "email_check", True, actor=ADMIN)
    grants.set_grant(session, jane, "email_check", True, actor=ADMIN)
    assert grants.granted_keys(session, JANE.object_id) == {"email_check"}
    grants.set_grant(session, jane, "email_check", False, actor=ADMIN)
    grants.set_grant(session, jane, "email_check", False, actor=ADMIN)
    assert grants.granted_keys(session, JANE.object_id) == frozenset()


@pytest.mark.parametrize("key", ["mail_poc", "interop_poc", "nonsense"])
def test_a_key_that_is_not_grantable_is_refused(session: Session, key: str) -> None:
    (jane,) = grants.add_people(session, [JANE], actor=ADMIN)
    with pytest.raises(UnknownTool):
        grants.set_grant(session, jane, key, True, actor=ADMIN)


def test_a_grant_for_an_unknown_user_is_refused(session: Session) -> None:
    with pytest.raises(UnknownUser):
        grants.set_grant(session, "nobody", "email_check", True, actor=ADMIN)


def test_deleting_removes_the_grants_and_is_idempotent(session: Session) -> None:
    (jane,) = grants.add_people(session, [JANE], actor=ADMIN)
    grants.set_grant(session, jane, "photo_poc", True, actor=ADMIN)
    assert grants.delete_user(session, jane, actor=ADMIN) is True
    assert grants.delete_user(session, jane, actor=ADMIN) is False
    assert grants.granted_keys(session, JANE.object_id) is None
    assert grants.users(session) == []


def test_not_listed_and_listed_without_tools_differ(session: Session) -> None:
    """The gate's two outcomes (the author's Q2): None for someone never
    added, an empty set for someone added with nothing ticked."""
    assert grants.granted_keys(session, JANE.object_id) is None
    assert grants.granted_keys(session, None) is None
    grants.add_people(session, [JANE], actor=ADMIN)
    assert grants.granted_keys(session, JANE.object_id) == frozenset()


def test_a_grant_whose_tool_left_the_registry_is_ignored(session: Session) -> None:
    from utilityapps.models import UtilityGrant, UtilityUser

    (jane,) = grants.add_people(session, [JANE], actor=ADMIN)
    user = session.query(UtilityUser).filter_by(public_id=jane).one()
    session.add(UtilityGrant(user_id=user.id, tool_key="retired_tool", granted_by=ADMIN))
    session.commit()
    assert grants.granted_keys(session, JANE.object_id) == frozenset()
    assert grants.users(session)[0].grants == frozenset()


def test_each_change_is_logged_without_an_address(
    session: Session, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO, logger="utilityapps.grants")
    (jane,) = grants.add_people(session, [JANE], actor=ADMIN)
    grants.set_grant(session, jane, "email_check", True, actor=ADMIN)
    grants.set_grant(session, jane, "email_check", False, actor=ADMIN)
    grants.delete_user(session, jane, actor=ADMIN)
    events = [r.__dict__["event"] for r in caplog.records]
    assert events == [
        "utilities.user_added",
        "utilities.grant_added",
        "utilities.grant_removed",
        "utilities.user_deleted",
    ]
    for record in caplog.records:
        assert record.__dict__["subject"] == JANE.object_id.lower()
        assert "@" not in repr(record.__dict__)


def test_a_grant_for_a_user_deleted_meanwhile_says_so(
    session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A tick racing another super-admin's delete: the insert fails on the
    foreign key, and the answer is "no longer listed", not "saved"."""
    from sqlalchemy.exc import IntegrityError

    (jane,) = grants.add_people(session, [JANE], actor=ADMIN)
    real_commit = session.commit
    raised = iter([True])

    def racing_commit() -> None:
        if next(raised, False):
            session.rollback()
            grants.delete_user(session, jane, actor=ADMIN)
            raise IntegrityError("insert", {}, Exception("foreign key"))
        real_commit()

    monkeypatch.setattr(session, "commit", racing_commit)
    with pytest.raises(UnknownUser):
        grants.set_grant(session, jane, "email_check", True, actor=ADMIN)


def test_a_name_longer_than_its_column_is_cut(session: Session) -> None:
    """Postgres refuses it otherwise; SQLite does not check."""
    long = Person(JANE.object_id, "tenant-1", JANE.email, "J" * 201)
    grants.add_people(session, [long], actor=ADMIN)
    assert [len(r.name) for r in grants.users(session)] == [200]
    grants.add_people(session, [long], actor=ADMIN)  # and on a refresh
    assert [len(r.name) for r in grants.users(session)] == [200]
