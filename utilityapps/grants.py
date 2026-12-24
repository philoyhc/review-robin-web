"""Who may use which Utilities tool (segment U8): the people the super-admin
added on the Admin page and the tools ticked for each.

A person is bound by their Entra object ID, never by an address
(`cordware/spec/identity.md` "Matching a person"); the Admin page adds
only people the directory found (the author's Q3), so every row is bound.
Every write is idempotent, so two super-admins editing at once never
error: the last write wins. Each change is logged as a structured event
with object IDs and the tool key, never an address (the author's Q6);
the Users table is the current record of who holds what."""

from __future__ import annotations

import logging
import secrets
from dataclasses import dataclass

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from utilityapps.models import UtilityGrant, UtilityUser
from utilityapps.tools import GRANTABLE

log = logging.getLogger(__name__)


class UnknownTool(ValueError):
    """A key that is not a grantable tool in `utilityapps/tools.py`."""


class UnknownUser(LookupError):
    """No listed user has that public ID."""


def normalize_object_id(value: str | None) -> str:
    """Stripped and lower-cased, as an Entra GUID may arrive in either
    case (Review Robin's rule, `app/services/email_identity.py`)."""
    return (value or "").strip().lower()


@dataclass(frozen=True)
class Person:
    """Someone the directory found: what the Admin page adds."""

    object_id: str
    tenant_id: str | None
    email: str
    name: str


@dataclass(frozen=True)
class UserRow:
    """One row of the Users card: the snapshots and the granted keys that
    are still grantable tools."""

    public_id: str
    name: str
    email: str
    grants: frozenset[str]


def _event(event: str, **fields: str) -> None:
    log.info(event, extra={"event": event, **fields})


def add_people(session: Session, people: list[Person], *, actor: str) -> list[str]:
    """Add each person not already listed, with no tools; refresh the
    snapshots of anyone who is. Returns the public IDs of those added."""
    added: list[str] = []
    for person in people:
        object_id = normalize_object_id(person.object_id)
        if not object_id:
            raise ValueError("a person without an object ID cannot be added")
        # Postgres refuses a longer name than the column; it is for display.
        name = person.name[: UtilityUser.NAME_LENGTH]
        existing = session.scalar(select(UtilityUser).where(UtilityUser.object_id == object_id))
        if existing is not None:
            existing.email, existing.name = person.email, name
            continue
        row = UtilityUser(
            public_id=secrets.token_urlsafe(9)[:12],
            object_id=object_id,
            tenant_id=(person.tenant_id or "").strip() or None,
            email=person.email,
            name=name,
            added_by=actor,
        )
        # The row joins the session inside the savepoint: begin_nested()
        # flushes what is pending first, so a row added before it would
        # fail outside the savepoint and take the batch with it (Codex on
        # #4418).
        try:
            with session.begin_nested():
                session.add(row)
                session.flush()
        except IntegrityError:
            # Another super-admin added them meanwhile: theirs stands.
            continue
        added.append(row.public_id)
        _event("utilities.user_added", actor=actor, subject=object_id)
    session.commit()
    return added


def _user(session: Session, public_id: str) -> UtilityUser:
    row = session.scalar(select(UtilityUser).where(UtilityUser.public_id == public_id))
    if row is None:
        raise UnknownUser(public_id)
    return row


def set_grant(
    session: Session, public_id: str, tool_key: str, granted: bool, *, actor: str
) -> None:
    """Tick (``granted``) or clear one tool for one user. Ticking a ticked
    box or clearing a clear one succeeds and changes nothing."""
    if tool_key not in GRANTABLE:
        raise UnknownTool(tool_key)
    user = _user(session, public_id)
    current = session.scalar(
        select(UtilityGrant).where(
            UtilityGrant.user_id == user.id, UtilityGrant.tool_key == tool_key
        )
    )
    if granted and current is None:
        session.add(UtilityGrant(user_id=user.id, tool_key=tool_key, granted_by=actor))
        try:
            session.commit()
        except IntegrityError:
            session.rollback()
            # Granted meanwhile is the same outcome; deleted meanwhile is not.
            _user(session, public_id)
            return
        _event("utilities.grant_added", actor=actor, subject=user.object_id, tool=tool_key)
    elif not granted and current is not None:
        session.delete(current)
        session.commit()
        _event("utilities.grant_removed", actor=actor, subject=user.object_id, tool=tool_key)


def delete_user(session: Session, public_id: str, *, actor: str) -> bool:
    """Remove a user and their grants. A user already gone is not an
    error; returns whether one was removed."""
    row = session.scalar(select(UtilityUser).where(UtilityUser.public_id == public_id))
    if row is None:
        return False
    object_id = row.object_id
    session.execute(delete(UtilityGrant).where(UtilityGrant.user_id == row.id))
    session.delete(row)
    session.commit()
    _event("utilities.user_deleted", actor=actor, subject=object_id)
    return True


def users(session: Session) -> list[UserRow]:
    """Every listed user, by name (then email), with their grants that are
    still grantable tools."""
    rows = session.scalars(select(UtilityUser)).all()
    grants: dict[int, set[str]] = {}
    for user_id, key in session.execute(select(UtilityGrant.user_id, UtilityGrant.tool_key)):
        if key in GRANTABLE:
            grants.setdefault(user_id, set()).add(key)
    out = [UserRow(r.public_id, r.name, r.email, frozenset(grants.get(r.id, ()))) for r in rows]
    return sorted(out, key=lambda u: (u.name.casefold(), u.email.casefold()))


def granted_keys(session: Session, object_id: str | None) -> frozenset[str] | None:
    """The grantable tools a signed-in person holds, or None when they are
    not listed at all (the gate's two outcomes, the author's Q2)."""
    key = normalize_object_id(object_id)
    if not key:
        return None
    row = session.scalar(select(UtilityUser).where(UtilityUser.object_id == key))
    if row is None:
        return None
    held = session.scalars(
        select(UtilityGrant.tool_key).where(UtilityGrant.user_id == row.id)
    ).all()
    return frozenset(k for k in held if k in GRANTABLE)
