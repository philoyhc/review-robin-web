"""The operator's pages, `/operator/exercises/…` (segment AD1, item 2):
built on sample data, working on screen; nothing saved until AD2."""

from __future__ import annotations

import functools
import json
import re
from collections.abc import Callable, Iterable
from dataclasses import asdict
from datetime import datetime
from typing import Any, Literal, cast
from urllib.parse import parse_qs, urlencode, urlsplit

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool
from starlette.responses import JSONResponse, RedirectResponse, Response

from applydesk import (
    allowlist,
    candidates,
    cells,
    changes,
    clock,
    closing,
    db,
    directory,
    directory_check,
    dossier_fields,
    dossier_upload,
    dossiers,
    downloads,
    email_store,
    entries,
    extract,
    form_store,
    gate,
    gate_mail,
    handoff,
    home_ops,
    invitees,
    lobby,
    locks,
    mail_clock,
    messages,
    notices,
    operators,
    paging,
    panels_store,
    people,
    photos,
    process_save,
    process_store,
    results,
    results_in,
    rr_store,
    rules,
    sample_data,
    stages,
    standing,
    submissions,
    team,
    timeline,
    timeline_checks,
    versions,
    visibility,
    visibility_grid,
    workflow,
)
from applydesk import exercises as exercise_store
from applydesk import pairs as pairs_store
from applydesk.ids import RowId, is_public_id, is_row_id, row_id
from applydesk.ids import revision as revision_of
from applydesk.lookups import dossier_or_404, exercise_or_404
from applydesk.models import Person
from applydesk.web import (
    MAX_BODY,
    OPERATIONS_PAGES,
    OPERATOR_LOBBY,
    SETUP_PAGES,
    Pictures,
    exercise_nav,
    picture_response,
    pictures_at,
    render,
    root_path,
    url_path,
)
from cordware.graph import Finder, GraphError
from cordware.identity import Identity, current_identity

router = APIRouter(prefix="/operator", dependencies=[Depends(gate.require_exercise_operator)])

#: An exercise's operator pages beyond Home, each a partial of
#: `operator/section.html`, headed by its tab's label (ruling 14).
SECTIONS: dict[str, str] = dict(SETUP_PAGES + OPERATIONS_PAGES)


@router.get("/exercises", name="applydesk_exercises")
def exercises(request: Request) -> Response:
    """The Operator Lobby (segment AD2B rung 6): the live exercises the
    viewer operates, sorted, tagged and filtered by the query string."""
    # Each row's values and the revision its Save names, from one read.
    found = [
        s
        # Only the viewer's are read further (cold read, AD2G).
        for s in exercise_store.stored_all_at(
            tuple(e for e in sample_data.exercises() if gate.operates(request, e.public_id))
        )
        if s.live
    ]
    mine = [s.exercise for s in found]
    # Your role on each (segment AD2O), from the viewer's own grants.
    roles = {e.public_id: "Owner" if gate.owns(request, e.public_id) else "Operator" for e in mine}
    query = lobby.Query.parse(request.query_params, request.query_params.getlist("tag"))
    shown = lobby.apply(mine, query, roles)
    return render(
        request,
        "applydesk/operator/exercises.html",
        area=OPERATOR_LOBBY,
        exercises=shown,
        total=len(mine),
        query=query,
        base=url_path(request, "/operator/exercises"),
        back=query.href(""),
        revisions={s.exercise.public_id: s.revision for s in found},
        most_made=exercise_store.MOST_MADE,
        lobby_said=SAID.get(request.query_params.get("said", ""), ""),
        # Names of the viewer's own exercises alone: the URL carries IDs.
        lobby_said_on=[
            e.name or e.public_id for e in mine if e.public_id in request.query_params.getlist("on")
        ][:MOST_NAMED],
        # What an Owner is told goes when one is archived (segment AD3, R9).
        pictures=photos.tally([e.public_id for e in shown]),
        exercise_status=locks.exercise_status,
        is_draft=locks.is_draft,
        status_counts=locks.status_counts(mine),
        stage_position=workflow.stage_position,
        timezone=sample_data.timezone,
        utc_offset=sample_data.utc_offset,
        created_label=sample_data.created_label,
        lobby_tags=sample_data.all_tags(mine),
        roles=roles,
    )


@router.get("/exercises/archived", name="applydesk_exercises_archived")
def exercises_archived(request: Request) -> Response:
    """The Archive (segment AD2B): the archived exercises the viewer
    operates, tagged and filtered as the Lobby, newest archived first,
    each with *Restore*. Registered before ``/exercises/{exercise_id}``,
    which would otherwise take the path."""
    when = exercise_store.archived_at()
    found = [s for s in sample_data.exercises() if s.public_id in when]
    mine = [
        e for e in exercise_store.stored_all(tuple(found)) if gate.operates(request, e.public_id)
    ]
    query = lobby.Query.parse(request.query_params, request.query_params.getlist("tag"))
    shown = sorted(
        (e for e in mine if lobby.matches(e, query)),
        key=lambda e: when[e.public_id],
        reverse=True,
    )
    return render(
        request,
        "applydesk/operator/exercises_archived.html",
        area=OPERATOR_LOBBY,
        exercises=shown,
        total=len(mine),
        query=query,
        base=url_path(request, "/operator/exercises/archived"),
        archived={
            e.public_id: clock.stamp(when[e.public_id], sample_data.timezone(e)) for e in shown
        },
        created_label=sample_data.created_label,
        lobby_tags=sample_data.all_tags(mine),
        roles={
            e.public_id: "Owner" if gate.owns(request, e.public_id) else "Operator" for e in shown
        },
        said=SAID.get(request.query_params.get("said", ""), ""),
    )


#: The panel's actions, as its buttons post them.
PANEL_ACTIONS = ("save", "add_tags", "remove_tags", "duplicate", "archive", "delete")


#: The most exercises one panel action takes: every ordinary exercise is
#: listed now (segment AD2G), not only the samples and a browser's five.
MOST_TICKED = 500


@router.post("/exercises/panel", name="applydesk_exercises_panel")
async def exercises_panel(request: Request) -> Response:
    """The Lobby panel's actions (segment AD2B rung 6) on the ticked
    exercises; the Lobby again, its query kept, saying how it went."""
    gate.same_site(request)
    body = await request.body()
    if len(body) > MAX_BODY:
        raise HTTPException(status_code=413)
    form = parse_qs(body.decode("utf-8", "replace"), keep_blank_values=True)
    action = form.get("action", [""])[0]
    ids = [i for i in form.get("id", []) if is_public_id(i)][:MOST_TICKED]
    if action not in PANEL_ACTIONS or not ids:
        raise HTTPException(status_code=400)
    back = _lobby_query(form.get("back", [""])[0])
    if action == "duplicate":
        return await _duplicate(request, ids[0], back)
    said, on = await run_in_threadpool(_panel_change, request, action, ids, form)
    return _back_to_lobby(request, back, said, on)


def _lobby_query(raw: str) -> str:
    """The Lobby's query a panel post came from, rebuilt from its parts
    so nothing else rides back (Semantics: never echoed)."""
    pairs = parse_qs(raw.lstrip("?"))
    flat = {k: v[0] for k, v in pairs.items() if v}
    return lobby.Query.parse(flat, pairs.get("tag", [])).href("")


#: How many of the exercises a refusal is about the Lobby names.
MOST_NAMED = 5


def _back_to_lobby(
    request: Request, back: str, said: str, on: tuple[str, ...] = ()
) -> RedirectResponse:
    """The Lobby with its query, ``said`` a key of :data:`SAID` and ``on``
    the exercises it names, which the page reads from the viewer's own."""
    asked = [("said", said)] + [("on", i) for i in on[:MOST_NAMED]] if said else []
    path = "/operator/exercises" + back
    path += (("&" if back else "?") + urlencode(asked)) if asked else ""
    return RedirectResponse(url_path(request, path), status_code=303)


def _panel_change(
    request: Request, action: str, ids: list[str], form: dict[str, list[str]]
) -> tuple[str, tuple[str, ...]]:
    """One panel action's transaction; the status key it ends with, and the
    exercises a refusal names."""
    if not all(gate.operates(request, i) for i in ids):
        return "gone", ()
    identity = current_identity(request)
    if identity is None:
        return "gone", ()
    session = db.new_session()
    try:
        actor = team.actor_for(session, identity)
        session.commit()  # bind the actor first, as `_ops_change` does

        def first(key: str) -> str:
            return form.get(key, [""])[0].replace("\0", "")

        # The number of pictures the page said would be deleted, ticked.
        told = revision_of(first("pictures")) or 0
        if action == "save":
            revision = revision_of(first("revision"))
            opened = -1 if revision is None else revision
            exercise_store.save_panel(
                session,
                ids[0],
                first("name"),
                first("code"),
                exercise_store.parse_tags(first("tags")),
                opened,
                actor.person,
            )
        elif action in ("add_tags", "remove_tags"):
            tags = exercise_store.parse_tags(first("tags"))
            if not tags:
                return "no_tags", ()
            exercise_store.retag(session, ids, tags, actor.person, add=action == "add_tags")
        elif action == "archive":
            exercise_store.archive(session, ids, actor, closing.is_draft, told)
        else:
            if first("confirm") != "yes":
                return "delete_unconfirmed", ()
            exercise_store.delete(session, ids, actor, told)
        session.commit()
    except exercise_store.Refused as why:
        session.rollback()
        return (why.key if why.key in SAID else "refused"), why.on
    except (IntegrityError, OperationalError) as error:
        session.rollback()
        if not db.lost_a_race(error):
            raise
        return ("code_taken" if "uq_exercise_live_code" in str(error.orig) else "stale"), ()
    finally:
        session.close()
    gate.forget_viewer(request)
    return {
        "save": "saved",
        "add_tags": "tagged",
        "remove_tags": "untagged",
    }.get(action, action + "d"), ()


async def _duplicate(request: Request, source_id: str, back: str) -> Response:
    """*Duplicate settings only*: a new exercise, its row taking the
    source's settings and tags; its Home next (as *New exercise*)."""
    if not gate.operates(request, source_id):
        return _back_to_lobby(request, back, "gone")
    # Off the event loop: an ordinary exercise is a database read (cold read).
    source = await run_in_threadpool(sample_data.exercise, source_id)
    if source is None:
        return _back_to_lobby(request, back, "gone")
    made, said = await run_in_threadpool(_make, request, f"Copy of {source.name}"[:200], source_id)
    if made is None:
        return _back_to_lobby(request, back, said)
    return RedirectResponse(url_path(request, f"/operator/exercises/{made}"), status_code=303)


def _make(request: Request, name: str, source_id: str | None = None) -> tuple[str | None, str]:
    """*New exercise* or *Duplicate*'s transaction (segment AD2G): the new
    exercise's public ID, else None and the Lobby's status key."""
    identity = current_identity(request)
    if identity is None:
        return None, "not_made"
    session = db.new_session()
    try:
        actor = team.actor_for(session, identity)
        session.commit()  # bind the actor first, as `_ops_change` does
        made = exercise_store.make(session, actor, name, source_id=source_id)
        session.commit()
        public_id = made.public_id
    except exercise_store.Refused as why:
        session.rollback()
        return None, why.key if why.key in SAID else "not_made"
    except OperationalError as error:  # SQLite: another change holds the file
        session.rollback()
        if not db.is_busy(error):
            raise
        return None, "not_made"
    finally:
        session.close()
    gate.forget_viewer(request)  # their grants changed
    return public_id, ""


@router.post("/exercises/archived/restore", name="applydesk_exercises_restore")
async def exercises_restore(request: Request) -> Response:
    """*Restore* on the Archive (segment AD2B rung 6), Owner-only."""
    gate.same_site(request)
    body = await request.body()
    if len(body) > MAX_BODY:
        raise HTTPException(status_code=413)
    public_id = parse_qs(body.decode("utf-8", "replace")).get("id", [""])[0]
    if not is_public_id(public_id):
        raise HTTPException(status_code=400)
    said = await run_in_threadpool(_restore, request, public_id)
    path = "/operator/exercises/archived?" + urlencode({"said": said})
    return RedirectResponse(url_path(request, path), status_code=303)


def _restore(request: Request, public_id: str) -> str:
    identity = current_identity(request)
    if identity is None or not gate.operates(request, public_id):
        return "gone"
    session = db.new_session()
    try:
        actor = team.actor_for(session, identity)
        session.commit()
        exercise_store.restore(session, public_id, actor)
        session.commit()
    except exercise_store.Refused as why:
        session.rollback()
        return why.key if why.key in SAID else "refused"
    except (IntegrityError, OperationalError) as error:
        session.rollback()
        if not db.lost_a_race(error):
            raise
        return "stale"
    finally:
        session.close()
    return "restored"


#: The Lobby's status line, by the key its redirect carries: the page
#: shows only these, so a link cannot put words on it (findings
#: 2026-11-20 S11, ruled: a message key, not the text).
SAID: dict[str, str] = {
    **exercise_store.MAKE_REFUSALS,
    "not_made": "The exercise could not be made.",
    # The panel and the Archive (segment AD2B rung 6).
    "saved": "Saved.",
    "tagged": "Tags added.",
    "untagged": "Tags removed.",
    "archived": "Archived: see Go to Archive.",
    "deleted": "Deleted.",
    "restored": "Restored to the Lobby.",
    "no_tags": "Type the tags first.",
    "delete_unconfirmed": "Not deleted: tick Yes, delete first.",
    "not_owner": "Only an exercise's Owner may archive, restore or delete it.",
    "code_taken": "Not saved: another live exercise has that code.",
    "code_fixed": "Not saved: a published exercise's code is fixed until it is re-published.",
    "code_long": "Not saved: an exercise code is at most 40 characters.",
    "name": "Not saved: a name of 1 to 200 characters is needed.",
    "tag_long": "Not saved: a tag is at most 40 characters.",
    "tags_many": "Not saved: an exercise carries at most 20 tags.",
    "archive_unclosed": (
        "Not archived: a published exercise is closed on its Home first. Still to close:"
    ),
    "archived_already": "Not archived: it is archived already.",
    "not_archived": "Not restored: it is not archived.",
    "pictures_unconfirmed": (
        "Not archived: its pictures are deleted with it. Look at how many, tick the box and retry."
    ),
    "delete_pictures_unconfirmed": (
        "Not deleted: its pictures are deleted with it. Look at how many, tick the box and retry."
    ),
    "archived_readonly": "Not saved: an archived exercise is read-only. Restore it first.",
    "exercise_closed": "Not saved: that exercise is closed. An Owner reopens it on its Home first.",
    "left": "You left the exercise.",
    "restore_taken": "Not restored: another live exercise now has its code. Change one first.",
    "stale": "Not saved: someone else changed it just now. Look again and retry.",
    "gone": "That exercise is no longer on record, or not yours to change.",
    "refused": "Not done.",
}


def _to_lobby(request: Request, said: str = "") -> RedirectResponse:
    """The Lobby, with ``said`` a key of :data:`SAID`."""
    path = "/operator/exercises" + (("?" + urlencode({"said": said})) if said else "")
    return RedirectResponse(url_path(request, path), status_code=303)


@router.post("/exercises/new", name="applydesk_exercise_new")
async def exercise_new(request: Request) -> Response:
    """*New exercise* (segment AD2G): a blank draft named by the operator,
    its row and Owner made in one transaction, its Home next."""
    gate.same_site(request)
    body = await request.body()
    if len(body) > MAX_BODY:
        raise HTTPException(status_code=413)
    name = parse_qs(body.decode("utf-8", "replace")).get("name", [""])[0]
    made, said = await run_in_threadpool(_make, request, name)
    if made is None:
        return _to_lobby(request, said)
    return RedirectResponse(url_path(request, f"/operator/exercises/{made}"), status_code=303)


_EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")


class _Refusal(Exception):
    """A Details refusal naming the field it is about, so the card points
    there rather than at Name (cold read)."""

    def __init__(self, field: str, message: str) -> None:
        super().__init__(message)
        self.field = field


def _details(v: dict[str, Any]) -> dict[str, Any]:
    """Details as Lock sends them, checked as the card checks them; the
    reason for the first fault, else the fields in the sample's words (a
    clashing code is the database's to refuse, `exercises.save_details`)."""
    said = ("name", "code", "description", "contact", "timezone", "expected")
    text = {k: v.get(k) for k in said}
    if not all(isinstance(x, str) for x in text.values()) or not isinstance(v.get("blind"), bool):
        raise _Refusal("name", "The details are malformed.")
    name, code = str(text["name"]).strip(), str(text["code"]).strip()
    if not name or len(name) > 200:
        raise _Refusal("name", "A name of 1 to 200 characters is needed.")
    if max(len(code), len(code.casefold())) > 40:  # its key is casefolded ("ß" is "ss")
        raise _Refusal("code", "An exercise code is at most 40 characters.")
    contact = str(text["contact"]).strip()
    if len(str(text["description"]).strip()) > 2000:
        raise _Refusal("description", "A description is at most 2,000 characters.")
    if contact and not _EMAIL.fullmatch(contact):
        raise _Refusal("contact", "A help contact is an email address.")
    expected = " ".join(str(text["expected"]).split())
    if len(expected) > 80:
        raise _Refusal("expected", "Results expected is at most 80 characters.")
    zone = str(text["timezone"])
    if zone not in sample_data.TIMEZONES:
        raise _Refusal("timezone", "That timezone is not offered.")
    return {
        "name": name,
        "code": code,
        "summary": str(text["description"]).strip(),
        "help_contact": contact,
        "timezone": "" if zone == sample_data.DEFAULT_TIMEZONE else zone,
        "expected_outcome": expected,
        "blind": v["blind"],
    }


#: What a page post past ``MAX_BODY`` is told (cold read: the
#: plan's "past a limit the page says so").
_TOO_LARGE = "Not saved: a page posts at most 256 KiB."


async def _page_json(request: Request, most: int = MAX_BODY) -> Any:
    """A Setup page's post (segment AD2C): from Apply Desk's own page,
    JSON, at most ``most`` bytes (``MAX_BODY`` unless the route says);
    the exercise is the caller's to look up, off the event loop."""
    gate.same_site(request)
    if request.headers.get("content-type", "").split(";")[0].strip() != "application/json":
        raise HTTPException(status_code=415, detail="Not saved: the page sent no JSON.")
    body = await request.body()
    if len(body) > most:
        raise HTTPException(status_code=413, detail=_TOO_LARGE)
    return _json_of(body)


