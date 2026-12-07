"""Who may use a Utilities tool (segment U8).

- **`require_tool(key)`** gates a grantable tool: the platform
  super-admin passes with no database read, so a database fault cannot
  lock out the one person who can fix things; a listed user passes for a
  tool ticked on the Admin page; anyone else signed in gets a plain
  `403`, and nobody signed in the `401` `resolve_identity` raises.
- **`require_super_admin`** gates the Admin page and the tools that are
  never granted (the Interop and Mail proofs of concept; the author's Q1).
- **`viewer_tools(request)`** answers the index: every tool for the
  super-admin, the granted ones for a listed user, None for anyone not
  listed (the author's Q2: a `403`)."""

from __future__ import annotations

from collections.abc import Callable

from fastapi import HTTPException
from starlette.requests import Request

from cordware.identity import Identity, resolve_identity
from utilityapps import db, grants
from utilityapps.tools import GRANTABLE

#: Each tool gate made by `require_tool`, with its key: the registry test
#: reads it to hold the routers and `utilityapps/tools.py` together.
GATES: dict[Callable[[Request], None], str] = {}


def require_super_admin(request: Request) -> None:
    identity = resolve_identity(request)  # 401 with no identity
    if not identity.is_super_admin:
        raise HTTPException(status_code=403)


def _granted(request: Request, viewer: Identity) -> frozenset[str] | None:
    """The viewer's granted keys, read once per request (None: not listed)."""
    cached = getattr(request.state, "utilities_granted", ...)
    if cached is not ...:
        return cached
    with db.new_session() as session:
        held = grants.granted_keys(session, viewer.principal_id)
    request.state.utilities_granted = held
    return held


def viewer_tools(request: Request) -> tuple[Identity, frozenset[str] | None]:
    """The viewer and the tool keys they may use: all grantable keys for
    the super-admin (who reaches every tool besides), their grants for a
    listed user, None for anyone not listed."""
    viewer = resolve_identity(request)  # 401 with no identity
    if viewer.is_super_admin:
        return viewer, frozenset(GRANTABLE)
    return viewer, _granted(request, viewer)


def require_tool(key: str) -> Callable[[Request], None]:
    """A router dependency gating one grantable tool by its registry key."""
    if key not in GRANTABLE:
        raise ValueError(f"{key!r} is not a grantable tool in utilityapps/tools.py")

    def gate(request: Request) -> None:
        viewer = resolve_identity(request)
        if viewer.is_super_admin:
            return
        held = _granted(request, viewer)
        if held is None or key not in held:
            raise HTTPException(status_code=403)

    GATES[gate] = key
    return gate
