"""The Admin page at `/admin` (segment U8): the platform super-admin adds
people from the directory and ticks the tools each may use. Reached from
the account menu (author, 2026-12-07). Super-admin only; every response
`no-store`.

Writes take JSON and a custom header, which a cross-site form cannot
send without a preflight this host never answers (the Mail proof of
concept's posture). Every address added is resolved against the
directory on the server, exactly, so only real accounts are listed (the
author's Q3); a person is bound by the object ID the directory gives,
never by an ID the page sends alone."""

from __future__ import annotations

from typing import Annotated, Any, cast

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from cordware.graph import DirectoryUser, GraphError, directory_for
from cordware.identity import is_super_admin_email, resolve_identity
from utilityapps import grants
from utilityapps.access import require_super_admin
from utilityapps.db import get_session
from utilityapps.tools import TOOLS
from utilityapps.web import templates

router = APIRouter(prefix="/admin", dependencies=[Depends(require_super_admin)])

DbSession = Annotated[Session, Depends(get_session)]

_NO_STORE = {"Cache-Control": "no-store", "Pragma": "no-cache"}
#: The header the page's writes carry (see the module docstring).
WRITE_HEADER = "X-Utilities-Admin"
#: The most people one *Add user* takes.
MAX_PEOPLE = 50
#: The shortest search the box sends.
SEARCH_MIN = 2


def _columns() -> list[Any]:
    return [t for t in TOOLS if t.grantable]


def _actor(request: Request) -> str:
    viewer = resolve_identity(request)
    # An object ID or nothing: the change log never carries an address (Q6).
    return grants.normalize_object_id(viewer.principal_id) or "unknown"


def _rows(request: Request, session: Session) -> dict[str, Any]:
    users = _listed(session)
    html = templates.env.get_template("admin/_rows.html").render(
        request=request, users=users, columns=_columns()
    )
    return {"rows_html": html, "count": len(users)}


def _refused(status: int, message: str) -> JSONResponse:
    return JSONResponse({"error": message}, status_code=status, headers=_NO_STORE)


def _directory_failure(exc: GraphError) -> JSONResponse:
    message = (
        "Your sign-in's directory access has expired."
        if exc.kind in ("no_token", "unauthorized")
        else "The directory could not be reached; try again."
    )
    return JSONResponse({"error": message, "kind": exc.kind}, status_code=502, headers=_NO_STORE)


@router.get("", name="utilities_admin")
def admin_page(request: Request, session: DbSession) -> Response:
    users = _listed(session)
    return templates.TemplateResponse(
        request,
        "admin/page.html",
        {
            "columns": _columns(),
            "users": users,
            "write_header": WRITE_HEADER,
            "max_people": MAX_PEOPLE,
        },
        headers=_NO_STORE,
    )


@router.get("/people", name="utilities_admin_people")
async def people(request: Request, q: str = "") -> Response:
    """The Add user box's directory search, as the signed-in super-admin
    (the fake directory under fake auth): each match's object ID, name
    and mail address, or its sign-in name when it has none."""
    prefix = q.strip()[:100]
    if len(prefix) < SEARCH_MIN:
        return JSONResponse({"people": []}, headers=_NO_STORE)
    try:
        found = await run_in_threadpool(directory_for(request).search_users, prefix)
    except GraphError as exc:
        return _directory_failure(exc)
    matches = [
        {"id": u.id, "name": u.display_name, "address": u.mail or u.user_principal_name}
        for u in found
        if u.mail or u.user_principal_name
    ]
    return JSONResponse({"people": matches}, headers=_NO_STORE)


def _entries(body: object) -> list[tuple[str, str]] | None:
    """The posted people as (address, picked object ID or "")."""
    if not isinstance(body, dict):
        return None
    raw = cast(dict[str, Any], body).get("people")
    if not isinstance(raw, list):
        return None
    out: list[tuple[str, str]] = []
    for item in cast(list[object], raw):
        if not isinstance(item, dict):
            return None
        entry = cast(dict[str, Any], item)
        address, picked = entry.get("address"), entry.get("id", "")
        if not isinstance(address, str) or not isinstance(picked, str):
            return None
        if address.strip():
            out.append((address.strip()[:320], picked.strip()[:64]))
    return out