#: A NUL as JSON writes one, not the six characters typed.
_NUL = re.compile(r"(?<!\\)(?:\\\\)*\\u0000")


def _json_of(body: bytes) -> Any:
    """A page's JSON; 400 when malformed: too deep, or holding half a
    surrogate pair or a NUL, which Postgres takes in no text."""
    try:
        sent = json.loads(body)
        text = json.dumps(sent, ensure_ascii=False)
        text.encode()
        if _NUL.search(text):
            raise ValueError("a NUL")
    except (ValueError, RecursionError):
        raise HTTPException(status_code=400) from None
    return sent


def _made_pools(cards: Any, known: dict[str, Any]) -> set[str]:
    """The panels a Form snapshot's questions name that the page made
    with *+New panel…* (``new-1``), not yet the exercise's."""
    if not isinstance(cards, list):
        return set()
    return {
        pool
        for c in cast(list[Any], cards)
        if isinstance(c, dict)
        and isinstance(pool := cast(dict[str, Any], c).get("pool"), str)
        and pool.startswith("new-")
        and pool not in known
    }


def _form(sent: Any, exercise_id: str, renamed: dict[str, str]) -> dict[str, Any]:
    """The form as Form's *Save* sends it, checked (`form_store.parse`);
    a panel the page made is named by the key ``renamed`` gives it."""
    return form_store.parse(sent, sample_data.people_pools(exercise_id), renamed)


@router.post("/exercises/{exercise_id}/form", name="applydesk_exercise_form_save")
async def exercise_form_save(request: Request, exercise_id: str) -> Response:
    """Form's *Save* (segment AD1N rung 3; every exercise since AD2D): the
    form kept in the database (`form_store.save`), guarded by the revision
    the page opened at."""
    sent = await _page_json(request)
    return await run_in_threadpool(_save_form, request, exercise_id, sent)


def _save_form(request: Request, exercise_id: str, sent: Any) -> Response:
    """Form's *Save*, past the request's own checks: the transaction. A
    panel made with *+New panel…* is stored with it (segment AD2E), or
    not at all."""
    exercise = exercise_or_404(exercise_id)
    identity = current_identity(request)
    if identity is None:
        raise HTTPException(status_code=404)
    got = cast(dict[str, Any], sent) if isinstance(sent, dict) else {}
    opened = got.get("revision")
    if not isinstance(opened, int) or isinstance(opened, bool):
        return JSONResponse({"error": "The form is malformed."}, status_code=400)
    session = db.new_session()
    try:
        actor = people.resolve(session, identity)
        session.commit()
        # The exercise's lock before the panels are read, held until the
        # form is kept, so a Panels save cannot retire a panel a question
        # names in between (Codex on #4171).
        panels_store.lock(session, exercise.public_id)
        wanted = _made_pools(got.get("cards"), sample_data.people_pools(exercise.public_id))
        renamed = panels_store.adopt(session, exercise.public_id, got.get("pools"), wanted, actor)
        form = _form(sent, exercise.public_id, renamed)
        # Both read under the lock, as they stand once any Process save
        # before this one has landed (cold read).
        revision = form_store.save(
            session,
            exercise.public_id,
            form,
            opened,
            actor,
            published=lambda: locks.form_lock(exercise).fixed,
            in_use=lambda: stages.form_reads(stages.plan_of(exercise.public_id)),
        )
        kept = form_store.load(session, exercise.public_id)
        keyed = kept is None or [c.key for c in kept.cards] != [c["key"] for c in form["cards"]]
        session.commit()
    except panels_store.Refused as why:
        session.rollback()
        return JSONResponse({"error": str(why)}, status_code=400)
    except form_store.Refused as why:
        session.rollback()
        return JSONResponse({"error": str(why)}, status_code=409 if why.key == "stale" else 400)
    except (IntegrityError, OperationalError) as error:
        # A concurrent save won: on SQLite the row lock is the file's, so
        # two first saves can meet on a key's unique index.
        session.rollback()
        if not db.lost_a_race(error):
            raise
        return JSONResponse(
            {"error": "Not saved: someone else saved just now; reload and retry."},
            status_code=409,
        )
    finally:
        session.close()
    # A card or a panel keyed anew on saving: the page reloads to hold its
    # keys, or its next Save would key it again. Edits made while the save
    # was on its way cannot be saved before that reload ("strict").
    reload = keyed or bool(renamed)
    return JSONResponse({"saved": True, "reload": reload, "strict": reload, "revision": revision})


@router.post("/exercises/{exercise_id}/process", name="applydesk_exercise_process_save")
async def exercise_process_save(request: Request, exercise_id: str) -> Response:
    """Process's *Save* (segment AD1N rung 4; every exercise since AD2C):
    its stages, gates and outcomes and their rules, kept in the database
    (`process_store.save`), and the emails each item ticks
    (`email_store.save_sends`, segment AD2L)."""
    sent = await _page_json(request)
    return await run_in_threadpool(_save_process, request, exercise_id, sent)


def _save_process(request: Request, exercise_id: str, sent: object) -> Response:
    """Process's *Save*, past the request's own checks: the transaction."""
    exercise = exercise_or_404(exercise_id)
    identity = current_identity(request)
    if identity is None:
        raise HTTPException(status_code=404)
    got = cast(dict[str, Any], sent) if isinstance(sent, dict) else {}
    opened = got.get("revision")
    if not isinstance(opened, int) or isinstance(opened, bool):
        return JSONResponse({"error": "The process is malformed."}, status_code=400)
    session = db.new_session()
    try:
        # Bind the actor and commit first, as Details does.
        actor = people.resolve(session, identity)
        session.commit()
        # The exercise's row lock before its panels are read, so a Panels
        # save cannot retire one between the check and this save (AD2E).
        panels_store.lock(session, exercise.public_id)
        # A panel made with *+New panel…* joins the exercise's panels,
        # stored with the process or not at all (segment AD2E).
        wanted = process_save.made_panels(sent, exercise.public_id)
        renamed = panels_store.adopt(session, exercise.public_id, got.get("pools"), wanted, actor)
        taken = process_store.taken_keys(session, exercise.public_id)
        built, ticks = process_save.build(sent, exercise.public_id, renamed, taken)
        # The dossier's own fields (segment AD4G), before the stages: a
        # save that publishes Create dossiers keeps the fields it defines.
        fields = process_save.dossier_field_list(sent)
        # Cold read: archived or stale is said before anything the fields
        # would refuse.
        process_store.precheck(session, exercise.public_id, opened)
        # Its gates set up in Review Robin, read before the save removes
        # any (segment AD6 rung 5b, §6b).
        set_up = rr_store.set_up_only(session, exercise.public_id)
        # How many dossiers one person may hold, one setting for the
        # exercise (segment AD2K); before the stages, its lock being the
        # Form's as saved (FA2).
        most = process_save.per_person(sent)
        if most is not None:
            candidates.set_per_person(session, exercise.public_id, most, actor)
        # Codex on #4336: fixed only if Create dossiers is published before
        # this save and after it, so a save reverting it to draft may change
        # them; fields first while it is not yet published, else after the
        # stages, whose revert the lock then reads.
        early = fields is not None and not dossier_fields.fixed_in(session, exercise.public_id)
        if early and fields is not None:
            dossier_fields.save_for(session, exercise.public_id, fields, actor)
        process_store.save(
            session,
            exercise.public_id,
            built,
            opened,
            actor,
            # Saved after the stages, the fields this save keeps are what
            # its rules read (Codex on #4338); `recheck_rules` confirms.
            fields=None if early else fields,
            sends=ticks,
        )
        if not early and fields is not None:
            dossier_fields.save_for(session, exercise.public_id, fields, actor)
            # The rules read against the fields this save left (Codex on #4338).
            process_store.recheck_rules(session, exercise.public_id, built)
        # The Form's Who may apply (ruling 84, segment AD2I).
        who = process_save.who_may_apply(sent)
        if who is not None:
            exercise_store.set_eligibility(session, exercise, who, actor)
        # The emails each item ticks, kept with the timeline (segment AD2L).
        email_store.save_sends(session, exercise.public_id, ticks)
        session.flush()
        # A set-up gate it removed has an empty draft there to discard: the
        # page sends each (ruling 80), as the card sends a set-up.
        discards = rr_store.discards(session, set_up)
        session.commit()
    except (
        process_save.Refused,
        panels_store.Refused,
        candidates.Refused,
        exercise_store.Refused,
        dossier_fields.Refused,
    ) as why:
        session.rollback()
        return JSONResponse({"error": str(why)}, status_code=400)
    except process_store.Refused as why:
        session.rollback()
        return JSONResponse({"error": str(why)}, status_code=409 if why.key == "stale" else 400)
    except (IntegrityError, OperationalError) as error:
        # A concurrent save won: on SQLite the row lock is the file's, so
        # two first saves can meet on a key's unique index (cold read).
        session.rollback()
        if not db.lost_a_race(error):
            raise
        return JSONResponse(
            {"error": "Not saved: someone else saved just now; reload and retry."},
            status_code=409,
        )
    finally:
        session.close()
    # A column the page added took the server's key, and a panel it
    # adopted keyed anew: the page reloads to hold the keys kept.
    reply: dict[str, Any] = {"saved": True, "reload": True, "strict": True}
    if discards:
        reply["discards"] = discards
        reply["rrHandoffs"] = _rr_handoffs(request)
    return JSONResponse(reply)


@router.post("/exercises/{exercise_id}/process/problems", name="applydesk_process_problems")
async def process_problems(request: Request, exercise_id: str) -> Response:
    """What each rule on the Process page reads amiss, by its column's key
    (ruling 78: the server checks rules, the page shows it). The page's
    snapshot, as *Save* sends it; nothing is kept."""
    sent = await _page_json(request)
    return await run_in_threadpool(_check_process, exercise_id, sent)


def _check_process(exercise_id: str, sent: Any) -> Response:
    exercise = exercise_or_404(exercise_id)
    made = process_save.made_panels(sent, exercise.public_id)
    try:
        built, _ = process_save.build(sent, exercise.public_id, {k: k for k in made}, checking=True)
        # The dossier fields the page holds, as its Save would keep them
        # (Codex on #4338); none sent leaves the stored ones.
        proposed = process_save.dossier_field_list(sent)
    except process_save.Refused as why:
        return JSONResponse({"error": str(why)}, status_code=400)
    plan = stages.Plan(stages.form_keyed(built, exercise.public_id), (), exercise.public_id)
    forms = sample_data.rule_lists(
        exercise.public_id, None if proposed is None else [f for f in proposed if f.key]
    )
    return JSONResponse(
        {"problems": {c.key: list(stages.rule_problems(plan, c, forms)) for c in plan.columns}}
    )


@router.get("/exercises/{exercise_id}/candidates/search", name="applydesk_candidates_search")
def candidates_search(request: Request, exercise_id: str, q: str = "") -> Response:
    """Create dossiers' people search (ruling 75): people on record,
    then the directory's not on record; those listed as often as allowed
    left out (segment AD2K)."""
    return _people_search(request, exercise_id, q, candidates)


@router.get("/exercises/{exercise_id}/invitees/search", name="applydesk_invitees_search")
def invitees_search(request: Request, exercise_id: str, q: str = "") -> Response:
    """The Form's invite list's people search (ruling 84, segment AD2I), as
    Create dossiers'; those invited already left out."""
    return _people_search(request, exercise_id, q, invitees)


def _people_search(request: Request, exercise_id: str, q: str, svc: Any) -> Response:
    exercise = exercise_or_404(exercise_id)
    session = db.new_session()
    try:
        listed = svc.full(session, exercise.public_id)
        found = allowlist.search(session, q, lambda: directory.for_request(request), exclude=listed)
    finally:
        session.close()
    return JSONResponse(
        {
            "on_record": [
                {"id": p.id, "name": p.display_name or "", "email": p.email or ""}
                for p in found.on_record
            ],
            "directory": [
                {
                    "object_id": u.id,
                    "name": u.display_name,
                    "address": u.mail or u.user_principal_name,
                    # The sign-in name the search may have matched, so the
                    # typeahead can offer it (Codex on #4255).
                    "upn": u.user_principal_name or "",
                }
                for u in found.in_directory
            ],
            "directory_failed": bool(found.directory_failed),
        }
    )


#: An upload held because Graph refused the sign-in as expired (segment
#: AD2Y, as Review Robin's 20G): nothing was saved.
RENEW = (
    "Your sign-in has expired, so the directory could not be asked and nothing was "
    "saved. Sign in again, then upload the file again."
)

#: Panels' Save held the same way (segment AD2Y).
RENEW_SAVE = (
    "Your sign-in has expired, so the directory could not be asked and nothing was "
    "saved. Sign in again, then save again."
)

#: Why addresses went unchecked, in the upload's words.
_UNCHECKED = {
    directory_check.NO_TOKEN: "this sign-in carries no directory access",
    "forbidden": "the directory refused this sign-in",
    "throttled": "the directory was busy",
    "timeout": "the lookup ran out of time",
}


def directory_line(counts: directory_check.Counts, reason: str) -> str:
    """What the directory said of an upload's addresses, in one line
    (segment AD2Y): found, not found, ambiguous, not checked and why."""
    if not (
        counts.found or counts.not_found or counts.ambiguous or counts.not_checked or counts.held
    ):
        return ""
    parts = [f"Directory: {counts.found} found"]
    if counts.not_found:
        parts.append(f"{counts.not_found} not found")
    if counts.ambiguous:
        parts.append(f"{counts.ambiguous} matching more than one account")
    if counts.held:
        parts.append(f"{counts.held} on an account already on record under another address")
    if counts.not_checked:
        why = _UNCHECKED.get(reason, "the directory could not be reached")
        parts.append(f"{counts.not_checked} not checked ({why})")
    kept = " Those not found are kept, unverified." if counts.not_found else ""
    return ", ".join(parts) + "." + kept


#: *Recheck* held the same way (segment AD2Y).
RENEW_RECHECK = (
    "Your sign-in has expired, so the directory could not be asked. Sign in again, then recheck."
)


def recheck_line(counts: directory_check.Counts, reason: str) -> str:
    """What *Recheck* came to, in one line (segment AD2Y)."""
    line = directory_line(counts, reason)
    return f"Rechecked. {line}" if line else "Everyone here is already verified."


def _recheck_lookup(
    request: Request, public_id: str, person_ids: Callable[[Session, str], list[int]]
) -> directory_check.Lookup:
    """A list's pending people looked up in the directory (segment AD2Y),
    read in a session of its own so no transaction waits on the directory."""
    asking = db.new_session()
    try:
        pending = directory_check.pending_addresses(asking, person_ids(asking, public_id))
    finally:
        asking.close()
    return directory_check.look_up(_directory_or_none(request), pending)


def _directory_or_none(request: Request) -> Finder | None:
    """The request's directory, or None when there is none to ask (no
    token, or a sign-in with no tenant to bind an account in: cold read):
    an upload then saves, every address not checked."""
    signed_in = current_identity(request)
    if signed_in is None or not (signed_in.tenant_id or "").strip():
        return None
    try:
        return directory.for_request(request)
    except GraphError:
        return None


@router.post("/exercises/{exercise_id}/candidates", name="applydesk_candidates_change")
async def candidates_change(request: Request, exercise_id: str) -> Response:
    """Create dossiers' changes (rulings 77, 83): add an entry for
    someone picked in the search, remove an entry, or upload a CSV; the
    list as it now stands."""
    sent = await _page_json(request)
    return await run_in_threadpool(_change_list, request, exercise_id, sent, candidates)


@router.post("/exercises/{exercise_id}/invitees", name="applydesk_invitees_change")
async def invitees_change(request: Request, exercise_id: str) -> Response:
    """The Form's invite list's changes (ruling 84, segment AD2I): invite
    someone picked in the search, take one off, or upload a CSV; the list
    as it now stands."""
    sent = await _page_json(request)
    return await run_in_threadpool(_change_list, request, exercise_id, sent, invitees)


def _listed_json(rows: tuple[candidates.Listed, ...], zone: str) -> list[dict[str, object]]:
    return [
        {
            "id": c.id,
            "person_id": c.person_id,
            "title": c.title,
            "name": c.name,
            "email": c.email,
            "via": c.via,
            "verified": c.verified,
            "added": clock.short_at(c.added_at, zone),
        }
        for c in rows
    ]


def _change_list(request: Request, exercise_id: str, sent: Any, svc: Any) -> Response:
    """A people list's change, Create dossiers' or the Form's invitees'."""
    exercise = exercise_or_404(exercise_id)
    identity = current_identity(request)
    if identity is None:
        raise HTTPException(status_code=404)
    got = cast(dict[str, Any], sent) if isinstance(sent, dict) else {}
    action = got.get("action")
    lookup = directory_check.Lookup()
    if action in ("csv", "csv_preview") and isinstance(got.get("text"), str):
        # Segment AD2Y: the file's addresses asked of the directory before
        # anything is written; an expired sign-in saves nothing. A preview
        # asks too, so it matches rows as the upload will (Codex on #4337).
        lookup = directory_check.look_up(
            _directory_or_none(request), candidates.csv_addresses(got["text"])
        )
        if lookup.stop:
            return JSONResponse({"error": RENEW, "renew": True}, status_code=400)
    elif action == "recheck":
        # Segment AD2Y: the list's pending people asked of the directory
        # again, before the transaction that binds those found.
        lookup = _recheck_lookup(request, exercise.public_id, svc.person_ids)
        if lookup.stop:
            return JSONResponse({"error": RENEW_RECHECK, "renew": True}, status_code=400)
    session = db.new_session()
    said = ""
    bad: tuple[str, ...] = ()
    try:
        actor = people.resolve(session, identity)
        session.commit()
        count = got.get("count")
        if (
            svc is candidates
            and count is not None
            and (not isinstance(count, int) or isinstance(count, bool))
        ):
            # Codex on #4265: a count that is not a whole number refuses the
            # add rather than falling back to one dossier.
            raise candidates.Refused(
                f"Dossiers per person is a whole number from 1 to {candidates.MAX_PER_PERSON}."
            )

        def put(person: Person) -> str:
            # Create dossiers' Add makes as many dossiers as its box says
            # (author, 2026-11-27); an invitee is one.
            if isinstance(count, int) and not isinstance(count, bool) and svc is candidates:
                n = candidates.add_many(session, exercise.public_id, person, "search", actor, count)
                return f"Added {n} {'dossier' if n == 1 else 'dossiers'}."
            return (
                "Added."
                if svc.add(session, exercise.public_id, person, "search", actor)
                else svc.already(session, exercise.public_id)
            )

        if action == "add" and is_row_id(got.get("person_id")):
            person = session.get(Person, got["person_id"])
            if person is None:
                raise candidates.Refused("That person is no longer on record; search again.")
            said = put(person)
        elif (
            action == "add"
            and isinstance(got.get("object_id"), str)
            and isinstance(got.get("address"), str)
        ):
            tenant = (identity.tenant_id or "").strip()
            if not tenant:
                raise candidates.Refused("The directory cannot be searched from this sign-in.")
            address, object_id = got["address"], got["object_id"]
            found = next(
                (
                    u
                    for u in directory.for_request(request).find_users(address)
                    if u.id == object_id
                ),
                None,
            )
            if found is None:
                raise candidates.Refused("The directory no longer has that account; search again.")
            person = people.from_directory(session, found, tenant, actor)
            said = put(person)
        elif action == "remove" and is_row_id(got.get("entry_id")):
            said = (
                "Removed."
                if svc.remove(session, exercise.public_id, got["entry_id"], actor)
                else "Not on the list: removed already."
            )
        elif action == "recheck":
            counts = directory_check.recheck(
                session,
                candidates.exercise_row(session, exercise.public_id, lock=True),
                lookup,
                (identity.tenant_id or "").strip(),
                actor,
                listed="candidates" if svc is candidates else "invitees",
            )
            said = recheck_line(counts, lookup.unchecked_reason)
        elif action == "csv_preview" and svc is candidates and isinstance(got.get("text"), str):
            # Segment AD4G: what Upsert and Replace would each do, or the
            # file's bad rows; nothing written.
            seen = dossier_upload.preview(
                session,
                exercise.public_id,
                got["text"],
                actor,
                lookup=lookup,
                tenant_id=(identity.tenant_id or "").strip(),
            )
            return JSONResponse(
                {
                    "preview": {
                        "rows": seen.rows,
                        "bad": list(seen.bad),
                        "ignored": list(seen.ignored),
                        "adds": seen.adds,
                        "changes": seen.changes,
                        "removes": seen.removes,
                    }
                }
            )
        elif action == "csv" and svc is candidates and isinstance(got.get("text"), str):
            mode = got.get("mode", "upsert")
            if mode not in dossier_upload.MODES:
                raise candidates.Refused("That change is malformed.")
            put_in = dossier_upload.apply(
                session,
                exercise.public_id,
                got["text"],
                mode,
                actor,
                lookup=lookup,
                tenant_id=(identity.tenant_id or "").strip(),
            )
            said = (
                ", ".join(
                    [f"{put_in.added} added"]
                    + ([f"{put_in.changed} changed"] if put_in.changed else [])
                    + ([f"{put_in.unchanged} unchanged"] if put_in.unchanged else [])
                    + ([f"{put_in.removed} removed"] if put_in.removed else [])
                )
                + ". "
                + (f"Columns not read: {', '.join(put_in.ignored)}. " if put_in.ignored else "")
                + directory_line(put_in.directory, put_in.unchecked_reason)
            ).strip()
        elif action == "csv" and isinstance(got.get("text"), str):
            done = svc.import_csv(
                session,
                exercise.public_id,
                got["text"],
                actor,
                lookup=lookup,
                tenant_id=(identity.tenant_id or "").strip(),
            )
            said = (
                f"{done.added} added"
                + (f", {done.already} listed already" if done.already else "")
                + ". "
                + directory_line(done.directory, done.unchecked_reason)
            ).strip()
            bad = done.bad
        else:
            raise candidates.Refused("That change is malformed.")
        session.commit()
        listed = svc.listing(session, exercise.public_id)
    except dossier_upload.BadRows as why:
        session.rollback()
        return JSONResponse({"error": str(why), "bad": list(why.rows)}, status_code=400)
    except candidates.Refused as why:
        session.rollback()
        return JSONResponse({"error": str(why)}, status_code=400)
    except GraphError:
        session.rollback()
        return JSONResponse(
            {"error": "The directory could not be reached; try again."}, status_code=400
        )
    except (IntegrityError, OperationalError) as error:
        session.rollback()
        if not db.lost_a_race(error):
            raise
        return JSONResponse(
            {"error": "Someone else changed the list just now; try again."}, status_code=409
        )
    finally:
        session.close()
    return JSONResponse(
        {
            "said": said,
            "bad": list(bad),
            "candidates": _listed_json(listed, sample_data.timezone(exercise)),
            "directory": lookup.counts.as_dict(),
        }
    )


def _per_person_of(public_id: str) -> int:
    session = db.new_session()
    try:
        return candidates.per_person(session, public_id)
    finally:
        session.close()


def _hand_rows(public_id: str, section: str) -> dict[str, Any]:
    """Create dossiers' entries for the Dossiers page's one table (author,
    2026-11-27): ``hand_minted``, by their dossier's ID, label its rows;
    ``hand_pending``, those with no dossier yet, are rows of their own;
    ``verified_email`` says whose address is a directory account's."""
    rows = dossiers.hand_rows(public_id) if section == "dossiers" else ()
    bound = dossiers.verified_emails(public_id) if section == "dossiers" else frozenset[str]()

    def verified_email(email: str) -> bool:
        return people.email_key(email) in bound

    return {
        "hand_minted": {h.dossier_id: h for h in rows if h.dossier_id},
        "hand_pending": tuple(h for h in rows if not h.dossier_id),
        # A bound applicant's or entry's address is a pill (author,
        # 2026-11-28), as Panels and Process show a verified one.
        "verified_email": verified_email,
    }


def _told(public_id: str) -> dict[str, notices.Told]:
    session = db.new_session()
    try:
        return notices.told(session, public_id)
    finally:
        session.close()


def _invitees_of(public_id: str) -> tuple[candidates.Listed, ...]:
    session = db.new_session()
    try:
        return invitees.listing(session, public_id)
    finally:
        session.close()


def _dfields_fixed(public_id: str) -> bool:
    """Whether the dossier fields are fixed: Create dossiers published."""
    return dossier_fields.fixed_of(public_id)


def _candidates_of(public_id: str) -> tuple[candidates.Listed, ...]:
    session = db.new_session()
    try:
        return candidates.listing(session, public_id)
    finally:
        session.close()


#: The largest table *Apply rules* sends, in bytes: every row's settable
#: cells, a few dozen bytes each.
_PROPOSAL_BODY = 4 * 1024 * 1024
#: A Lock's too, which may carry a note and next steps for every row.
_CELLS_BODY = 16 * 1024 * 1024


@router.post("/exercises/{exercise_id}/dossiers/redraft", name="applydesk_dossiers_redraft")
async def dossiers_redraft(request: Request, exercise_id: str) -> Response:
    """Dossiers' *Return to draft* (segment AD4D rung 5; rulings 45, 49):
    the applications named, each returned on its own; those refused are
    named with why, and the rest returned."""
    sent = await _page_json(request)
    return await run_in_threadpool(_redraft, request, exercise_id, sent)


def _redraft(request: Request, exercise_id: str, sent: Any) -> Response:
    exercise_or_404(exercise_id)
    identity = current_identity(request)
    if identity is None:
        raise HTTPException(status_code=404)
    got = cast(dict[str, Any], sent) if isinstance(sent, dict) else {}
    names = got.get("applications")
    reason = got.get("reason", "")
    if (
        not isinstance(names, list)
        or not names
        or len(cast(list[Any], names)) > 2000
        or not all(isinstance(n, str) for n in cast(list[Any], names))
        or not isinstance(reason, str)
    ):
        return JSONResponse({"error": "Nothing to return to draft."}, status_code=400)
    session = db.new_session()
    try:
        actor = people.resolve(session, identity)
        returned, refused = submissions.return_many(
            session, exercise_id, cast(list[str], names), actor, reason
        )
        session.commit()
    except submissions.Refused as why:
        session.rollback()
        return JSONResponse({"error": str(why)}, status_code=409)
    except (IntegrityError, OperationalError) as error:
        # Another change won (two returns overlapping): reload and try
        # again, as the other operator writes say (cold read).
        session.rollback()
        if not db.lost_a_race(error):
            raise
        return JSONResponse(
            {"error": "Not returned: the page has moved on. Reload and try again."}, status_code=409
        )
    finally:
        session.close()
    return JSONResponse({"returned": list(returned), "refused": refused})


@router.post("/exercises/{exercise_id}/dossiers/proposal", name="applydesk_dossiers_proposal")
async def dossiers_proposal(request: Request, exercise_id: str) -> Response:
    """Dossiers' *Apply rules* (ruling 78): what the server's rule engine
    would change in the table the page sends (each row's settable cells,
    value and hand mark), as a proposal. Changes nothing."""
    gate.same_site(request)
    if request.headers.get("content-type", "").split(";")[0].strip() != "application/json":
        raise HTTPException(status_code=415)
    body = await request.body()
    if len(body) > _PROPOSAL_BODY:
        raise HTTPException(status_code=413)
    sent = _json_of(body)
    return await run_in_threadpool(_propose, exercise_id, sent)


def _table_sent(v: Any) -> dict[str, dict[str, tuple[str, bool]]] | None:
    """The page's cells, ``{app: {key: [value, hand]}}``, else None."""
    if not isinstance(v, dict):
        return None
    out: dict[str, dict[str, tuple[str, bool]]] = {}
    for app, held in cast(dict[Any, Any], v).items():
        if not isinstance(app, str) or not isinstance(held, dict):
            return None
        own: dict[str, tuple[str, bool]] = {}
        for key, cell in cast(dict[Any, Any], held).items():
            if not (
                isinstance(key, str) and isinstance(cell, list) and len(cast(list[Any], cell)) == 2
            ):
                return None
            value, hand = cast(list[Any], cell)
            if (
                not isinstance(value, str) or not isinstance(hand, bool) or len(value) > 500
            ):  # an outcome value's limit
                return None
            own[key] = (value, hand)
        out[app] = own
    return out


def _propose(exercise_id: str, sent: Any) -> Response:
    exercise = exercise_or_404(exercise_id)
    got = cast(dict[str, Any], sent) if isinstance(sent, dict) else {}
    table = _table_sent(got.get("cells"))
    only, hand = got.get("only_pending"), got.get("replace_hand")
    if table is None or not isinstance(only, bool) or not isinstance(hand, bool):
        return JSONResponse({"error": "The table sent is malformed."}, status_code=400)
    plan = stages.plan_of(exercise.public_id)
    columns = rules.columns_of(plan, lambda gate: locks.cells_lock(exercise, gate).fixed)
    rows = rules.rows_of(
        plan,
        sample_data.answers_of(exercise.public_id),
        table,
        dossier_fields.rule_values(exercise.public_id),
    )
    proposal = rules.propose(columns, rows, only_pending=only, replace_hand=hand)
    return JSONResponse(
        {
            "changes": [
                {"app": c.app, "key": c.key, "from": c.old, "to": c.new} for c in proposal.changes
            ],
            "skipped": list(proposal.skipped),
        }
    )


@router.post("/exercises/{exercise_id}/dossiers/cells", name="applydesk_dossiers_cells")
async def dossiers_cells(request: Request, exercise_id: str) -> Response:
    """Dossiers' *Lock* (segment AD2H rung 4): the cells changed since
    *Unlock*, kept in one transaction, guarded by the revision the page
    opened at (`cells.save`)."""
    gate.same_site(request)
    if request.headers.get("content-type", "").split(";")[0].strip() != "application/json":
        raise HTTPException(status_code=415)
    body = await request.body()
    if len(body) > _CELLS_BODY:
        raise HTTPException(status_code=413)
    sent = _json_of(body)
    return await run_in_threadpool(_save_cells, request, exercise_id, sent)


def _changes_sent(v: Any) -> tuple[cells.Change, ...] | None:
    """The page's changed cells, ``[{row, key, value, how}]``, else None."""
    if not isinstance(v, list) or len(cast(list[Any], v)) > 100_000:
        return None
    out: list[cells.Change] = []
    for item in cast(list[Any], v):
        if not isinstance(item, dict):
            return None
        got = cast(dict[str, Any], item)
        fields = [got.get(k) for k in ("row", "key", "value", "how")]
        if not all(isinstance(f, str) and len(f) <= 500 for f in fields):
            return None
        row, key, value, how = cast(list[str], fields)
        out.append(cells.Change(row, key, value, how))
    return tuple(out)


#: A ``datetime-local`` field's value, its year within four digits a zone
#: can shift.
_WALL = re.compile(r"[12][0-9]{3}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}")


def _releases_sent(v: Any) -> tuple[cells.Release, ...] | None:
    """The page's changed releases, ``[{key, on, opens, reason, email}]``, ``opens``
    a time on the exercise's wall clock or "" for now, else None."""
    if v is None:
        return ()
    if not isinstance(v, list) or len(cast(list[Any], v)) > 1000:
        return None
    out: list[cells.Release] = []
    for item in cast(list[Any], v):
        if not isinstance(item, dict):
            return None
        got = cast(dict[str, Any], item)
        key, on, opens = got.get("key"), got.get("on"), got.get("opens", "")
        why, email = got.get("reason", ""), got.get("email", False)
        if not isinstance(why, str) or len(why) > 500 or not isinstance(email, bool):
            return None
        if not isinstance(key, str) or len(key) > 500 or not isinstance(on, bool):
            return None
        if not isinstance(opens, str) or (opens and not _WALL.fullmatch(opens)):
            return None
        try:
            when = datetime.fromisoformat(opens) if opens else None
        except ValueError:  # a day or an hour that does not exist
            return None
        out.append(cells.Release(key, on, when, why, email))
    return tuple(out)


def _texts_sent(v: Any) -> tuple[cells.TextChange, ...] | None:
    """The page's changed texts, ``[{row, key, note, next}]``, else None.
    Their length is `cells.save`'s to refuse, in words."""
    if v is None:
        return ()
    if not isinstance(v, list) or len(cast(list[Any], v)) > 100_000:
        return None
    out: list[cells.TextChange] = []
    for item in cast(list[Any], v):
        if not isinstance(item, dict):
            return None
        got = cast(dict[str, Any], item)
        fields = [got.get(k) for k in ("row", "key", "note", "next")]
        if not all(isinstance(f, str) for f in fields):
            return None
        row, key, note, next_steps = cast(list[str], fields)
        if len(row) > 500 or len(key) > 500:
            return None
        out.append(cells.TextChange(row, key, cells.Texts(note, next_steps)))
    return tuple(out)


def _release_owed(exercise: sample_data.Exercise, outcome: stages.Outcome) -> str:
    """Why an outcome cannot be released now: its emails owed (AD-21), or
    nobody for its release to reach (segment AD7A, R8)."""
    lock = locks.release_lock(exercise, outcome)
    return lock.reason or lock.owed


def _save_cells(request: Request, exercise_id: str, sent: Any) -> Response:
    exercise = exercise_or_404(exercise_id)
    identity = current_identity(request)
    if identity is None:
        raise HTTPException(status_code=404)
    got = cast(dict[str, Any], sent) if isinstance(sent, dict) else {}
    changes, revision = _changes_sent(got.get("cells")), got.get("revision")
    releases, texts = _releases_sent(got.get("releases")), _texts_sent(got.get("texts"))
    waiting, reason = got.get("waiting", []), got.get("reason", "")
    email = got.get("email", False)  # a page opened before segment AD7B asks for none
    if (
        changes is None
        or releases is None
        or texts is None
        or not isinstance(revision, int)
        or isinstance(revision, bool)
        or not isinstance(waiting, list)
        or not isinstance(reason, str)
        or len(reason) > 500
        or not isinstance(email, bool)
    ):
        return JSONResponse({"error": "The table sent is malformed."}, status_code=400)
    session = db.new_session()
    try:
        actor = people.resolve(session, identity)
        saved = cells.save(
            session,
            exercise.public_id,
            revision,
            changes,
            actor,
            lambda g: locks.cells_lock(exercise, g).fixed,
            sample_data.moment(exercise),
            releases,
            functools.partial(_release_owed, exercise),
            frozenset(k for k in cast(list[Any], waiting) if isinstance(k, str)),
            reason,
            texts,
            email,
        )
        session.commit()
    except cells.Refused as why:
        session.rollback()
        return JSONResponse({"error": str(why)}, status_code=409)
    except (IntegrityError, OperationalError) as error:
        # Another Lock won the race: reload and try again (cold read).
        session.rollback()
        if not db.lost_a_race(error):
            raise
        return JSONResponse(
            {"error": "Not saved: the table was saved since this page opened. Reload to see it."},
            status_code=409,
        )
    finally:
        session.close()
    return JSONResponse({"revision": saved})


@router.get("/exercises/{exercise_id}/panels/search", name="applydesk_panels_search")
def panels_search(request: Request, exercise_id: str, q: str = "") -> Response:
    """Panels' typeahead (segment AD2Y): the people a name or address
    finds, as [name, email], those on record and bound first, then the
    directory's; a person picked here is already found."""
    exercise_or_404(exercise_id)
    session = db.new_session()
    try:
        found = allowlist.search(session, q, lambda: directory.for_request(request))
    finally:
        session.close()
    picked: list[list[str]] = [
        [p.display_name or p.email or "", p.email or ""]
        for p in found.on_record
        if p.object_id and p.email
    ]
    picked += [[u.display_name, u.mail or u.user_principal_name] for u in found.in_directory]
    return JSONResponse({"people": picked, "directory_failed": bool(found.directory_failed)})


@router.post("/exercises/{exercise_id}/panels/lookup", name="applydesk_panels_lookup")
async def panels_lookup(request: Request, exercise_id: str) -> Response:
    """Panels' CSV and typed addresses asked of the directory (segment
    AD2Y): each found one as [name, mail], by its address as sent, and
    the line an upload shows. Nothing is saved: Save binds them."""
    sent = await _page_json(request)
    return await run_in_threadpool(_lookup_panels, request, exercise_id, sent)