def _is_super_admin(user: DirectoryUser) -> bool:
    """Super-admins hold every tool by the host's list and are never listed
    here (the author's Q7)."""
    return is_super_admin_email(user.mail) or is_super_admin_email(user.user_principal_name)


def _listed(session: Session) -> list[grants.UserRow]:
    """The Users table: every listed user but a super-admin (Q7)."""
    return [u for u in grants.users(session) if not is_super_admin_email(u.email)]


def _choose(matches: list[DirectoryUser], picked: str) -> DirectoryUser | str:
    """The one account an address names, or why there is none."""
    if not matches:
        return "not found in the directory"
    if picked:
        for user in matches:
            if grants.normalize_object_id(user.id) == grants.normalize_object_id(picked):
                if _is_super_admin(user):
                    return "a super-admin already has every tool"
                return user
    if len(matches) == 1:
        chosen = matches[0]
        if _is_super_admin(chosen):
            return "a super-admin already has every tool"
        return chosen
    return "more than one account has this address; pick the person from the search"


@router.post("/users", name="utilities_admin_add")
async def add_users(request: Request, session: DbSession) -> Response:
    if request.headers.get(WRITE_HEADER) != "1":
        return _refused(403, "Refused: the request did not come from this page.")
    try:
        body = await request.json()
    except ValueError:
        return _refused(400, "The request was not understood.")
    entries = _entries(body)
    if entries is None:
        return _refused(400, "The request was not understood.")
    if not entries:
        return _refused(400, "Add at least one person.")
    if len(entries) > MAX_PEOPLE:
        return _refused(400, f"At most {MAX_PEOPLE} people at once.")
    viewer = resolve_identity(request)
    people: list[grants.Person] = []
    refused: list[dict[str, str]] = []
    try:
        # Inside the try: with no delegated token, directory_for itself
        # raises (Codex on #4420). Every lookup before any write: a
        # directory failure adds nobody.
        directory = directory_for(request)
        for address, picked in entries:
            matches = await run_in_threadpool(directory.find_users, address)
            chosen = _choose(matches, picked)
            if isinstance(chosen, str):
                refused.append({"address": address, "reason": chosen})
                continue
            people.append(
                grants.Person(
                    chosen.id,
                    viewer.tenant_id,
                    chosen.mail or chosen.user_principal_name,
                    chosen.display_name or chosen.mail or chosen.user_principal_name,
                )
            )
    except GraphError as exc:
        return _directory_failure(exc)
    added = await run_in_threadpool(grants.add_people, session, people, actor=_actor(request))
    return JSONResponse(
        {"added": len(added), "refused": refused, **_rows(request, session)},
        headers=_NO_STORE,
    )


async def _set_grant(
    request: Request, session: Session, public_id: str, tool_key: str, granted: bool
) -> Response:
    if request.headers.get(WRITE_HEADER) != "1":
        return _refused(403, "Refused: the request did not come from this page.")
    try:
        await run_in_threadpool(
            grants.set_grant, session, public_id, tool_key, granted, actor=_actor(request)
        )
    except grants.UnknownTool:
        return _refused(400, "That tool cannot be granted.")
    except grants.UnknownUser:
        return _refused(404, "That user is no longer listed; reload the page.")
    return JSONResponse({"granted": granted}, headers=_NO_STORE)


@router.post("/users/{public_id}/grants/{tool_key}", name="utilities_admin_grant")
async def grant(request: Request, session: DbSession, public_id: str, tool_key: str) -> Response:
    return await _set_grant(request, session, public_id, tool_key, True)


@router.delete("/users/{public_id}/grants/{tool_key}", name="utilities_admin_revoke")
async def revoke(request: Request, session: DbSession, public_id: str, tool_key: str) -> Response:
    return await _set_grant(request, session, public_id, tool_key, False)


@router.delete("/users/{public_id}", name="utilities_admin_delete")
async def delete_user(request: Request, session: DbSession, public_id: str) -> Response:
    if request.headers.get(WRITE_HEADER) != "1":
        return _refused(403, "Refused: the request did not come from this page.")
    await run_in_threadpool(grants.delete_user, session, public_id, actor=_actor(request))
    return JSONResponse({"count": len(_listed(session))}, headers=_NO_STORE)