def _lookup_panels(request: Request, exercise_id: str, sent: object) -> Response:
    exercise_or_404(exercise_id)
    got = cast(dict[str, Any], sent) if isinstance(sent, dict) else {}
    raw = got.get("addresses")
    if not isinstance(raw, list) or len(cast(list[Any], raw)) > candidates.MAX_ROWS:
        return JSONResponse({"error": "The addresses are malformed."}, status_code=400)
    addresses = [a for a in cast(list[Any], raw) if isinstance(a, str)]
    lookup = directory_check.look_up(_directory_or_none(request), addresses)
    if lookup.stop:
        return JSONResponse({"error": RENEW, "renew": True}, status_code=400)
    found: dict[str, list[str]] = {}
    for address in addresses:
        outcome = lookup.resolved(address)
        if outcome is not None and outcome.user is not None:
            user = outcome.user
            found[address] = [user.display_name, user.mail or user.user_principal_name]
    return JSONResponse(
        {
            "found": found,
            "said": directory_line(lookup.counts, lookup.unchecked_reason),
            "not_checked": lookup.counts.not_checked,
        }
    )


@router.post("/exercises/{exercise_id}/panels/recheck", name="applydesk_panels_recheck")
async def panels_recheck(request: Request, exercise_id: str) -> Response:
    """Panels' *Recheck* (segment AD2Y): the saved roster's pending people
    asked of the directory again, those found bound; the page reloads."""
    await _page_json(request)
    return await run_in_threadpool(_recheck_panels, request, exercise_id)


def _recheck_panels(request: Request, exercise_id: str) -> Response:
    exercise = exercise_or_404(exercise_id)
    identity = current_identity(request)
    if identity is None:
        raise HTTPException(status_code=404)
    lookup = _recheck_lookup(request, exercise.public_id, panels_store.person_ids)
    if lookup.stop:
        return JSONResponse({"error": RENEW_RECHECK, "renew": True}, status_code=400)
    session = db.new_session()
    try:
        actor = people.resolve(session, identity)
        session.commit()  # as `_change_list`: no person row held while it waits
        row = candidates.exercise_row(session, exercise.public_id, lock=True)
        counts = directory_check.recheck(
            session, row, lookup, (identity.tenant_id or "").strip(), actor, listed="panels"
        )
        session.commit()
    except candidates.Refused as why:
        session.rollback()
        return JSONResponse({"error": str(why)}, status_code=400)
    except (IntegrityError, OperationalError) as error:
        session.rollback()
        if not db.lost_a_race(error):
            raise
        return JSONResponse(
            {"error": "Someone else changed these people just now; try again."}, status_code=409
        )
    finally:
        session.close()
    return JSONResponse({"said": recheck_line(counts, lookup.unchecked_reason)})


@router.post("/exercises/{exercise_id}/panels", name="applydesk_exercise_panels_save")
async def exercise_panels_save(request: Request, exercise_id: str) -> Response:
    """Panels' *Save* (segment AD1N rung 5; every exercise since AD2E): its
    panels and roster, kept in the database (`panels_store.save`), so
    Form's questions and Process's gates pick from them."""
    sent = await _page_json(request)
    return await run_in_threadpool(_save_panels, request, exercise_id, sent)


def _save_panels(request: Request, exercise_id: str, sent: object) -> Response:
    """Panels' *Save*, past the request's own checks: the transaction."""
    exercise = exercise_or_404(exercise_id)
    identity = current_identity(request)
    if identity is None:
        raise HTTPException(status_code=404)
    got = cast(dict[str, Any], sent) if isinstance(sent, dict) else {}
    opened = got.get("revision")
    if not isinstance(opened, int) or isinstance(opened, bool):
        return JSONResponse({"error": "The panels are malformed."}, status_code=400)
    # Segment AD2Y: the members no bound person holds are asked of the
    # directory before the save's transaction; an expired sign-in saves
    # nothing.
    asking = db.new_session()
    try:
        unbound = panels_store.unbound_addresses(asking, sent)
    finally:
        asking.close()
    lookup = directory_check.look_up(_directory_or_none(request), unbound)
    if lookup.stop:
        return JSONResponse({"error": RENEW_SAVE, "renew": True}, status_code=400)
    session = db.new_session()
    try:
        actor = people.resolve(session, identity)
        session.commit()
        revision = panels_store.save(
            session,
            exercise.public_id,
            sent,
            opened,
            actor,
            lambda: frozenset(stages.panel_uses(exercise.public_id)),
            lookup=lookup,
            tenant_id=(identity.tenant_id or "").strip(),
        )
        session.commit()
    except panels_store.Refused as why:
        session.rollback()
        return JSONResponse({"error": str(why)}, status_code=409 if why.key == "stale" else 400)
    except (IntegrityError, OperationalError) as error:
        session.rollback()
        if not db.lost_a_race(error):
            raise
        return JSONResponse(
            {"error": "Not saved: someone else saved just now; reload and retry."},
            status_code=409,
        )
    finally:
        session.close()
    # A panel made on the page has its own key now: the page reloads to
    # hold it, or its next Save would key it anew (cold read). The new
    # revision rides along, so a page that kept edits made during the save
    # can save them next (AD2E cold read).
    return JSONResponse({"saved": True, "reload": True, "revision": revision})


@router.post("/exercises/{exercise_id}/emails", name="applydesk_exercise_email_save")
async def exercise_email_save(request: Request, exercise_id: str) -> Response:
    """An Emails card's *Save* (segment AD1N rung 6; every exercise since
    AD2L): one template, by the item and audience Process owes it for,
    kept in the database (`email_store.save_template`)."""
    sent = await _page_json(request)
    return await run_in_threadpool(_save_email, request, exercise_id, sent)


def _save_email(request: Request, exercise_id: str, sent: Any) -> Response:
    """An Emails card's *Save*, past the request's own checks."""
    exercise = exercise_or_404(exercise_id)
    identity = current_identity(request)
    if identity is None:
        raise HTTPException(status_code=404)
    got = cast(dict[str, Any], sent) if isinstance(sent, dict) else {}
    item, audience, name = got.get("item"), got.get("audience"), got.get("name")
    subject, body = got.get("subject"), got.get("body")
    opened, version = got.get("revision"), got.get("version")
    if (
        not isinstance(subject, str)
        or not isinstance(body, str)
        or not isinstance(version, int)
        or isinstance(version, bool)
        or not isinstance(opened, int)
        or isinstance(opened, bool)
    ):
        return JSONResponse({"error": "The email is malformed."}, status_code=400)

    def owed_now() -> workflow.Email | None:
        return next(
            (
                e
                for e in (
                    *workflow.emails(exercise.public_id),
                    *workflow.usual_emails(exercise.public_id),
                )
                if (e.item, e.audience, e.name) == (item, audience, name)
            ),
            None,
        )

    owed = owed_now()
    if owed is None:
        return JSONResponse(
            {"error": "That email is not one Process owes now: reload Emails."},
            status_code=400,
        )
    if owed.usual and not (subject.strip() and body.strip()):
        return JSONResponse(
            {"error": "Not saved: it needs a subject and a body. Reset to default fills both."},
            status_code=400,
        )
    bad = workflow.foreign_tags(owed.kind, subject + "\n" + body)
    if bad:
        tags = ", ".join(f"${t}" for t in bad)
        return JSONResponse({"error": f"{tags} is not a tag of this email."}, status_code=400)
    session = db.new_session()
    try:
        actor = people.resolve(session, identity)
        session.commit()
        # Under the exercise's lock: a page opened before Process last saved
        # names outcomes by keys that may now be another's, even under the
        # same name (Codex on #4028); and the email must still be owed.
        kept = email_store.save_template(
            session,
            exercise.public_id,
            (owed.item, owed.audience),
            subject,
            body,
            version,
            actor,
            owed=lambda: (
                opened == workflow.process_revision(exercise.public_id) and owed_now() is not None
            ),
        )
        session.commit()
    except email_store.Refused as why:
        session.rollback()
        return JSONResponse({"error": str(why)}, status_code=409 if why.key == "stale" else 400)
    except panels_store.Refused as why:
        # The exercise deleted after the page's lookup (cold read).
        session.rollback()
        return JSONResponse({"error": str(why)}, status_code=400)
    except (IntegrityError, OperationalError) as error:
        # Two first saves of one template can meet on its unique index.
        session.rollback()
        if not db.lost_a_race(error):
            raise
        return JSONResponse(
            {"error": "Not saved: someone else saved just now; reload and retry."},
            status_code=409,
        )
    finally:
        session.close()
    return JSONResponse(
        {"saved": True, "written": bool(subject.strip() and body.strip()), "version": kept}
    )


@router.post("/exercises/{exercise_id}/visibility", name="applydesk_exercise_visibility_save")
async def exercise_visibility_save(request: Request, exercise_id: str) -> Response:
    """The Visibility page's *Save* (segment AD2V rung 4): every view,
    each outcome view's mode and each item's ceiling, guarded by the
    revision the page opened at (`visibility.save`)."""
    sent = await _page_json(request)
    return await run_in_threadpool(_save_visibility, request, exercise_id, sent)


def _str_map(got: Any) -> dict[str, str] | None:
    if not isinstance(got, dict):
        return None
    out = cast(dict[Any, Any], got)
    if not all(isinstance(k, str) and isinstance(v, str) for k, v in out.items()):
        return None
    return cast(dict[str, str], out)


def _save_visibility(request: Request, exercise_id: str, sent: Any) -> Response:
    """The Visibility page's *Save*, past the request's own checks."""
    exercise = exercise_or_404(exercise_id)
    identity = current_identity(request)
    if identity is None:
        raise HTTPException(status_code=404)
    got = cast(dict[str, Any], sent) if isinstance(sent, dict) else {}
    opened, raw_items = got.get("revision"), got.get("items")
    modes, ceilings = _str_map(got.get("modes")), _str_map(got.get("ceilings"))
    items: dict[str, list[str]] = {}
    if isinstance(raw_items, dict):
        for view, keys in cast(dict[Any, Any], raw_items).items():
            if not isinstance(view, str) or not isinstance(keys, list):
                items = {}
                raw_items = None
                break
            listed = cast(list[Any], keys)
            if not all(isinstance(k, str) for k in listed):
                raw_items = None
                break
            items[view] = cast(list[str], listed)
    if (
        not isinstance(opened, int)
        or isinstance(opened, bool)
        or raw_items is None
        or not isinstance(raw_items, dict)
        or modes is None
        or ceilings is None
    ):
        return JSONResponse({"error": "The views are malformed."}, status_code=400)
    session = db.new_session()
    try:
        actor = people.resolve(session, identity)
        session.commit()

        # The ceilings' and modes' keys, read before the lock (a key gone
        # meanwhile is refused); every cell is checked under it.
        before = visibility_grid.grid(exercise.public_id)
        offered: list[frozenset[tuple[str, str]]] = []

        def allowed(view: str, item: str) -> bool:
            # Read once, under the lock, on the first cell: the grid as it
            # stands now (Codex on #4463: never rebuilt per cell).
            if not offered:
                offered.append(visibility_grid.offers(visibility_grid.grid(exercise.public_id)))
            return (view, item) in offered[0]

        kept = visibility.save(
            session,
            exercise.public_id,
            opened,
            items,
            modes,
            ceilings,
            actor,
            allowed=allowed,
            ceilinged=visibility_grid.ceilinged(before),
            outcome_views=frozenset(v.key for v in before.views if v.outcome),
        )
        session.commit()
    except visibility.Refused as why:
        session.rollback()
        return JSONResponse({"error": str(why)}, status_code=409 if why.key == "stale" else 400)
    except panels_store.Refused as why:
        session.rollback()
        return JSONResponse({"error": str(why)}, status_code=400)
    except (IntegrityError, OperationalError) as error:
        session.rollback()
        if not db.lost_a_race(error):
            raise
        return JSONResponse(
            {"error": "Not saved: someone else saved just now; reload and retry."},
            status_code=409,
        )
    finally:
        session.close()
    return JSONResponse({"saved": True, "revision": kept})


@router.post("/exercises/{exercise_id}/details", name="applydesk_exercise_details")
async def exercise_details(request: Request, exercise_id: str) -> Response:
    """Details' *Lock* (segment AD2B rung 3): saved on the exercise's row,
    any exercise the viewer operates, refused if someone saved since the
    page opened (the revision it sends). The body is read here; the
    database is reached off the event loop (Codex on #4137)."""
    gate.same_site(request)
    if request.headers.get("content-type", "").split(";")[0].strip() != "application/json":
        raise HTTPException(status_code=415, detail="Not saved: the page sent no JSON.")
    body = await request.body()
    if len(body) > MAX_BODY:
        raise HTTPException(status_code=413, detail=_TOO_LARGE)
    sent = _json_of(body)
    return await run_in_threadpool(_save_details, request, exercise_id, sent)


def _locks_hold(exercise: sample_data.Exercise, values: dict[str, Any]) -> None:
    """What the page locks, the server refuses too (cold read): a published
    exercise's code and who may apply (G2), and blind review once a stage
    holding a gate is published or its session has opened (`locks.blind_lock`)."""
    if values["blind"] != exercise.blind and locks.blind_lock(exercise).fixed:
        raise _Refusal("blind", locks.blind_lock(exercise).reason)
    # By its state or its stages (Codex on cordware#230).
    if not locks.is_draft(exercise) and values["code"] != (exercise.code or None):
        raise _Refusal("code", "Fixed once published: a change waits for re-publishing.")


def _save_details(request: Request, exercise_id: str, sent: object) -> Response:
    """Details' *Lock*, past the request's own checks: the transaction."""
    exercise = exercise_or_404(exercise_id)
    identity = current_identity(request)
    if identity is None:
        raise HTTPException(status_code=404)
    try:
        if not isinstance(sent, dict):
            raise _Refusal("name", "The details are malformed.")
        got = cast(dict[str, Any], sent)
        opened = got.get("revision")
        if not isinstance(opened, int) or isinstance(opened, bool):
            raise _Refusal("name", "The details are malformed.")
        # Who may apply is the Form's now (ruling 84): Details keeps it.
        values = exercise_store.details_from_page(
            {**_details(got), "eligibility": exercise.eligibility}
        )
        _locks_hold(exercise, values)
    except _Refusal as why:
        return JSONResponse({"error": str(why), "field": why.field}, status_code=400)
    session = db.new_session()
    try:
        # Bind the actor and commit first, as `_ops_change` does.
        actor = people.resolve(session, identity)
        session.commit()
        revision = exercise_store.save_details(session, exercise, values, opened, actor)
        session.commit()
    except exercise_store.Refused as why:
        session.rollback()
        status = 409 if why.key == "stale" else 400
        return JSONResponse({"error": str(why), "field": why.field}, status_code=status)
    except (IntegrityError, OperationalError) as error:
        # Another live exercise took the code, or a concurrent save won.
        session.rollback()
        if not db.lost_a_race(error):
            raise
        if "uq_exercise_live_code" in str(error.orig):
            return JSONResponse(
                {
                    "error": "Not saved: another live exercise took that code just now.",
                    "field": "code",
                },
                status_code=409,
            )
        return JSONResponse(
            {"error": "Not saved: someone else saved just now; reload and retry.", "field": "name"},
            status_code=409,
        )
    finally:
        session.close()
    return JSONResponse({"saved": True, "revision": revision})


#: The Operators card's status line, by the key its redirect carries (as
#: the Lobby's): a link cannot put words on it.
OPS_SAID: dict[str, str] = {
    "added": "Added as an operator.",
    "removed": "Removed. They can be added again.",
    "owner": "Ownership transferred: they are an Owner, and you an operator.",
    "not_owner": "Only an Owner of this exercise changes its Owners and operators.",
    "not_listed": "Only someone on the operator list can be added or made Owner.",
    "already_operator": "Already an operator.",
    "already_owner": "Already an Owner.",
    "is_owner": "An Owner is made an operator before being removed.",
    "not_operator": "Add them as an operator first.",
    "gone": "That person is no longer on record; look again.",
    "changed": "Someone else changed the operators just now; look again and retry.",
    # The ownership moves (segment AD2O).
    "made_owner": "Made an Owner.",
    "demoted": "Made an operator.",
    "stepped_down": "You stepped down to operator.",
    "left": "You left the exercise.",
    "last_owner": "The only Owner stays one: make another Owner or transfer first.",
    "not_an_owner": "They are not an Owner of this exercise.",
    "owner_leaving": "An Owner steps down to operator before leaving.",
    "not_self": "Only you can take yourself off.",
    "archived": standing.ARCHIVED.message,
    "exercise_closed": standing.CLOSED.message,
    "sole_owner": "The only Owner of a live exercise: hand its ownership over first.",
}


#: Home's line after the form's move (ruling 76), by the key its redirect
#: carries.
FORM_SAID: dict[str, str] = {
    "open": "The form is open.",
    "closed": "The form is closed.",
    "reopened": "The form is open again.",
    "past_end": "The stage's end has passed: move it later on Process first.",
    "concluded": "A gate's results are in: the form stays closed.",
    "draft": "A draft's form opens once the exercise is published.",
    "form_state": "The form has moved since this page opened: see where it stands now.",
    "no_form": "This exercise has no application form.",
    "archived": standing.ARCHIVED.message,
    "exercise_closed": standing.CLOSED.message,
    "changed": "Someone else changed it just now; try again.",
    "unsaved": "Process cannot be saved as it stands: save it there first.",
}


@router.post("/exercises/{exercise_id}/form/move", name="applydesk_form_move")
async def form_move(request: Request, exercise_id: str) -> Response:
    """*Open form*, *Close form* or *Reopen form* on Home (ruling 76;
    segment AD3), audited."""
    gate.same_site(request)
    body = await request.body()
    if len(body) > 1024:
        raise HTTPException(status_code=413)
    to = parse_qs(body.decode("utf-8", "replace")).get("to", [""])[0]
    return await run_in_threadpool(_move_form, request, exercise_id, to)


def _move_form(request: Request, exercise_id: str, to: str) -> Response:
    exercise = exercise_or_404(exercise_id)
    identity = current_identity(request)
    if identity is None or to not in process_store.FORM_MOVES:
        raise HTTPException(status_code=404 if identity is None else 400)
    said = to
    session = db.new_session()
    try:
        actor = people.resolve(session, identity)
        session.commit()
        published = locks.exercise_status(exercise) != "Draft"  # by its stages
        process_store.move_form(
            session,
            exercise.public_id,
            to,
            published,
            actor,
            lambda: workflow.concluded_after_form(exercise.public_id),
        )
        session.commit()
    except process_store.Refused as why:
        session.rollback()
        said = why.key if why.key in FORM_SAID else "changed"
    except (IntegrityError, OperationalError) as error:
        session.rollback()
        if not db.lost_a_race(error):
            raise
        said = "changed"
    finally:
        session.close()
    path = f"/operator/exercises/{exercise_id}?{urlencode({'form_said': said})}"
    return RedirectResponse(url_path(request, path), status_code=303)


#: Home's line after *Close exercise* or *Reopen exercise* (segment AD3,
#: R8), by the key its redirect carries.
CLOSE_SAID: dict[str, str] = {
    "closed": "The exercise is closed.",
    "reopened": "The exercise is open to changes again.",
    "not_owner": "Only an Owner of this exercise closes or reopens it.",
    "close_draft": "A draft is archived without being closed.",
    "closed_already": "This exercise is closed already.",
    "not_closed": "This exercise is not closed.",
    "early": "Not closed: something is still outstanding. Tick the box and give a reason.",
    "archived": standing.ARCHIVED.message,
    "gone": "That exercise is no longer on record.",
    "changed": "Someone else changed it just now; look again and retry.",
}


@router.post("/exercises/{exercise_id}/close", name="applydesk_close")
async def close_exercise(request: Request, exercise_id: str) -> Response:
    """*Close exercise* on Home (segment AD3, R8), an Owner's."""
    gate.same_site(request)
    body = await request.body()
    if len(body) > MAX_BODY:
        raise HTTPException(status_code=413)
    sent = parse_qs(body.decode("utf-8", "replace"))
    anyway = sent.get("anyway", [""])[0] == "1"
    reason = sent.get("reason", [""])[0].replace("\0", "")

    def change(session: Session, actor: operators.Actor) -> None:
        exercise_store.close(
            session,
            exercise_id,
            actor,
            lambda: closing.now(exercise_id),
            anyway=anyway,
            reason=reason,
        )

    return await run_in_threadpool(_standing_change, request, exercise_id, change, "closed")


@router.post("/exercises/{exercise_id}/reopen", name="applydesk_reopen")
def reopen_exercise(request: Request, exercise_id: str) -> Response:
    """*Reopen exercise* on Home, an Owner's, until it is archived."""
    gate.same_site(request)
    return _standing_change(
        request,
        exercise_id,
        lambda session, actor: exercise_store.reopen(session, exercise_id, actor),
        "reopened",
    )


def _standing_change(
    request: Request,
    exercise_id: str,
    change: Callable[[Session, operators.Actor], None],
    done: str,
) -> Response:
    identity = current_identity(request)
    if identity is None:
        raise HTTPException(status_code=404)
    said = done
    session = db.new_session()
    try:
        actor = team.actor_for(session, identity)
        session.commit()  # as `_ops_change`: no person row held while it waits
        change(session, actor)
        session.commit()
    except exercise_store.Refused as why:
        session.rollback()
        said = why.key if why.key in CLOSE_SAID else "changed"
    except (IntegrityError, OperationalError) as error:
        session.rollback()
        if not db.lost_a_race(error):
            raise
        said = "changed"
    finally:
        session.close()
    path = f"/operator/exercises/{exercise_id}?{urlencode({'close_said': said})}#closing"
    return RedirectResponse(url_path(request, path), status_code=303)


def _ops_back(request: Request, exercise_id: str, said: str) -> RedirectResponse:
    path = f"/operator/exercises/{exercise_id}?{urlencode({'ops_said': said})}#operators"
    return RedirectResponse(url_path(request, path), status_code=303)


def _ops_change(
    request: Request,
    exercise_id: str,
    change: Callable[[Session, str, Identity, int], None],
    person_id: int,
    done: str,
    *,
    to_lobby: bool = False,
) -> Response:
    """One change to the exercise's operators (`team.py`), a refusal
    turned into a status key. `to_lobby`: done, the viewer no longer runs
    the exercise (Leave), so the Lobby says so."""
    gate.same_site(request)
    identity = current_identity(request)
    if identity is None:
        raise HTTPException(status_code=404)
    session = db.new_session()
    try:
        # Bind the actor and commit first, so no person row is held while
        # the change waits on the exercise's lock (bug sweep: a deadlock
        # with an Owner's change on Postgres).
        people.resolve(session, identity)
        session.commit()
        change(session, exercise_id, identity, person_id)
        session.commit()
    except operators.Refused as why:
        session.rollback()
        return _ops_back(request, exercise_id, why.key if why.key in OPS_SAID else "changed")
    except (IntegrityError, OperationalError) as error:
        # A concurrent change won (the one-Owner index; SQLite's busy file).
        session.rollback()
        if not db.lost_a_race(error):
            raise
        return _ops_back(request, exercise_id, "changed")
    finally:
        session.close()
    gate.forget_viewer(request)  # their grants changed (plan's Semantics)
    if to_lobby:
        return _to_lobby(request, done)
    return _ops_back(request, exercise_id, done)


@router.post("/exercises/{exercise_id}/operators/add", name="applydesk_operators_add")
async def operators_add(request: Request, exercise_id: str) -> Response:
    body = await request.body()
    if len(body) > 1024:
        raise HTTPException(status_code=413)
    raw = parse_qs(body.decode("utf-8", "replace")).get("person_id", [""])[0]
    person_id = row_id(raw)
    if person_id is None:
        raise HTTPException(status_code=400)
    # The change itself off the event loop (as the operator list's, Codex on #4113).
    return await run_in_threadpool(_ops_change, request, exercise_id, team.add, person_id, "added")


@router.post(
    "/exercises/{exercise_id}/operators/{person_id}/remove", name="applydesk_operators_remove"
)
def operators_remove(request: Request, exercise_id: str, person_id: RowId) -> Response:
    return _ops_change(request, exercise_id, team.remove, person_id, "removed")


@router.post(
    "/exercises/{exercise_id}/operators/{person_id}/owner", name="applydesk_operators_owner"
)
def operators_owner(request: Request, exercise_id: str, person_id: RowId) -> Response:
    """*Transfer ownership* (the old *Make owner*; its path is kept)."""
    return _ops_change(request, exercise_id, team.transfer, person_id, "owner")


@router.post(
    "/exercises/{exercise_id}/operators/{person_id}/make-owner",
    name="applydesk_operators_make_owner",
)
def operators_make_owner(request: Request, exercise_id: str, person_id: RowId) -> Response:
    """*Make Owner*: an Owner beside the others (segment AD2O)."""
    return _ops_change(request, exercise_id, team.make_owner, person_id, "made_owner")


@router.post(
    "/exercises/{exercise_id}/operators/{person_id}/demote", name="applydesk_operators_demote"
)
def operators_demote(request: Request, exercise_id: str, person_id: RowId) -> Response:
    """*Make operator* on another Owner's row (segment AD2O)."""
    return _ops_change(request, exercise_id, team.demote, person_id, "demoted")


@router.post(
    "/exercises/{exercise_id}/operators/{person_id}/step-down",
    name="applydesk_operators_step_down",
)
def operators_step_down(request: Request, exercise_id: str, person_id: RowId) -> Response:
    """*Step down to operator* on the viewer's own row (segment AD2O)."""
    return _ops_change(request, exercise_id, team.step_down, person_id, "stepped_down")


@router.post(
    "/exercises/{exercise_id}/operators/{person_id}/leave", name="applydesk_operators_leave"
)
def operators_leave(request: Request, exercise_id: str, person_id: RowId) -> Response:
    """*Leave*: the viewer takes themself off; the Lobby next (AD2O)."""
    return _ops_change(request, exercise_id, team.leave, person_id, "left", to_lobby=True)


@router.get("/exercises/{exercise_id}", name="applydesk_exercise_home")
def exercise_home(request: Request, exercise_id: str) -> Response:
    exercise_or_404(exercise_id)
    found = sample_data.exercise(exercise_id)
    if found is None:
        raise HTTPException(status_code=404)
    # The settings and the revision Details' Lock names, from one read.
    exercise, revision = exercise_store.stored_at(found)
    tl = timeline.of(exercise, added=entries.on_timeline(exercise.public_id))
    rows = locks.stage_rows(exercise)
    op_q = request.query_params.get("op_q", "").strip()
    no = exercise_store.read_only(exercise.public_id)
    session = db.new_session()
    try:
        ops = team.card(session, exercise.public_id, current_identity(request))
        op_found = team.candidates(session, exercise.public_id, op_q) if op_q and ops.manage else []
        session.commit()
    finally:
        session.close()
    return render(
        request,
        "applydesk/operator/home.html",
        area=OPERATOR_LOBBY,
        nav=exercise_nav(exercise.public_id, ""),
        status=workflow.status_row(exercise),
        exercise=exercise,
        tl=tl,
        short=clock.short,
        next_line=timeline.next_step(exercise, tl),
        # Ruling 76: Home's next step carries the form's own move.
        form_action=workflow.form_action(exercise),
        form_note=workflow.form_note(exercise),
        form_said=FORM_SAID.get(request.query_params.get("form_said", ""), ""),
        ops=home_ops.of(exercise),
        closing=closing.of(exercise, rows),
        untold=changes.untold(exercise.public_id),
        changes_said=CHANGES_SAID.get(request.query_params.get("changes_said", ""), ""),
        mail_trouble=messages.troubled(exercise.public_id),
        closing_reason=exercise_store.MAX_REASON,
        close_said=CLOSE_SAID.get(request.query_params.get("close_said", ""), ""),
        missing=sample_data.setup_missing(exercise),
        operators_card=ops,
        op_q=op_q,
        op_found=op_found,
        op_min_query=directory.MIN_QUERY,
        ops_said=OPS_SAID.get(request.query_params.get("ops_said", ""), ""),
        timezones=sample_data.TIMEZONES,
        default_contact=sample_data.DEFAULT_HELP_CONTACT,
        blind_lock=locks.blind_lock(exercise),
        # G2's code lock (Who may apply is the Form's, ruling 84): published by its state or its
        # stages (Codex on cordware#230).
        exercise_published=not locks.is_draft(exercise),
        revision=revision,
        # Read-only until restored (the author, 2026-11-22).
        archived=no is standing.ARCHIVED,
        read_only=no.message if no is not None else "",
        stage_rows=home_ops.timeline_rows(rows),
        lead=home_ops.lead(exercise, rows),
        STATUS_CHIP=locks.STATUS_CHIP,
        # The viewer's other exercises' codes and names, so Details refuses
        # a clashing code on the page (segment AD1I Semantics); a clash with
        # one they do not operate is the server's to refuse, unnamed (cold
        # read, AD2G: never another operator's names).
        other_codes=[
            [e.code, e.name]
            for e in (
                s.exercise
                for s in exercise_store.stored_all_at(
                    tuple(
                        e
                        for e in sample_data.exercises()
                        if e.public_id != exercise.public_id and gate.operates(request, e.public_id)
                    )
                )
                if s.live  # an archived or deleted exercise frees its code
            )
            if e.code
        ],
    )


@router.get("/exercises/{exercise_id}/form/preview", name="applydesk_form_preview")
def form_preview(request: Request, exercise_id: str) -> Response:
    """The application form as an applicant sees it, in its own tab
    (segment AD1B, iteration): drawn from the Form page that opened it,
    else from the saved form."""
    exercise = exercise_or_404(exercise_id)
    return render(
        request,
        "applydesk/operator/form_preview.html",
        area=OPERATOR_LOBBY,
        exercise=exercise,
        snapshot=sample_data.form_snapshot(exercise.public_id),
        people=sample_data.people_pools(exercise.public_id),
    )


def _gate_or_404(exercise: sample_data.Exercise, gate: str, *, drafts: bool = False) -> stages.Gate:
    """The gate a path names by its key (ruling 37, AD-48), 404 for one
    the exercise lacks or a draft exercise, whose gate has its page alone,
    read-only (``drafts``; ruling 60, segment AD3)."""
    found = stages.gate_keyed(stages.plan_of(exercise.public_id), gate)
    # Published by its state or its stages (`locks.is_draft`, Codex on
    # cordware#230).
    if found is None or (locks.is_draft(exercise) and not drafts):
        raise HTTPException(status_code=404)
    return found


def _old_gate_link(
    request: Request,
    exercise: sample_data.Exercise,
    gate: str,
    tail: str = "",
    *,
    drafts: bool = False,
) -> RedirectResponse | None:
    """An old ``gate_<n>`` link (sent emails and bookmarks hold them)
    redirected to the gate numbered so now, its query kept: a 302, since
    a number names another gate once gates move; None for a
    path that is not one. 404 as ``_gate_or_404`` for a number naming no
    gate. The digits are bounded, so a number past Python's
    integer-string limit is a 404, not a 500 (findings 2026-11-20 S8)."""
    number = re.fullmatch(r"gate_([1-9][0-9]{0,8})", gate)
    if number is None:
        return None
    found = stages.gate_numbered(stages.plan_of(exercise.public_id), int(number.group(1)))
    if found is None or (locks.is_draft(exercise) and not drafts):
        raise HTTPException(status_code=404)
    path = url_path(
        request, f"/operator/exercises/{exercise.public_id}/evaluations/{found.key}{tail}"
    )
    query = request.url.query
    return RedirectResponse(path + (f"?{query}" if query else ""), status_code=302)


def _bundle(request: Request, exercise: sample_data.Exercise, gate: stages.Gate) -> handoff.Bundle:
    """The gate's bundle, each ``ProfileLink`` the dossier's page as an
    absolute URL under the mount (segment AD1M)."""
    origin = f"{request.url.scheme}://{request.url.netloc}"
    return handoff.bundle(
        exercise,
        gate,
        lambda d: (
            origin + url_path(request, f"/me/exercises/{exercise.public_id}/dossiers/{d.public_id}")
        ),
    )


def _people(pairs: tuple[stages.Pair, ...]) -> tuple[tuple[str, str, int], ...]:
    """Each paired evaluator once, in the pairs' order: name, email and
    how many pairs they hold (the card's Progress rows)."""
    seen: dict[str, list[object]] = {}
    for p in pairs:
        if p.email:
            seen.setdefault(p.email.lower(), [p.name, p.email.lower(), 0])
            got = seen[p.email.lower()]
            got[2] = cast(int, got[2]) + 1
    return tuple((str(n), str(e), cast(int, c)) for n, e, c in seen.values())


def _rr_me(request: Request) -> str:
    """Review Robin's ``/me``, where an invited evaluator signs in
    (ruling 24): beside Apply Desk under the host's mounts (`/reviewrobin`,
    segment 21D), as an absolute URL for an email."""
    mount = root_path(request)
    host = mount[: -len("/applydesk")] if mount.endswith("/applydesk") else ""
    return f"{request.url.scheme}://{request.url.netloc}{host}/reviewrobin/me"


def _rr_handoffs(request: Request) -> str:
    """Review Robin's handoff routes, a path on this origin (§1)."""
    return _rr_handoffs_of(_rr_me(request))


def _rr_handoffs_of(rr_me: str) -> str:
    """Review Robin's handoff routes beside its ``/me``, as a path only:
    the handoff is same-origin (`spec/handoffs.md` §1)."""
    return urlsplit(rr_me).path.removesuffix("/me") + "/operator/handoffs/"


def _rr_by_code(request: Request) -> str:
    """Where *Open in Review Robin* goes, less the session's code (segment
    23J, amended): Review Robin's ``/operator/sessions/by-code/`` beside
    Apply Desk under the host's mounts, which opens the session with that
    code for its operators. Apply Desk knows a gate's code (ruling 56), so
    the link needs no stored ``session_home_url``."""
    return _rr_me(request).removesuffix("/me") + "/operator/sessions/by-code/"


def _card_held(exercise: sample_data.Exercise, gate: stages.Gate) -> rr_store.Card:
    """What a gate's session holds on its card: its latest set-up and send."""
    return rr_store.card(exercise.public_id, gate.key)


def _code_held(exercise: sample_data.Exercise, gate: stages.Gate) -> str:
    """The code a gate's session holds (ruling 56): its latest set-up or
    send's, as stored (segment AD2T), else the one it would be sent with."""
    kept = rr_store.card(exercise.public_id, gate.key)
    made = kept.sent or kept.set_up
    return made.code if made is not None else handoff.session_code(exercise, gate)


def _rr_data(
    exercise: sample_data.Exercise,
    gate: stages.Gate,
    state: tuple[str, str],
    opened: bool,
    sent_with: handoff.Bundle,
    people: tuple[tuple[str, str, int], ...],
    rr_me: str,
    rr_by_code: str = "",
) -> dict[str, object]:
    """What the Review Robin card's script needs (segment AD1M rung 4; its
    steps saved on the server since segment AD2T): the gate's state,
    whether only approvals stand between it and *Ready*, the bundle's
    name, code and digest, the other gates' codes, which a send may not
    take (ruling 56), and each evaluator's progress as last pulled."""
    plan = stages.plan_of(exercise.public_id)
    kept = rr_store.card(exercise.public_id, gate.key)
    return {
        "ex": exercise.public_id,
        "key": gate.key,
        # Open in Review Robin, less the code (segment 23J, amended).
        "rrByCode": rr_by_code,
        "state": state[0],
        "why": state[1] if state[0] == "Not ready" else "",
        "opened": opened,
        # A field Review Robin would refuse (segment AD2S): a send or a
        # re-send is refused as Review Robin's import would refuse it, the
        # re-send included, which publishing does not guard (the
        # cumulative read).
        "fieldProblems": list(stages.field_problems(gate)),
        "name": sent_with.name,
        "code": sent_with.code,
        "digest": sent_with.digest(),
        "others": [
            [c.key, f"Gate {c.number}", _code_held(exercise, c)]
            for c in plan.columns
            if isinstance(c, stages.Gate) and c.key != gate.key
        ],
        # Segment AD2T rung 4: the card's revision, which a step carries
        # back, and the gate's latest set-up and send, as stored.
        "revision": kept.revision,
        "setUp": _made_json(kept.set_up),
        "sent": _made_json(kept.sent),
        # Segment AD6D (ruling 58 amended): a gate unlinked in Review Robin
        # may set up a new session, its code proposed with the next round.
        "again": state[0] == "Detached",
        "nextCode": f"{handoff.session_code(exercise, gate)}-{kept.session_round + 1}",
        "line": state[1],
        # Rung 5: whether its progress has been pulled, so the card shows it.
        "pulled": bool(rr_store.kept(exercise.public_id, gate.key).done),
        "progress": [
            [email, n, done]
            for _, email, n, done in workflow.progress_of(exercise.public_id, gate.key, people)
        ],
        # Segment AD6: a real gate's steps are sent from the browser to
        # Review Robin's handoff routes, beside Apply Desk on the host; a
        # sample gate's answer from the stand-in, on the server.
        "live": not rr_store.simulated(exercise.public_id),
        # The transfer that created the draft, which a pull's reads name
        # (§10).
        "creating": rr_store.creating(exercise.public_id, gate.key),
        # A path on this origin, never an absolute URL: the handoff is
        # same-origin only (`spec/handoffs.md` §1).
        "rrHandoffs": _rr_handoffs_of(rr_me) if rr_me else "",
    }


@router.get(
    "/exercises/{exercise_id}/evaluations/{gate}/{kind}.csv", name="applydesk_gate_bundle_file"
)
def gate_bundle_file(request: Request, exercise_id: str, gate: str, kind: str) -> Response:
    """One of the four files a gate would be sent with (segment AD1M),
    named as Review Robin names its own: ``<code>_<kind>.csv``. Guarded
    against formulas here, for the person who opens it; the handoff sends
    the bytes unguarded (findings 2026-11-20 S12)."""
    exercise = exercise_or_404(exercise_id)
    if kind not in handoff.KINDS:
        raise HTTPException(status_code=404)
    old = _old_gate_link(request, exercise, gate, f"/{kind}.csv")
    if old is not None:
        return old
    found = _gate_or_404(exercise, gate)
    sent = _bundle(request, exercise, found)
    body = extract.guarded(sent.files[kind]).encode()
    # Audited before it is sent (segment AD3 rung 8).
    downloads.record(
        exercise.public_id,
        current_identity(request),
        body,
        f"{kind}.csv",
        gate=found.key,
        named=kind == "reviewees" and not (exercise.blind or found.confidential),
    )
    return _download(f"{sent.code}_{kind}.csv", body, "text/csv; charset=utf-8")


@router.get("/exercises/{exercise_id}/evaluations/{gate}", name="applydesk_gate_evaluations")
def gate_evaluations(
    request: Request,
    exercise_id: str,
    gate: str,
    offset: str = "0",
    q: str = "",
    sort: str = "",
) -> Response:
    """A gate's assignments on a page of their own (segment AD1H): one
    gate may pair 30 evaluators with 100 dossiers, so its pairs show a
    row each (author, 2026-11-17), 200 at a time, filtered by candidate
    or evaluator."""
    exercise = exercise_or_404(exercise_id)
    old = _old_gate_link(request, exercise, gate, drafts=True)
    if old is not None:
        return old
    found = _gate_or_404(exercise, gate, drafts=True)
    draft = locks.is_draft(exercise)
    sent_with = _bundle(request, exercise, found)
    # Read before the pairs (the cold read): a save landing between the
    # two leaves the page a step behind, so its next save is refused as
    # stale rather than made over pairs it never showed.
    revision = pairs_store.revision(exercise.public_id, found.key)
    rows, spread = stages.assignments(exercise.public_id, found)
    pairs = stages.pairs_of(rows)
    people = _people(pairs)
    state = workflow.gate_state(exercise.public_id, found.key)
    sent = workflow.gate_opened(*state)
    # Blind review, or a confidential gate (ruling 42): its page shows
    # Dossier IDs, never names, as its files do.
    ids_only = exercise.blind or found.confidential
    # Sorted on the server, across every page (author, 2026-11-17: as
    # Review Robin's tables; a page shows 200 of up to 2,980).
    order = paging.parse_sort(sort)
    shown = stages.sorted_pairs(stages.matching(pairs, q, ids_only), order, found, sent, ids_only)
    # An offset that is not a whole number reads as the first page. Only
    # its first 12 characters are read, which keeps its sign and leaves a
    # long one past the last page, where it clamps: past Python's 4,300
    # digits ``int`` would raise (findings 2026-11-20 S8).
    start = int(offset[:12]) if re.fullmatch(r"-?[0-9]+", offset) else 0
    where = paging.page(len(shown), start, paging.PAGE_SIZE)
    return render(
        request,
        "applydesk/operator/gate_evaluations.html",
        area=OPERATOR_LOBBY,
        crumb_child=f"Gate {found.number} · {found.label or 'Untitled gate'}",
        nav=exercise_nav(exercise.public_id, "evaluations"),
        status=workflow.status_row(exercise),
        exercise=exercise,
        gate=found,
        ids_only=ids_only,
        state=state,
        sent=sent,
        order=order,
        sort_text=paging.sort_text,
        plain_click=paging.plain_click,
        shift_click=paging.shift_click,
        sort_badge=paging.sort_badge,
        # Its operations' data (AD1G rung 6b), for a gate still the
        # operator's to change.
        draft=draft,
        ev_data=None
        if sent or draft
        else stages.page_data(
            exercise.public_id,
            found,
            rows,
            ids_only,
            revision,
        ),
        # Segment AD3 (R4): dossiers submitted again since the gate was sent.
        newer=versions.newer(exercise.public_id).get(found.key, {}),
        # Ruling 82: those no longer entered that a hand decision kept.
        departed=pairs_store.departed(exercise.public_id, found.key),
        all_rows=rows,
        all_pairs=pairs,
        rows=shown[where.offset : where.end],
        matched=len(shown),
        spread=spread,
        where=where,
        q=q.strip(),
        mode_label=dict(stages.MODES).get(found.mode, found.mode),
        # A sample's gate is simulated; a real one says nothing of it
        # (the author's browser check, 2026-12-14).
        simulated=rr_store.simulated(exercise.public_id),
        assignment_state=stages.assignment_state,
        assignment_counts=stages.assignment_counts,
        bundle=sent_with,
        people=people,
        mailed=_mailed(exercise.public_id, found.key),
        rr_data=_rr_data(
            exercise, found, state, sent, sent_with, people, _rr_me(request), _rr_by_code(request)
        ),
    )


@router.post("/exercises/{exercise_id}/evaluations/{gate}/pairs", name="applydesk_gate_pairs")
async def gate_pairs(request: Request, exercise_id: str, gate: str) -> Response:
    """A gate page's operation saved at once (segment AD2P rung 5): *+Pair*,
    *Remove*, or *Approve* on or off, guarded by the gate's pairs revision;
    the gate's new revision, or why it was refused."""
    sent = await _page_json(request)
    return await run_in_threadpool(_gate_pairs, request, exercise_id, gate, sent)


def _gate_pairs(request: Request, exercise_id: str, gate_key: str, sent: Any) -> Response:
    if locks.is_draft(exercise_or_404(exercise_id)):  # its page is read-only (ruling 60)
        said = "Not saved: the exercise is a draft. Publish it first."
        return JSONResponse({"error": said, "key": "draft"}, status_code=409)
    identity = current_identity(request)
    if identity is None:
        raise HTTPException(status_code=404)
    got = cast(dict[str, Any], sent) if isinstance(sent, dict) else {}
    op, revision = got.get("op"), got.get("revision")
    dossiers, evaluator = got.get("dossiers", []), got.get("evaluator", "")
    if (
        not isinstance(op, str)
        or not isinstance(revision, int)
        or isinstance(revision, bool)
        or not isinstance(dossiers, list)
        or len(cast(list[Any], dossiers)) > 5000
        or not all(isinstance(d, str) for d in cast(list[Any], dossiers))
        or not isinstance(evaluator, str)
    ):
        return JSONResponse({"error": "Not saved: the page sent nothing to save."}, status_code=400)
    session = db.new_session()
    try:
        actor = people.resolve(session, identity)
        now = pairs_store.edit(
            session,
            exercise_id,
            gate_key,
            revision,
            op,
            actor,
            dossiers=tuple(cast(list[str], dossiers)),
            evaluator=evaluator,
        )
        session.commit()
    except pairs_store.Refused as why:
        session.rollback()
        return JSONResponse({"error": str(why), "key": why.key}, status_code=409)
    except (IntegrityError, OperationalError) as error:
        # Another change won: reload and try again, as the other writes say.
        session.rollback()
        if not db.lost_a_race(error):
            raise
        return JSONResponse(
            {"error": "Not saved: the pairs have moved on. Reload and try again."},
            status_code=409,
        )
    finally:
        session.close()
    return JSONResponse({"revision": now})


#: What the card says once a step is saved (the card's words, simulated
#: until AD6: nothing reaches Review Robin yet).
_STEP_SAID = {
    "set_up": "Set up (simulated): Review Robin would now hold an empty draft, {code}, with"
    " the gate's settings and response fields; Open in Review Robin ↗ opens it. Its rosters"
    " follow once the gate is ready.",
    "send": "Sent (simulated): Review Robin would now hold a draft session, {code}, its Session"
    " Home opening in a new tab.",
    "rosters": "Rosters sent (simulated): the draft {code} now holds its evaluators, dossiers"
    " and pairs.",
    "resend": "Re-sent (simulated): the draft {code} now holds the files as they stand.",
}


#: What the card says once Review Robin has received a step (segment AD6).
_SENT_SAID = {
    "set_up": "Set up: Review Robin holds an empty draft, {code}, with the gate's settings and"
    " response fields; Open in Review Robin ↗ opens it. Its rosters follow once the gate is"
    " ready.",
    "send": "Sent: Review Robin holds the draft session {code}, its Session Home open in the new"
    " tab.",
    "rosters": "Rosters sent: the draft {code} now holds its evaluators, dossiers and pairs.",
    "resend": "Re-sent: the draft {code} now holds the files as they stand.",
}


#: What the card says once a pull is saved, by the state it left the
#: gate in (segment AD2T rung 5), and once a detached gate is concluded.
_PULL_SAID = {
    "sent": "Pulled (simulated): its session has not opened yet.",
    "reverted": "Pulled (simulated): its session was reverted to draft; it is sent again, not"
    " yet open, and its changes can be re-sent.",
    "opened": "Pulled (simulated): {line}; its session is still open.",
    "closed": "Pulled (simulated): its session has closed. Pull final results brings its"
    " results in.",
    "detached": "Pulled (simulated): its session was unlinked in Review Robin. Mark it"
    " concluded once its results are entered on Dossiers.",
    "results_in": "Results in (simulated): the gate is done. Its results do not fill the gate's"
    " column on Dossiers yet.",
    "concluded": "Concluded: the gate's results are what was last pulled, or entered on Dossiers.",
}

#: A made exercise's final pull: its results are written (segment AD6).
_REAL_RESULTS_IN = (
    "Results in: the gate is done, and its results are written to its column on Dossiers."
)


def _made_json(made: rr_store.Made | None) -> dict[str, str] | None:
    """A set-up or a send as the card's script reads it."""
    if made is None:
        return None
    return {"at": made.at.isoformat(), "name": made.name, "code": made.code, "digest": made.digest}


@router.post("/exercises/{exercise_id}/evaluations/{gate}/rr", name="applydesk_gate_rr")
async def gate_rr(request: Request, exercise_id: str, gate: str) -> Response:
    """A step on a gate's Review Robin card saved (segment AD2T rung 4):
    *Set up*, *Send rosters* or *Re-send*, guarded by the card's revision;
    what the card now shows, or why it was refused. A final pull carries
    every submitted answer (segment AD6 rung 5), so its body may be larger
    than a Setup page's."""
    sent = await _page_json(request, most=_MOST_RR_BODY)
    return await run_in_threadpool(_gate_rr, request, exercise_id, gate, sent)


#: A card step's largest body: a final pull's answers, comments whole.
_MOST_RR_BODY = 16 * 1024 * 1024


def _gate_rr(request: Request, exercise_id: str, gate_key: str, sent: Any) -> Response:
    exercise = exercise_or_404(exercise_id)
    found = _gate_or_404(exercise, gate_key)
    identity = current_identity(request)
    if identity is None:
        raise HTTPException(status_code=404)
    got = cast(dict[str, Any], sent) if isinstance(sent, dict) else {}
    kind, revision = got.get("step"), got.get("revision")
    name, code = got.get("name", ""), got.get("code", "")
    if (
        not isinstance(kind, str)
        or not isinstance(revision, int)
        or isinstance(revision, bool)
        or not isinstance(name, str)
        or not isinstance(code, str)
    ):
        return JSONResponse({"error": "Not saved: the page sent nothing to save."}, status_code=400)
    if kind in ("pull", "conclude"):
        reported = _reported(got.get("reported"))
        return _gate_rr_pulled(exercise, found, kind, revision, identity, reported)
    was = rr_store.card(exercise.public_id, found.key)
    session = db.new_session()
    try:
        actor = people.resolve(session, identity)
        row = rr_store.step(
            session,
            exercise,
            found.key,
            revision,
            kind,
            name,
            code,
            # Built under the step's locks (Codex on #4362), from the gate
            # as it then stands.
            lambda: _bundle(request, exercise, _gate_or_404(exercise, gate_key)),
            actor,
        )
        pending: dict[str, Any] | None = None
        if row.status == rr_store.PENDING:
            sent_as = rr_store.envelope(session, row)
            pending = {
                "transfer": row.transfer_id,
                "path": sent_as.path,
                "body": sent_as.body,
                "creates": sent_as.creates,
            }
        session.commit()
        code = row.session_code
        now_revision = rr_store.card(exercise.public_id, found.key).revision
    except rr_store.Refused as why:
        session.rollback()
        return JSONResponse({"error": str(why), "key": why.key}, status_code=409)
    except (IntegrityError, OperationalError) as error:
        session.rollback()
        if not db.lost_a_race(error):
            raise
        return JSONResponse(
            {"error": "Not saved: the card has moved on. Reload and try again."},
            status_code=409,
        )
    finally:
        session.close()
    if pending is not None:
        # Segment AD6: the browser sends it and brings Review Robin's
        # answer back to `gate_rr_answer`.
        return JSONResponse({"pending": pending, "revision": now_revision})
    now = rr_store.card(exercise.public_id, found.key)
    said = "rosters" if kind == "send" and was.set_up is not None else kind
    return JSONResponse(
        {
            "said": _STEP_SAID[said].format(code=code),
            "revision": now.revision,
            "setUp": _made_json(now.set_up),
            "sent": _made_json(now.sent),
        }
    )


@router.post(
    "/exercises/{exercise_id}/evaluations/{gate}/rr/answer", name="applydesk_gate_rr_answer"
)
async def gate_rr_answer(request: Request, exercise_id: str, gate: str) -> Response:
    """Review Robin's answer to a step the browser sent (segment AD6),
    brought back by the card's script: recorded, the gate moved or left,
    and what the card now shows."""
    sent = await _page_json(request)
    return await run_in_threadpool(_gate_rr_answer, request, exercise_id, gate, sent)


def _gate_rr_answer(request: Request, exercise_id: str, gate_key: str, sent: Any) -> Response:
    exercise = exercise_or_404(exercise_id)
    found = _gate_or_404(exercise, gate_key)
    identity = current_identity(request)
    if identity is None:
        raise HTTPException(status_code=404)
    got = cast(dict[str, Any], sent) if isinstance(sent, dict) else {}
    transfer, answer = got.get("transfer"), got.get("answer")
    if (
        not isinstance(transfer, str)
        or not isinstance(answer, str)
        or not 0 < len(transfer) <= 36
        or not 0 < len(answer) <= 64
    ):
        return JSONResponse({"error": "Not saved: the page sent nothing to save."}, status_code=400)
    was = rr_store.card(exercise.public_id, found.key)
    session = db.new_session()
    try:
        actor = people.resolve(session, identity)
        recorded, kind = rr_store.receive(session, exercise, found.key, transfer, answer, actor)
        session.commit()
    except rr_store.Refused as why:
        session.rollback()
        return JSONResponse({"error": str(why), "key": why.key}, status_code=409)
    except (IntegrityError, OperationalError) as error:
        session.rollback()
        if not db.lost_a_race(error):
            raise
        return JSONResponse(
            {"error": "Not saved: the card has moved on. Reload and try again."},
            status_code=409,
        )
    finally:
        session.close()
    now = rr_store.card(exercise.public_id, found.key)
    reply: dict[str, Any] = {
        "revision": now.revision,
        "setUp": _made_json(now.set_up),
        "sent": _made_json(now.sent),
        "answer": recorded,
        # The transfer a pull's reads name (§10), once a create is received.
        "creating": rr_store.creating(exercise.public_id, found.key),
    }
    if recorded in rr_store.RECEIVED:
        said = "rosters" if kind == "send" and was.set_up is not None else kind
        made = now.sent if kind != "set_up" else now.set_up
        reply["said"] = _SENT_SAID[said].format(code=made.code if made else "")
        reply["received"] = True
    elif recorded in rr_store.RETRY:
        # Still pending: the card keeps what was typed, so the same step can
        # be pressed again (Codex on cordware#246).
        reply["retry"] = True
        reply["said"] = (
            "Review Robin did not answer in full; nothing has changed. Press the step again"
            " to send the same transfer."
        )
    else:
        reply["said"] = rr_store.REFUSED_SAID.get(
            recorded, f"Review Robin refused it ({recorded}); nothing has changed."
        )
    return JSONResponse(reply)


def _mailed(public_id: str, gate_key: str) -> dict[str, str]:
    """The card's *Invited* and *Reminded* lines (`gate_mail.lines`)."""
    session = db.new_session()
    try:
        return gate_mail.lines(session, public_id, gate_key)
    finally:
        session.close()


@router.post("/exercises/{exercise_id}/evaluations/{gate}/mail", name="applydesk_gate_mail")
async def gate_mail_post(request: Request, exercise_id: str, gate: str) -> Response:
    """*Invite evaluators* or *Remind those not done* (segment AD7B): the
    email as it would go, or, with the ``mark`` that answered, sent."""
    sent = await _page_json(request)
    return await run_in_threadpool(_gate_mail, request, exercise_id, gate, sent)


def _gate_mail(request: Request, exercise_id: str, gate_key: str, sent: Any) -> Response:
    exercise = exercise_or_404(exercise_id)
    found = _gate_or_404(exercise, gate_key)
    identity = current_identity(request)
    if identity is None:
        raise HTTPException(status_code=404)
    got = cast(dict[str, Any], sent) if isinstance(sent, dict) else {}
    kind, mark = got.get("kind"), got.get("mark")
    if kind not in gate_mail.KINDS or not (mark is None or type(mark) is int):
        return JSONResponse({"error": "Not sent: the page sent nothing to send."}, status_code=400)
    session = db.new_session()
    try:
        if mark is None:
            shown = gate_mail.draft(
                session, exercise.public_id, found.key, found.number, kind, _rr_me(request)
            )
            return JSONResponse(asdict(shown))
        actor = people.resolve(session, identity)
        session.commit()  # as `_ops_change`: no person row held while it waits
        n = gate_mail.send(session, exercise.public_id, found.key, kind, mark, actor)
        session.commit()
    except gate_mail.Refused as why:
        session.rollback()
        return JSONResponse({"error": str(why)}, status_code=409)
    except (IntegrityError, OperationalError) as error:
        session.rollback()
        if not db.lost_a_race(error):
            raise
        return JSONResponse(
            {"error": "Not sent: someone else changed this exercise just now. Try again."},
            status_code=409,
        )
    finally:
        session.close()
    emails = "email is" if n == 1 else "emails are"
    return JSONResponse(
        {
            "said": f"{n} {emails} queued. Messages says when each has gone.",
            "line": _mailed(exercise.public_id, found.key)[kind],
        }
    )


#: The most reviewer rows a pull's reading may carry.
_MOST_REVIEWERS = 5000


def _reported(sent: Any) -> rr_store.Reported | None:
    """What the card read of a real gate's session (segment AD6), as it
    sent it: the lifecycle ``state``, ``reviewers`` as [email, completed]
    pairs, or ``notLinked``; None for nothing usable (refused by the pull)."""
    if not isinstance(sent, dict):
        return None
    got = cast(dict[str, Any], sent)
    if got.get("notLinked") is True:
        return rr_store.Reported(not_linked=True)
    results: tuple[results_in.Answer, ...] | None = None
    if "results" in got:
        results = _answers(got.get("results"))
        if results is None:
            return None
    state, rows = got.get("state"), got.get("reviewers")
    if not isinstance(state, str) or len(state) > 16 or not isinstance(rows, list):
        return None
    completed: dict[str, int] = {}
    if len(cast(list[Any], rows)) > _MOST_REVIEWERS:
        return None  # refused, never cut short (the cumulative read)
    for row in cast(list[Any], rows):
        if not isinstance(row, list) or len(cast(list[Any], row)) != 2:
            return None
        email, n = cast(list[Any], row)
        if not isinstance(email, str) or not isinstance(n, int) or isinstance(n, bool) or n < 0:
            return None
        completed[email.strip().casefold()[:320]] = n
    return rr_store.Reported(state=state, completed=completed, results=results)


#: The most answers a final pull may carry.
_MOST_ANSWERS = 200_000


def _answers(sent: Any) -> tuple[results_in.Answer, ...] | None:
    """``results.csv``'s submitted answers as the card sent them, each
    [reviewee key, field key, value], or with a fourth ``false`` for one a
    branch never asked; None for anything else."""
    if not isinstance(sent, list) or len(cast(list[Any], sent)) > _MOST_ANSWERS:
        return None
    answers: list[results_in.Answer] = []
    for row in cast(list[Any], sent):
        if not isinstance(row, list) or len(cast(list[Any], row)) not in (3, 4):
            return None
        reviewee, key, value, *rest = cast(list[Any], row)
        if not all(isinstance(x, str) for x in (reviewee, key, value)):
            return None
        if rest and not isinstance(rest[0], bool):
            return None
        asked = rest[0] if rest else True
        # Kept whole: a joined result reads every comment (Codex on #4446).
        answers.append(results_in.Answer(reviewee, key, value, asked))
    return tuple(answers)


#: How many unmatched reviewees a final pull's reply names.
_MOST_NAMED = 10


def _gate_rr_pulled(
    exercise: sample_data.Exercise,
    found: stages.Gate,
    kind: str,
    revision: int,
    identity: Identity,
    reported: rr_store.Reported | None = None,
) -> Response:
    """*Pull results* (or *Pull final results*) and *Mark concluded*,
    saved (segment AD2T rung 5). The card's page reloads after either: a
    pull can open the gate, which locks its pairs (ruling 29), and only
    the page draws that."""
    session = db.new_session()
    try:
        actor = people.resolve(session, identity)
        if kind == "pull":
            was, now, filled = rr_store.pull(
                session, exercise, found.key, revision, actor, reported
            )
        else:
            rr_store.conclude(session, exercise, found.key, revision, actor)
            was, now, filled = "detached", "results_in", None
        session.commit()
    except rr_store.Refused as why:
        session.rollback()
        return JSONResponse({"error": str(why), "key": why.key}, status_code=409)
    except (IntegrityError, OperationalError) as error:
        session.rollback()
        if not db.lost_a_race(error):
            raise
        return JSONResponse(
            {"error": "Not saved: the card has moved on. Reload and try again."},
            status_code=409,
        )
    finally:
        session.close()
    if kind == "conclude":
        said = "concluded"
    elif now == "sent" and was not in ("sent", ""):
        said = "reverted"
    else:
        said = now
    line = workflow.gate_state(exercise.public_id, found.key)[1]
    text = _PULL_SAID[said].format(line=line or "no reviews yet")
    if not rr_store.simulated(exercise.public_id):
        # A real gate's pull read Review Robin itself (segment AD6), and its
        # final pull fills the gate's column on Dossiers (AD6's close).
        text = _REAL_RESULTS_IN if said == "results_in" else text.replace(" (simulated)", "")
    if filled is not None and filled.missing:
        # A field key no answer carried leaves its results blank (rung 5).
        text += (
            " No answers came back for "
            + ", ".join(filled.missing)
            + ", so the results collating them are blank."
        )
    if filled is not None and filled.unmatched:
        # A reviewee added in Review Robin, or whose dossier has gone since.
        n = len(filled.unmatched)
        text += (
            f" Left out: answers for {n} reviewee{'' if n == 1 else 's'} with no dossier here ("
            + ", ".join(filled.unmatched[:_MOST_NAMED])
            + (f" and {n - _MOST_NAMED} more" if n > _MOST_NAMED else "")
            + ")."
        )
    return JSONResponse(
        {
            "said": text,
            "revision": rr_store.card(exercise.public_id, found.key).revision,
            "reload": True,
        }
    )


def _download(name: str, body: bytes, media_type: str) -> Response:
    return Response(
        body,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )


def _csv(name: str, table: extract.Table) -> Response:
    return _download(name, extract.csv_bytes(table), "text/csv; charset=utf-8")


def _zip(name: str, body: bytes) -> Response:
    return _download(name, body, "application/zip")


def _pick(value: str, allowed: tuple[str, ...]) -> str:
    """A chip's value from the query, else its default (the first)."""
    return value if value in allowed else allowed[0]


@router.get("/exercises/{exercise_id}/dossiers/{dossier_id}", name="applydesk_operator_dossier")
def operator_dossier(request: Request, exercise_id: str, dossier_id: str) -> Response:
    """A dossier as the operator sees it (ruling 64, U20; segment AD1P):
    under Dossiers, its application, its row's gates and outcomes, and what
    evaluators read; *View as evaluators see it* opens the dossier's `/me`
    page, the one evaluators open, in a new tab, as Review Robin's *Open
    reviewer surface*. A draft has no dossier (ruling 32): a 404."""
    exercise = exercise_or_404(exercise_id)
    plan = stages.plan_of(exercise.public_id)
    # Segment AD4G (author, 2026-12-01): a Create dossiers dossier has a page
    # too, its entry and its fields where an application's would be.
    if is_public_id(dossier_id):
        entry = dossiers.hand_row(exercise.public_id, dossier_id)
        if entry is not None:
            held = next((r for r in plan.rows if r.dossier.public_id == dossier_id), None)
            # Segment AD4F: the application a later Form took for it, its
            # answers once submitted.
            later = held.dossier.later if held else None
            answered = held.dossier.answered if held else None
            split = visibility_grid.evaluators_split(exercise, answered) if answered else ((), ())
            return render(
                request,
                "applydesk/operator/dossier.html",
                area=OPERATOR_LOBBY,
                crumb_child=f"Dossier {dossier_id}",
                nav=exercise_nav(exercise.public_id, "dossiers"),
                status=workflow.status_row(exercise),
                exercise=exercise,
                application=later,
                dossier_id=dossier_id,
                entry=entry,
                dfields=dossier_fields.of(exercise.public_id),
                dfield_text=dossier_fields.text,
                columns=plan.columns,
                cells=held.cells if held else {},
                newer=_newer_of(exercise.public_id, dossier_id),
                earlier=_earlier_versions(exercise, dossier_id, answered),
                before=results.before(exercise.public_id, dossier_id),
                texts=_texts_on(exercise.public_id, dossier_id),
                going_on=stages.going_on,
                shown=split[0],
                not_shown=split[1],
                **_dossier_pictures(request, exercise, dossier_id, answered),
                # What some gate's view names (segment AD2V): its fields
                # split by it, as an application's answers are.
                seen_keys=visibility_grid.reader_keys(exercise, (), ()),
            )
    app = dossier_or_404(exercise, dossier_id)
    if app.state == "Draft":  # no dossier until it is submitted (ruling 32)
        raise HTTPException(status_code=404)
    row = next((r for r in plan.rows if r.dossier.key == app.public_id), None)
    answered = visibility_grid.evaluators_split(exercise, app)
    return render(
        request,
        "applydesk/operator/dossier.html",
        area=OPERATOR_LOBBY,
        crumb_child=f"Dossier {dossier_id}",
        nav=exercise_nav(exercise.public_id, "dossiers"),
        status=workflow.status_row(exercise),
        exercise=exercise,
        application=app,
        dossier_id=dossier_id,
        columns=plan.columns,
        cells=row.cells if row else {},
        newer=_newer_of(exercise.public_id, dossier_id),
        earlier=_earlier_versions(exercise, dossier_id, app),
        before=results.before(exercise.public_id, dossier_id),
        texts=_texts_on(exercise.public_id, dossier_id),
        going_on=stages.going_on,
        shown=answered[0],
        not_shown=answered[1],
        **_dossier_pictures(request, exercise, dossier_id, app),
    )


def _texts_on(exercise_id: str, dossier_id: str) -> dict[str, cells.Texts]:
    """What the dossier's applicant reads under each result, by outcome key
    (segment AD7A, R7)."""
    held = cells.texts_of(exercise_id)
    return {key: text for (dossier, key), text in held.items() if dossier == dossier_id}


def _newer_of(exercise_id: str, dossier_id: str) -> dict[str, versions.Newer]:
    """The dossier's warnings by gate key (segment AD3, R4)."""
    return {
        key: found[dossier_id]
        for key, found in versions.newer(exercise_id).items()
        if dossier_id in found
    }


def _earlier_versions(
    exercise: sample_data.Exercise, dossier_id: str, shown: sample_data.Application | None
) -> list[tuple[versions.Earlier, tuple[tuple[str, str, str], ...]]]:
    """The dossier's earlier versions, each with its answers (segment AD3,
    R4), for its operators alone; ``shown`` is the application whose answers
    the page gives, the only one whose pictures it draws."""
    current = shown.public_id if shown is not None else ""
    kept = versions.earlier(dossier_id, current)
    held = {owner: photos.held_by(owner) for owner in {v.application for v in kept}}
    out: list[tuple[versions.Earlier, tuple[tuple[str, str, str], ...]]] = []
    for v in kept:
        answers = extract.version_answers(exercise, v, held[v.application])
        if v.application != current:
            answers = tuple((label, value, "") for label, value, _ in answers)
        out.append((v, answers))
    return out


def _dossier_pictures(
    request: Request,
    exercise: sample_data.Exercise,
    dossier_id: str,
    app: sample_data.Application | None,
) -> Pictures:
    """The page's `web.pictures_at` for the dossier's application; empty
    without one."""
    base = f"/operator/exercises/{exercise.public_id}/dossiers/{dossier_id}/photos/"
    held = photos.held_by(app.public_id) if app is not None else {}
    return pictures_at(request, held, base, sample_data.timezone(exercise))


@router.get(
    "/exercises/{exercise_id}/dossiers/{dossier_id}/photos/{key}.jpg",
    name="applydesk_operator_dossier_photo",
)
def operator_dossier_photo(
    request: Request, exercise_id: str, dossier_id: str, key: str
) -> Response:
    """A picture on a dossier, to the exercise's operators, who open every
    dossier (ruling 9; segment AD4E): shown or not."""
    exercise = exercise_or_404(exercise_id)
    app = dossier_or_404(exercise, dossier_id)
    if app.state == "Draft":  # no dossier until it is submitted (ruling 32)
        raise HTTPException(status_code=404)
    return picture_response(request, photos.read(app.public_id, key))


@router.get("/exercises/{exercise_id}/extract/{file}", name="applydesk_extract_file")
def extract_file(
    request: Request,
    exercise_id: str,
    file: str,
    rows: str = "",
    drafts: str = "",
    shape: str = "",
    applicants: str = "",
    carries: str = "",
    orows: str = "",
    sparts: str = "",
) -> Response:
    """Extract data's downloads (segment AD1J, rung 3), shaped by the
    cards' chips: ``rows`` last|all, ``drafts`` 1, ``shape`` pair|application,
    ``applicants`` names|ids (else the file's default,
    ``extract.names_by_default``), ``carries`` a ZIP's files (Extract all data's,
    or Extract setup's pages), ``orows`` the
    ZIP's outcomes rows (the Outcomes card's), ``sparts`` its setup pages
    (Extract setup's). Each is audited
    before it is sent (`downloads`, segment AD3)."""
    exercise = exercise_or_404(exercise_id)
    rows = _pick(rows, ("last", "all"))
    shape = _pick(shape, ("pair", "application"))
    names = (
        applicants == "names"
        if applicants in ("names", "ids")
        else extract.names_by_default(exercise, file)
    )

    def sent(reply: Response, named: bool, carried: Iterable[str] = ()) -> Response:
        said: dict[str, str | bool] = {"named": named}
        if carried:
            said["carries"] = ", ".join(sorted(carried))
        downloads.record(
            exercise.public_id, current_identity(request), bytes(reply.body), file, **said
        )
        return reply

    if file == "applications.csv":
        return sent(_csv(file, extract.applications(exercise, rows, drafts == "1")), True)
    if file == "outcomes.csv":
        return sent(_csv(file, extract.outcomes(exercise, rows, names)), names)
    if file == "alias_key.csv":
        return sent(_csv(file, extract.alias_key(exercise)), True)
    gate = re.fullmatch(r"gate_([a-z][a-z0-9]{0,15})\.csv", file)  # its key (AD-48)
    if gate:
        found = extract.gate_file(exercise, gate.group(1), shape, names)
        if found is None:
            raise HTTPException(status_code=404)  # no such gate, or not sent
        return sent(_csv(*found), names)
    if file == "gates.zip":
        body = extract.gates_zip(exercise, shape, names)
        return sent(_zip(extract.zip_name(exercise, "gates"), body), names)
    if file == "all.zip":
        wanted = frozenset(carries.split(",")) if carries else extract.DEFAULT_CARRIES
        wanted &= extract.CARRIES
        body = extract.all_zip(
            exercise,
            wanted,
            names,
            rows,
            drafts == "1",
            shape,
            _pick(orows, ("last", "all")),
            (frozenset(sparts.split(",")) if sparts else extract.SETUP_PARTS) & extract.SETUP_PARTS,
        )
        return sent(
            _zip(extract.zip_name(exercise, "extract"), body),
            # The applications file always names them; setup's never do.
            "applications" in wanted or (names and bool(wanted & {"gates", "outcomes"})),
            wanted,
        )
    if file == "setup.zip":
        parts = frozenset(carries.split(",")) if carries else extract.SETUP_PARTS
        parts &= extract.SETUP_PARTS
        body = extract.setup_zip(exercise, parts)
        return sent(_zip(extract.zip_name(exercise, "setup"), body), False, parts)
    raise HTTPException(status_code=404)


def _email_sample(
    request: Request, exercise: sample_data.Exercise, email: workflow.Email
) -> dict[str, str]:
    """Preview's sample for an email (segment AD1L), its link under the
    mount (a view's shaping, kept out of the template)."""
    values = workflow.sample_values(exercise, email)
    if "exercise_url" in values:
        values["exercise_url"] = url_path(request, values["exercise_url"])
    if "review_robin_url" in values:
        values["review_robin_url"] = _rr_me(request)
    return values


def _mail(request: Request, exercise_id: str) -> dict[str, Any]:
    """The Messages page's emails (segment AD7B), as its filters ask."""
    asked = request.query_params
    at = {k: asked.get(k, "").replace("\0", "")[:200] for k in ("q", "state", "kind")}
    raw = asked.get("offset", "")
    offset = int(raw) if raw.isascii() and raw.isdigit() and len(raw) < 9 else 0

    def link(offset: int) -> str:
        # Whole, as a refused *Post* draws this page at its own address.
        asked = urlencode({**at, "offset": str(offset)})
        return url_path(request, f"/operator/exercises/{exercise_id}/messages?{asked}")

    found = messages.listing(exercise_id, at["q"], at["state"], at["kind"], offset)
    return {
        "found": found,
        "at": at,
        "holding": mail_clock.holding(request.app),
        "states": {k: v for k, (v, _) in messages.STATES.items() if k != messages.SENDING},
        "kinds": messages.KINDS,
        "said": MAIL_SAID.get(asked.get("said", ""), ""),
        "link": link,
        # Segment AD7B, R8: the timeline's form and its list.
        "tl": entries.card(exercise_id),
        "tl_said": TIMELINE_SAID.get(asked.get("tl_said", ""), ""),
    }


#: What Messages says after *Try ticked again*, by the key its redirect carries.
MAIL_SAID: dict[str, str] = {
    "again": "Waiting to be sent again.",
    "none": "Nothing to try again: what you ticked has changed since this page opened.",
    "archived": "Archived: restore the exercise to send its emails.",
    "changed": "Not done: someone else changed this exercise at the same moment. Try again.",
}


@router.post("/exercises/{exercise_id}/messages/again", name="applydesk_messages_again")
async def messages_again(request: Request, exercise_id: str) -> Response:
    """Messages' *Try ticked again* (segment AD7B, R4)."""
    gate.same_site(request)
    body = await request.body()
    if len(body) > MAX_BODY:
        raise HTTPException(status_code=413)
    sent = parse_qs(body.decode("utf-8", "replace")).get("email", [])
    ids = {int(v) for v in sent if v.isascii() and v.isdigit() and len(v) < 10}
    return await run_in_threadpool(_try_again, request, exercise_id, ids)


def _try_again(request: Request, exercise_id: str, ids: set[int]) -> Response:
    exercise = exercise_or_404(exercise_id)
    identity = current_identity(request)
    if identity is None:
        raise HTTPException(status_code=404)
    session = db.new_session()
    try:
        actor = team.actor_for(session, identity)
        session.commit()  # as `_ops_change`: no person row held while it waits
        said = (
            "again"
            if messages.try_again(session, exercise.public_id, ids, actor.person)
            else "none"
        )
        session.commit()
    except panels_store.Refused:  # deleted while this waited for its lock
        session.rollback()
        raise HTTPException(status_code=404) from None
    except email_store.Refused:
        session.rollback()
        said = "archived"
    except (IntegrityError, OperationalError) as error:
        session.rollback()
        if not db.lost_a_race(error):
            raise
        said = "changed"
    finally:
        session.close()
    path = f"/operator/exercises/{exercise_id}/messages?{urlencode({'said': said})}"
    return RedirectResponse(url_path(request, path), status_code=303)


#: Home's line after *Changes for applicants*' two buttons (segment AD7B),
#: by the key its redirect carries.
CHANGES_SAID: dict[str, str] = {
    "told": "Told: the emails are queued.",
    "nobody": "Told. There was nobody to email.",
    "dismissed": "Cleared. Nobody was emailed.",
    "stale": "Not done: these changed since the page opened. Look again and retry.",
    "already": "Nothing is left to tell: these were emailed or cleared already.",
    "archived": standing.ARCHIVED.message,
    "changed": "Not done: someone else changed this exercise at the same moment. Try again.",
}


@router.post("/exercises/{exercise_id}/changes/{act}", name="applydesk_changes")
async def changes_post(
    request: Request, exercise_id: str, act: Literal["email", "dismiss"]
) -> Response:
    """*Email everyone concerned* or *Nothing to send*, on Home (segment
    AD7B), for the changes the page listed."""
    gate.same_site(request)
    body = await request.body()
    if len(body) > MAX_BODY:
        raise HTTPException(status_code=413)
    marks = parse_qs(body.decode("utf-8", "replace")).get("change", [])
    return await run_in_threadpool(_changes, request, exercise_id, act, marks)


def _changes(request: Request, exercise_id: str, act: str, marks: list[str]) -> Response:
    exercise = exercise_or_404(exercise_id)
    identity = current_identity(request)
    if identity is None:
        raise HTTPException(status_code=404)
    session = db.new_session()
    try:
        actor = team.actor_for(session, identity)
        session.commit()  # as `_ops_change`: no person row held while it waits
        if act == "email":
            told = notices.tell(session, exercise.public_id, marks, actor.person)
            said = "told" if told else "nobody"
        else:
            notices.dismiss(session, exercise.public_id, marks, actor.person)
            said = "dismissed"
        session.commit()
    except notices.Stale:
        session.rollback()
        said = "stale" if changes.untold(exercise.public_id) else "already"
    except panels_store.Refused:  # deleted while this waited for its lock
        session.rollback()
        raise HTTPException(status_code=404) from None
    except email_store.Refused:
        session.rollback()
        said = "archived"
    except (IntegrityError, OperationalError) as error:
        session.rollback()
        if not db.lost_a_race(error):
            raise
        said = "changed"
    finally:
        session.close()
    path = f"/operator/exercises/{exercise_id}?{urlencode({'changes_said': said})}#changes"
    return RedirectResponse(url_path(request, path), status_code=303)


#: What *Posted* says after a post or a *Take down*, by its redirect's key.
TIMELINE_SAID: dict[str, str] = {
    "posted": "Posted.",
    "emailed": "Posted: its emails are queued.",
    "nobody": "Posted. There was nobody to email.",
    "down": "Taken down.",
    "gone": "It had been taken down already.",
    "archived": standing.ARCHIVED.message,
    "changed": "Not done: someone else changed this exercise at the same moment. Try again.",
}


@router.post("/exercises/{exercise_id}/messages/timeline", name="applydesk_timeline_post")
async def timeline_post(request: Request, exercise_id: str) -> Response:
    """*Post* on Messages' *Add to the timeline* (segment AD7B, R8): refused,
    the page comes back with what was typed."""
    gate.same_site(request)
    body = await request.body()
    if len(body) > MAX_BODY:
        raise HTTPException(status_code=413)
    fields = parse_qs(body.decode("utf-8", "replace"))
    got = {k: v[-1].replace("\0", "") for k, v in fields.items()}
    sent = entries.Draft(
        got.get("title", ""),
        got.get("text", ""),
        got.get("day", ""),
        got.get("audience", ""),
        got.get("email") == "1",
    )
    return await run_in_threadpool(_post_entry, request, exercise_id, sent, got.get("mark", ""))


def _post_entry(request: Request, exercise_id: str, sent: entries.Draft, mark: str) -> Response:
    exercise = exercise_or_404(exercise_id)

    def act(session: Session, person: Person | None) -> str:
        if locks.is_draft(exercise):
            raise entries.Refused("Not posted: publish the exercise first.")
        entry = entries.post(session, exercise.public_id, sent, mark, person)
        return "posted" if not sent.email else "emailed" if entry.emailed else "nobody"

    try:
        return _timeline(request, exercise_id, act)
    except entries.Refused as no:
        return _section(request, exercise_id, "messages", 409, draft=sent, draft_no=str(no))


@router.post(
    "/exercises/{exercise_id}/messages/timeline/{entry_id}/down", name="applydesk_timeline_down"
)
def timeline_down(request: Request, exercise_id: str, entry_id: int) -> Response:
    """*Take down*, from Posted."""
    gate.same_site(request)
    exercise = exercise_or_404(exercise_id)
    return _timeline(
        request,
        exercise_id,
        lambda session, person: (
            "down" if entries.take_down(session, exercise.public_id, entry_id, person) else "gone"
        ),
    )


def _timeline(
    request: Request, exercise_id: str, act: Callable[[Session, Person | None], str]
) -> Response:
    identity = current_identity(request)
    if identity is None:
        raise HTTPException(status_code=404)
    session = db.new_session()
    try:
        actor = team.actor_for(session, identity)
        session.commit()  # as `_ops_change`: no person row held while it waits
        said = act(session, actor.person)
        session.commit()
    except panels_store.Refused:  # deleted while this waited for its lock
        session.rollback()
        raise HTTPException(status_code=404) from None
    except email_store.Refused:
        session.rollback()
        said = "archived"
    except (IntegrityError, OperationalError) as error:
        session.rollback()
        if not db.lost_a_race(error):
            raise
        said = "changed"
    finally:
        session.close()
    path = f"/operator/exercises/{exercise_id}/messages?{urlencode({'tl_said': said})}#posted"
    return RedirectResponse(url_path(request, path), status_code=303)


@router.get("/exercises/{exercise_id}/{section}", name="applydesk_exercise_section")
def exercise_section(request: Request, exercise_id: str, section: str) -> Response:
    return _section(request, exercise_id, section)


def _section(
    request: Request,
    exercise_id: str,
    section: str,
    status_code: int = 200,
    draft: entries.Draft | None = None,
    draft_no: str = "",
) -> Response:
    """A section's page; Messages' with ``draft``, an entry refused and why."""
    exercise = exercise_or_404(exercise_id)
    if section not in SECTIONS:
        raise HTTPException(status_code=404)
    # The revision before the panels it guards: a save landing between the
    # two reads makes the page stale, never newer than what it shows.
    panels_revision = panels_store.revision(exercise.public_id) if section == "panels" else 0
    form_revision = form_store.revision(exercise.public_id) if section == "form" else 0
    # Process's too, before its timeline is read (Codex on cordware#230):
    # read after, a save between would pair the old timeline with the new
    # revision, and the page's next save would overwrite it unrefused.
    process_revision = workflow.process_revision(exercise.public_id)
    # The grid's, before its cells are read, likewise (segment AD2H).
    dossiers_revision = cells.revision(exercise.public_id) if section == "dossiers" else 0
    # Segment AD2V: the views' revision, before the views are read.
    visibility_revision = visibility.revision(exercise.public_id) if section == "visibility" else 0
    return render(
        request,
        "applydesk/operator/section.html",
        area=OPERATOR_LOBBY,
        nav=exercise_nav(exercise.public_id, section),
        status=workflow.status_row(exercise),
        exercise=exercise,
        section=section,
        heading=SECTIONS[section],
        status_code=status_code,
        entry=draft or entries.Draft(),
        entry_no=draft_no,
        audiences=entries.AUDIENCES,
        is_draft=locks.is_draft(exercise) if section == "messages" else False,
        first_day=sample_data.today(exercise).isoformat(),
        applications=sample_data.applications_of(exercise.public_id),
        extract=extract.of(exercise) if section == "extract" else None,
        mail=_mail(request, exercise.public_id) if section == "messages" else None,
        dossiers_csv=extract.zip_name(exercise, "dossiers", ext="csv"),
        dossiers_revision=dossiers_revision,
        texts=cells.texts_of(exercise.public_id) if section == "dossiers" else {},
        mails=_told(exercise.public_id) if section == "dossiers" else {},  # segment AD7B
        text_max=cells.TEXT_MAX,
        redraft_closed=workflow.closed_by(exercise.public_id) if section == "dossiers" else {},
        # Segment AD3 (R4): the applications at a gate already sent, and the
        # dossiers submitted again since theirs was.
        redraft_sent=workflow.sent_with(exercise.public_id) if section == "dossiers" else {},
        newer=(
            versions.newer(exercise.public_id) if section in ("dossiers", "evaluations") else {}
        ),
        form_taking=submissions.taking(exercise.public_id) if section == "dossiers" else False,
        today=clock.short(sample_data.today(exercise)),
        all_names=extract.names_by_default(exercise, "all.zip"),
        alias_columns=extract.ALIAS_KEYS,
        setup_files=extract.SETUP_FILES,
        cards=sample_data.form_cards(exercise.public_id),
        form_heading=sample_data.form_heading(exercise.public_id),
        card_types=sample_data.CARD_TYPES,
        summary=functools.partial(
            sample_data.card_summary, pools=sample_data.people_pools(exercise.public_id)
        ),
        kept_size=sample_data.kept_size,
        people=sample_data.people_pools(exercise.public_id),
        panel_pools=sample_data.panel_pools(exercise.public_id),
        panels=sample_data.panels_of(exercise.public_id),
        panels_revision=panels_revision,
        form_revision=form_revision,
        roster=sample_data.roster(exercise.public_id),
        # Segment AD2Y: the roster's members bound to a directory account,
        # drawn as pills on Panels.
        panel_bound=(
            panels_store.bound_among(m.email for m, _ in sample_data.roster(exercise.public_id))
            if section == "panels"
            else frozenset[str]()
        ),
        uses=stages.panel_uses(exercise.public_id),
        panels_sent=workflow.panels_sent(exercise.public_id),
        blank=sample_data.FormCard("field"),
        blank_section=sample_data.FormCard("section"),
        plan=stages.plan_of(exercise.public_id),
        counts=stages.counts,
        decided=stages.decided,
        going_on=stages.going_on,
        last_submitted=stages.last_submitted,
        scope=stages.scope,
        submitted_rank=stages.submitted_rank,
        answers=sample_data.answers_of(exercise.public_id),
        # The form's List questions by key, each its label and options
        # (segment AD2D), and the dossier's List fields (segment AD4G), for
        # Process's rule editor.
        form_lists={
            key: {"label": q.label, "options": list(q.options)}
            for key, q in sample_data.rule_lists(exercise.public_id).items()
        },
        # Ruling 77: Create dossiers' list, read where Process draws it.
        cand_list=(_candidates_of(exercise.public_id) if section == "process" else ()),
        # Segment AD4G: the dossier's own fields, on Create dossiers.
        dfields=(
            dossier_fields.of(exercise.public_id)
            if section in ("process", "dossiers", "form")
            else ()
        ),
        dfield_text=dossier_fields.text,
        rule_view=functools.partial(
            dossier_fields.rule_view,
            live=frozenset(f.key for f in dossier_fields.of(exercise.public_id)),
        ),
        dfields_fixed=(_dfields_fixed(exercise.public_id) if section == "process" else False),
        dfield_types=dossier_fields.TYPE_NAMES,
        # The Dossiers page's one table (author, 2026-11-27): Create
        # dossiers' entries, by their dossier once minted, else as rows of
        # their own until publishing mints them.
        **_hand_rows(exercise.public_id, section),
        # Ruling 84: the Form's invite list, read where Process or Invitees
        # draws it (segment AD2N).
        invitee_list=(
            _invitees_of(exercise.public_id) if section in ("process", "invitees") else ()
        ),
        # Segment AD2K: how many dossiers one person may hold, on the
        # populating item.
        per_person=_per_person_of(exercise.public_id) if section == "process" else 1,
        # Segment AD2V: the Visibility page's items and views.
        vis=visibility_grid.grid(exercise.public_id) if section == "visibility" else None,
        vis_views=visibility.of(exercise.public_id) if section == "visibility" else None,
        vis_revision=visibility_revision,
        vis_applies=visibility_grid.applies,
        vis_shows=visibility_grid.shows,
        vis_unseen=visibility_grid.unseen,
        vis_past_ceiling=visibility_grid.past_ceiling,
        vis_modes=visibility_grid.MODES,
        vis_ceilings=visibility_grid.CEILINGS,
        # A question's or dossier field's ceiling, on its card (segment AD2V).
        ceilings=(
            visibility_grid.ceiling_labels(exercise.public_id)
            if section in ("form", "process", "dossiers")
            else {}
        ),
        # The Form's Who may apply as stored (ruling 84): unset reads open.
        who_may_apply=exercise_store.eligibility_of(exercise.eligibility) or "open",
        # Segment AD2N: whether the Setup row shows Invitees, so Process
        # says to save first and Invitees says when the list is unused.
        invitees_tab=(
            invitees.tab_shown(exercise.public_id) if section in ("process", "invitees") else False
        ),
        # The timeline checked as a whole, as saved (segment AD2K).
        checked=timeline_checks.of(exercise.public_id) if section == "process" else None,
        short=clock.short,
        rule_text=stages.rule_text,
        rule_json=stages.rule_json,
        weight_rows=stages.weight_rows,
        result_label=functools.partial(stages.result_label, stages.plan_of(exercise.public_id)),
        stage_problems=stages.problems,
        local_value=stages.local_value,
        stage_status=functools.partial(locks.stage_status, exercise),
        publish_problems=functools.partial(locks.publish_problems, exercise),
        stage_lock=functools.partial(locks.stage_lock, exercise),
        item_lock=functools.partial(locks.item_lock, exercise),
        form_lock=locks.form_lock(exercise),
        revert_warnings=functools.partial(locks.revert_warnings, exercise),
        outstanding=functools.partial(locks.outstanding, exercise),
        STATUS_CHIP=locks.STATUS_CHIP,
        now_value=stages.local_value(sample_data.midday(exercise)),
        form_now=stages.local_value(sample_data.now(exercise)),
        zone_text=sample_data.timezone(exercise),
        cells_lock=locks.cells_locks(exercise),
        release_lock=functools.partial(locks.release_lock, exercise),
        blind_lock=locks.blind_lock(exercise),
        window=stages.window,
        window_text=stages.window_text,
        blank_stage=stages.Stage(0, "", None),
        # A new gate starts with one blank result, as a new form a String card.
        blank_gate=stages.Gate(
            "", 0, "", "RRW", (stages.GateResult("r1", "", stages.Field(), "mean"),)
        ),
        result_summary=stages.result_summary,
        result_type=stages.result_type,
        field_types=stages.FIELD_TYPES,
        field_choices=stages.FIELD_CHOICES,
        derivations=stages.DERIVATIONS,
        allowed=stages.ALLOWED,
        blank_result=stages.GateResult("", "", stages.Field(), "mean"),
        field_text=stages.field_text,
        blank_outcome=stages.Outcome("", 0, "", (), None, ""),
        gate_state=workflow.gate_state,
        gate_opened=workflow.gate_opened,
        sources_of=functools.partial(stages.sources_of, exercise.public_id),
        total_bounds=stages.total_bounds,
        sources_warn=stages.sources_warn,
        gate_summary=stages.gate_summary,
        gate_type=stages.gate_type,
        evaluators_summary=stages.evaluators_summary,
        gate_types=stages.GATE_TYPES,
        # Published by its stages, as the gate pages read it (Codex on
        # cordware#230): Evaluations' and the gate cards' links follow it.
        exercise_published=not locks.is_draft(exercise),
        # Set up in Review Robin on the gate card (segment 23J,
        # amended): the session's name and the code it holds, a field
        # Review Robin would refuse, and where a session opens by its code;
        # the gate's stored set-up and send, and its card's revision, which
        # a set-up posts (segment AD2T rung 4).
        session_name=functools.partial(handoff.session_name, exercise),
        session_code=functools.partial(_code_held, exercise),
        rr_card=functools.partial(_card_held, exercise),
        field_problems=stages.field_problems,
        rr_by_code=_rr_by_code(request),
        # A real gate's set-up is relayed from the page (segment AD6; Codex
        # on cordware#246): Review Robin's handoff routes on this origin.
        rr_handoffs=_rr_handoffs(request),
        fields_of=stages.fields_of,
        field_summary=stages.field_summary,
        source_field=stages.source_field,
        collated=stages.collated,
        derivation_text=stages.derivation_text,
        blank_field=stages.ResponseField("", "", stages.Field()),
        blank_dfield=dossier_fields.Field("", ""),
        assignments=functools.partial(stages.assignments, exercise.public_id),
        assignment_state=stages.assignment_state,
        assignment_counts=stages.assignment_counts,
        pairs_of=stages.pairs_of,
        sources_summary=stages.sources_summary,
        nominee_questions=stages.nominee_questions(exercise.public_id),
        blank_source=stages.Source("panel", "", 1, 1),
        source_kinds=stages.SOURCE_KINDS,
        modes=stages.MODES,
        emails=(
            owed := (
                workflow.emails(exercise.public_id) + workflow.usual_emails(exercise.public_id)
            )
        ),
        tag_rows=workflow.tag_rows(owed),
        email_defaults=workflow.DEFAULT_TEMPLATES,
        email_text=functools.partial(workflow.template_text, exercise.public_id),
        process_revision=process_revision,
        email_fields=workflow.EMAIL_FIELDS,
        tag_help=workflow.TAG_HELP,
        email_sample=functools.partial(_email_sample, request, exercise),
        sends=functools.partial(workflow.sends, exercise.public_id),
        form_state=workflow.form_state(exercise),
    )
