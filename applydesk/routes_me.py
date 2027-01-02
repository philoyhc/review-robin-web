"""The participant's pages, `/me/…` (segment AD1, item 2): an applicant's
exercises and applications, and the dossier an assessor
opens from Review Robin. Placeholders on sample data."""

from __future__ import annotations

import functools
import re

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import FormData, UploadFile
from starlette.responses import JSONResponse, RedirectResponse, Response

from applydesk import (
    changes,
    clock,
    db,
    directory,
    dossiers,
    entries,
    evaluators,
    extract,
    ids,
    me_lobby,
    participant,
    photos,
    picking,
    results,
    sample_data,
    submissions,
    timeline,
    visibility,
    visibility_grid,
    workflow,
)
from applydesk.exercises import ordinaries, stored_all
from applydesk.gate import operates, same_site, signed_in
from applydesk.lookups import application_or_404, dossier_or_404, exercise_or_404
from applydesk.models import Application, Person
from applydesk.models import Exercise as ExerciseRow
from applydesk.web import USER_LOBBY, picture_response, pictures_at, render, url_path
from cordware.graph import Directory, GraphError
from cordware.identity import current_identity

# Open to every signed-in person (segment AD4C): each page answers only
# whom it concerns (`participant.may_see`, `owns`); the dossier page its
# exercise's operators and the evaluators paired with it (segment AD5).
router = APIRouter(prefix="/me", dependencies=[Depends(signed_in)])


def _person(request: Request) -> int | None:
    """The signed-in person's row ID, resolved once per request (as
    `gate.viewer` resolves the viewer once): the page may ask twice."""
    held = getattr(request.state, "applydesk_participant", ...)
    if held is ...:
        held = participant.signed_in(current_identity(request))
        request.state.applydesk_participant = held
    return held


def _on_me(found: sample_data.Exercise) -> bool:
    return participant.on_me(found, participant.archived_ids([found.public_id]))


def _own(request: Request, found: sample_data.Exercise) -> tuple[sample_data.Application, ...]:
    """The signed-in person's own applications in the exercise, as started."""
    return tuple(
        a for a in participant.my_applications(_person(request)) if a.exercise_id == found.public_id
    )


@router.get("", name="applydesk_me")
def me(request: Request) -> Response:
    """The User Lobby, the signed-in person's (segments AD4A, AD4H): a row
    per exercise they take part in (`me_lobby.rows`)."""
    # As the database has them; a deleted one is gone (segment AD2B), and
    # ordinary exercises with the samples.
    live = ordinaries() + stored_all(sample_data.EXERCISES)
    person_id = _person(request)
    admitted, mine = participant.lobby(person_id, live)
    # Segment AD5: each exercise where the person reviews dossiers now.
    reviewing = evaluators.counts(live, current_identity(request))
    return render(
        request,
        "applydesk/me/home.html",
        area=USER_LOBBY,
        rows=me_lobby.rows(person_id, admitted, mine, live, reviewing),
        email=(identity.email if (identity := current_identity(request)) else None) or "",
    )


@router.get("/exercises/{exercise_id}", name="applydesk_me_exercise")
def exercise(request: Request, exercise_id: str) -> Response:
    found = exercise_or_404(exercise_id)
    # Segment AD5: the gates where the person reviews dossiers now.
    # Segment AD5, and a past evaluator whom a released outcome opens their
    # dossiers to again, read-only (segment AD2V; Codex on cordware#247).
    reviewing, reopened = (
        evaluators.listed(found, current_identity(request)) if _on_me(found) else ((), ())
    )
    # Only to someone its Form admits, who has applied (segment AD4A), or
    # who reviews its dossiers (segment AD5), or reads them again.
    if not reviewing and not reopened and not participant.may_see(_person(request), found):
        raise HTTPException(status_code=404)
    # The same timeline as the operator's Home (segment AD1I, rung 5): it
    # holds nothing operator-only, and takes no Next step line.
    # The signed-in person's own here (segment AD4A).
    mine = _own(request, found)
    person = _person(request)
    return render(
        request,
        "applydesk/me/exercise.html",
        area=USER_LOBBY,
        exercise=found,
        # With what an operator added for them (segment AD7B, R8).
        tl=timeline.of(
            found,
            applicant=True,
            added=entries.on_timeline(found.public_id, person) if person is not None else (),
        ),
        short=clock.short,
        mine=mine,
        names=me_lobby.names(mine),
        since=me_lobby.since,
        results=results.mine,
        help_contact=sample_data.help_contact(found),
        changed=changes.concerning(found.public_id, _person(request)),  # segment AD3, R6
        form_state=workflow.form_state,
        form_closed=workflow.form_closed,
        # Segment AD4C: offered to someone who may apply while it is open.
        start_refusal=submissions.start_refusal(found.public_id, _person(request)),
        # Segment AD4F: after Create dossiers, the dossiers to pick from.
        free=picking.free_of(found.public_id, _person(request)),
        said=START_SAID.get(request.query_params.get("said", ""), ""),
        # Segment AD5: the Dossiers to review card, the evaluator's alone.
        reviewing=evaluators.tables(found, reviewing),
        reopened=evaluators.tables(found, reopened, results=True),
    )


@router.get(
    "/exercises/{exercise_id}/applications/{application_id}", name="applydesk_me_application"
)
def application(request: Request, exercise_id: str, application_id: str) -> Response:
    found = exercise_or_404(exercise_id)
    if not _on_me(found):  # closed with its exercise (author, 2026-11-18)
        raise HTTPException(status_code=404)
    app = application_or_404(found, application_id)
    # Only its own applicant reaches an application (segment AD4A):
    # anyone else, the super-admin included, has a 404, as for none.
    if not participant.owns(_person(request), app.public_id):
        raise HTTPException(status_code=404)
    return _application_page(request, found, app)


def _application_page(
    request: Request,
    found: sample_data.Exercise,
    app: sample_data.Application,
    *,
    sent: dict[str, submissions.Value] | None = None,
    problems: dict[str, str] | None = None,
    said: str = "",
    status_code: int = 200,
) -> Response:
    """The application: its answers to read, or, for a draft while the
    form is open, the form to save and submit (segment AD4C); ``sent``
    and ``problems`` redraw a submit the rules refused."""
    said = said or APPLICATION_SAID.get(request.query_params.get("said", ""), "")
    draft = submissions.draft_of(app.public_id)
    editable = draft is not None and submissions.workable(found.public_id, _person(request))
    entry = picking.held(app.public_id)
    held = photos.held_by(app.public_id)
    return render(
        request,
        "applydesk/me/application.html",
        status_code=status_code,
        area=USER_LOBBY,
        exercise=found,
        application=app,
        name=me_lobby.names(_own(request, found))[app.public_id],
        draft=draft if editable else None,
        # Segment AD4F: the Create dossiers dossier it is for, if one.
        dossier=entry,
        answers=sent if sent is not None else (draft.answers if draft else {}),
        problems=problems or {},
        said=said,
        pool_members=functools.partial(submissions.pool_members, found.public_id),
        held={key: h for key, h in held.items() if h.deleted_at is None},
        photo_limits={k: v // (1024 * 1024) for k, v in photos.MAX_UPLOAD_BYTES.items()},
        answered=visibility_grid.evaluators_split(found, app, entry.fields if entry else None),
        **pictures_at(
            request,
            held,
            f"/me/exercises/{found.public_id}/applications/{app.public_id}/photos/",
            sample_data.timezone(found),
            named=True,
        ),
        form_state=workflow.form_state(found),
        form_closed=workflow.form_closed(found),
        withdrawal_closed_by=workflow.withdrawal_closed_by(found.public_id, app.public_id),
        results=results.mine(found.public_id, app.public_id),
        help_contact=sample_data.help_contact(found),
        # Segment AD2V: what the outcomes released to candidates open to
        # them beyond their form (ruling 79), once a dossier holds it.
        opened=(
            visibility_grid.viewed_results(
                found.public_id,
                app.public_id,
                visibility_grid.candidate_view(
                    visibility.of(found.public_id), found.public_id, app.public_id
                ),
            )
            if app.state != "Draft"
            else ()
        ),
    )


#: What the application page says after a save or a submit (AD4C).
APPLICATION_SAID = {"saved": "Draft saved.", "submitted": "Submitted.", "withdrawn": "Withdrawn."}

#: What *Start an application* says when it is refused, by `Refused.key`.
START_SAID = {
    "not_admitted": "You are not among those who may apply to this exercise.",
    "closed": "Applications are closed.",
    "no_form": "This exercise's form is not published yet.",
    "at_most": "You already hold the most applications this exercise allows.",
    # Segment AD4F: a Form after Create dossiers.
    "pick": "Choose which dossier to apply for.",
    "none_free": "Each of your dossiers here already has an application.",
    "no_dossier": "Your dossiers here are not ready yet.",
    "dossier_taken": "That dossier already has an application.",
    "not_your_dossier": "That dossier is not one of yours here.",
    "again": "Not started: something else changed at the same moment. Try again.",
}

#: What a save or a withdrawal says when another change won (AP5).
_LOST = "Not saved: this application changed at the same moment. Check it below and try again."


def _row(session: Session, exercise_id: str) -> ExerciseRow:
    found = session.scalar(select(ExerciseRow).where(ExerciseRow.public_id == exercise_id))
    if found is None:
        raise HTTPException(status_code=404)
    return found


def _viewer(session: Session, request: Request) -> Person:
    person_id = _person(request)
    person = session.get(Person, person_id) if person_id is not None else None
    if person is None:
        raise HTTPException(status_code=404)
    return person


@router.post("/exercises/{exercise_id}/applications", name="applydesk_me_start")
async def start(request: Request, exercise_id: str) -> Response:
    """*Start an application* (segment AD4C): a draft on the form as
    published, or the applicant's open one; its page next. After Create
    dossiers it is for the ``dossier`` posted (segment AD4F)."""
    same_site(request)
    wanted = str((await request.form()).get("dossier", ""))
    return await run_in_threadpool(_start, request, exercise_id, wanted)


def _start(request: Request, exercise_id: str, wanted: str) -> Response:
    found = exercise_or_404(exercise_id)
    if not participant.may_see(_person(request), found):
        raise HTTPException(status_code=404)
    session = db.new_session()
    try:
        try:
            draft = submissions.start(
                session, _row(session, exercise_id), _viewer(session, request), wanted
            )
        except submissions.Refused as refused:
            session.rollback()
            path = f"/me/exercises/{exercise_id}?said={refused.key}"
            return RedirectResponse(url_path(request, path), status_code=303)
        session.commit()
    except (IntegrityError, OperationalError) as error:
        session.rollback()
        if not db.lost_a_race(error):
            raise
        path = f"/me/exercises/{exercise_id}?said=again"
    else:
        path = f"/me/exercises/{exercise_id}/applications/{draft.public_id}"
    finally:
        session.close()
    return RedirectResponse(url_path(request, path), status_code=303)


@router.post(
    "/exercises/{exercise_id}/applications/{application_id}", name="applydesk_me_application_save"
)
async def save_application(request: Request, exercise_id: str, application_id: str) -> Response:
    """*Save draft* and *Submit* (segment AD4C): the answers kept, and on
    *Submit* checked against the version's rules; refused ones redrawn. A
    photo question's picture comes as a file with its frame (segment AD4E),
    so the body is bounded by the version's photo questions first."""
    same_site(request)
    asked = await run_in_threadpool(_photo_questions, request, exercise_id, application_id)
    limit = _BODY_BASE + sum(photos.MAX_UPLOAD_BYTES.get(c.kept_as, 0) for c in asked.values())
    length = request.headers.get("content-length", "")
    # A version with photo questions takes a body only of a stated size, as
    # U4's upload does: Starlette spools a file whole before any read, and
    # the server holds a body to its Content-Length (Codex on #4440). With
    # none, no file is taken at all.
    if asked and not length:
        raise HTTPException(status_code=411, detail="The form did not say its size. Send it again.")
    if length and (not length.isdecimal() or len(length) > 18 or int(length) > limit):
        raise HTTPException(status_code=413, detail="The pictures are too large to send.")
    form = await request.form(max_files=len(asked), max_fields=_MAX_FIELDS)
    pictures: dict[str, tuple[str, bytes]] = {}
    for key, card in asked.items():
        upload = form.get(f"{key}{_FILE}")
        if isinstance(upload, UploadFile) and upload.filename:
            cap = photos.MAX_UPLOAD_BYTES.get(card.kept_as, 0)
            pictures[key] = (upload.filename, await upload.read(cap + 1))
    return await run_in_threadpool(_save, request, exercise_id, application_id, form, pictures)


#: What a form post may hold beside its pictures (segment AD4E).
_BODY_BASE = 1024 * 1024
#: The most fields a form post may carry: a long form's answers, each list
#: choice its own field.
_MAX_FIELDS = 5000
#: A photo question's file, frame and *Remove* fields, after its key.
_FILE, _FRAME, _REMOVE = "__file", "__frame", "__remove"
#: A frame as the page's script sends it: center x, center y, width and turn,
#: plain decimals (as U4's).
_FRAME_TEXT = re.compile(r"-?[0-9]{1,6}(?:\.[0-9]{1,6})?(?:,-?[0-9]{1,6}(?:\.[0-9]{1,6})?){3}")


def _photo_questions(
    request: Request, exercise_id: str, application_id: str
) -> dict[str, sample_data.FormCard]:
    """The photo questions the application's version asks, by key: 404
    unless the viewer owns it in this exercise, checked before the body is
    read (the cumulative read, AD4E)."""
    found = exercise_or_404(exercise_id)
    app = application_or_404(found, application_id)
    if not participant.owns(_person(request), app.public_id):
        raise HTTPException(status_code=404)
    session = db.new_session()
    try:
        row = session.scalar(select(Application).where(Application.public_id == application_id))
        return submissions.photo_cards(submissions.cards(session, row)) if row is not None else {}
    finally:
        session.close()


def _frame(text: object, card: sample_data.FormCard) -> photos.Frame | None:
    """The frame the page sent for a photo question, or None (none sent, or
    not four plain decimals: the picture is then fitted, centered)."""
    if not isinstance(text, str) or _FRAME_TEXT.fullmatch(text) is None:
        return None
    ratio = photos.ratio_of(card.ratio_w, card.ratio_h)
    if ratio is None:
        return None
    cx, cy, width, angle = (float(v) for v in text.split(","))
    return photos.Frame(cx, cy, width, angle, ratio=ratio)


def _pictures(
    session: Session,
    exercise: ExerciseRow,
    row: Application,
    person: Person | None,
    form: FormData,
    pictures: dict[str, tuple[str, bytes]],
) -> dict[str, str]:
    """Keep each picture sent and remove each one ticked off, before the
    answers are saved (segment AD4E); a refused picture's reason by key,
    the one held kept."""
    refused: dict[str, str] = {}
    for key, card in submissions.photo_cards(submissions.cards(session, row)).items():
        try:
            if key in pictures:
                name, data = pictures[key]
                ratio = photos.ratio_of(card.ratio_w, card.ratio_h)
                photos.keep(
                    session,
                    exercise,
                    row,
                    key,
                    data,
                    _frame(form.get(f"{key}{_FRAME}"), card),
                    kept_as=card.kept_as,
                    file_name=name,
                    actor=person,
                    ratio=ratio,
                )
            elif form.get(f"{key}{_REMOVE}") == "1":
                photos.remove(session, exercise, row, key, actor=person)
        except photos.PhotoRefused as why:
            refused[key] = str(why)
    return refused


def _save(
    request: Request,
    exercise_id: str,
    application_id: str,
    form: FormData,
    pictures: dict[str, tuple[str, bytes]] | None = None,
) -> Response:
    found = exercise_or_404(exercise_id)
    app = application_or_404(found, application_id)
    if not participant.owns(_person(request), app.public_id):
        raise HTTPException(status_code=404)
    action = str(form.get("action", "save"))
    if action not in ("save", "submit"):
        raise HTTPException(status_code=400)
    opened = ids.revision(str(form.get("revision", "")))
    if opened is None:
        raise HTTPException(status_code=400)
    photo_refused: dict[str, str] = {}
    sent: dict[str, submissions.Value] | None = None
    session = db.new_session()
    try:
        row = session.scalar(select(Application).where(Application.public_id == application_id))
        if row is None:
            raise HTTPException(status_code=404)
        exercise = _row(session, exercise_id)
        person = _viewer(session, request)
        sent = submissions.from_post(
            submissions.cards(session, row),
            lambda key: [str(v).replace("\0", "") for v in form.getlist(key)],
        )
        try:
            # Pictures first, so the save's answers name them; a refused one
            # keeps the draft from being submitted (segment AD4E). The
            # application is locked and its revision checked before any is
            # written, so two first saves take turns (Codex on #4440).
            row = submissions.guard(session, exercise, row, opened, submitting=action == "submit")
            photo_refused = _pictures(session, exercise, row, person, form, pictures or {})
            if photo_refused:
                action = "save"
            if action == "submit":
                known = submissions.known_in(exercise_id, _finder(request))
                problems = submissions.submit(session, exercise, row, person, sent, opened, known)
            else:
                submissions.save(session, exercise, row, person, sent, opened)
                problems = {}
        except submissions.Refused as refused:
            # Past the maximum, or its dossier removed (AD4F), the save
            # stands, its answers kept as a draft (AD4D rung 3); any other
            # refusal changes nothing.
            if refused.key in ("at_most", "dossier_removed"):
                session.commit()
            else:
                session.rollback()
            # A stale page is redrawn from what is saved, so the next save
            # cannot overwrite the newer one unseen (the cold read).
            kept = None if refused.key == "stale" else sent
            return _application_page(
                request, found, app, sent=kept, said=str(refused), status_code=409
            )
        session.commit()
    except (IntegrityError, OperationalError) as error:
        session.rollback()
        if not db.lost_a_race(error):
            raise
        # The typed answers kept, unless a newer save won: then it is drawn,
        # as for a stale page.
        now = submissions.draft_of(application_id)
        kept = sent if now is not None and now.revision == opened else None
        return _application_page(request, found, app, sent=kept, said=_LOST, status_code=409)
    finally:
        session.close()
    if photo_refused:
        said = "Saved, but a picture was not kept: see the questions marked below."
        return _application_page(
            request, found, app, problems=photo_refused, said=said, status_code=422
        )
    if problems:
        said = "Not submitted: see the questions marked below. Your answers are saved."
        return _application_page(request, found, app, problems=problems, said=said)
    said = "submitted" if action == "submit" else "saved"
    path = f"/me/exercises/{exercise_id}/applications/{application_id}?said={said}"
    return RedirectResponse(url_path(request, path), status_code=303)


@router.post(
    "/exercises/{exercise_id}/applications/{application_id}/withdraw",
    name="applydesk_me_application_withdraw",
)
async def withdraw_application(request: Request, exercise_id: str, application_id: str) -> Response:
    """*Withdraw* (segment AD4D rung 4; rulings 45 and 49): a submitted
    application taken back, with an optional reason, until a gate holding
    its dossier has *Results in*."""
    same_site(request)
    form = await request.form()
    reason = str(form.get("reason", "")).replace("\0", "")
    return await run_in_threadpool(_withdraw, request, exercise_id, application_id, reason)


def _withdraw(request: Request, exercise_id: str, application_id: str, reason: str) -> Response:
    found = exercise_or_404(exercise_id)
    if not _on_me(found):  # an exercise off /me is read-only, as its pages (cold read)
        raise HTTPException(status_code=404)
    app = application_or_404(found, application_id)
    if not participant.owns(_person(request), app.public_id):
        raise HTTPException(status_code=404)
    session = db.new_session()
    try:
        row = session.scalar(select(Application).where(Application.public_id == application_id))
        if row is None:
            raise HTTPException(status_code=404)
        exercise = _row(session, exercise_id)
        person = _viewer(session, request)
        try:
            submissions.withdraw(session, exercise, row, person, reason)
        except submissions.Refused as refused:
            session.rollback()
            # Redrawn as it now stands, the refusal said (a stale page).
            fresh = application_or_404(found, application_id)
            return _application_page(request, found, fresh, said=str(refused), status_code=409)
        session.commit()
    except (IntegrityError, OperationalError) as error:
        session.rollback()
        if not db.lost_a_race(error):
            raise
        fresh = application_or_404(found, application_id)
        return _application_page(request, found, fresh, said=_LOST, status_code=409)
    finally:
        session.close()
    path = f"/me/exercises/{exercise_id}/applications/{application_id}?said=withdrawn"
    return RedirectResponse(url_path(request, path), status_code=303)


def _finder(request: Request) -> Directory | None:
    """The directory as the applicant sees it, None when there is none to
    ask (then only a panel's members can be named)."""
    try:
        return directory.for_request(request)
    except GraphError:
        return None


@router.get("/exercises/{exercise_id}/people", name="applydesk_me_people")
def people_search(request: Request, exercise_id: str, pool: str = "", q: str = "") -> Response:
    """*Select people*'s typeahead (segment AD4C), for someone who may
    apply now and a pool the published form's questions name: a panel's
    members whose name or address holds the text, else the people the
    directory finds (never Apply Desk's own records), as [name, email]."""
    found = exercise_or_404(exercise_id)
    # Only while the person could answer it: the exercise on /me to them
    # (Codex on #4300: a reverted exercise's panels stayed searchable),
    # and its form open to them, published.
    person = _person(request)
    if not participant.may_see(person, found) or not submissions.workable(found.public_id, person):
        raise HTTPException(status_code=404)
    session = db.new_session()
    try:
        named = submissions.people_pools(session, _row(session, exercise_id))
    finally:
        session.close()
    if pool not in named:
        raise HTTPException(status_code=404)
    return JSONResponse({"people": submissions.pool_search(exercise_id, pool, q, _finder(request))})


def _admitted(request: Request, found: sample_data.Exercise, dossier_id: str) -> evaluators.Access:
    """Who opens a dossier (segment AD5; ruling 9): its exercise's
    operators (no gates); an evaluator `evaluators.access` admits. 404 for
    anyone else."""
    if operates(request, found.public_id):
        return evaluators.Access()
    found_access = evaluators.access(found, current_identity(request), dossier_id)
    if found_access is None:
        raise HTTPException(status_code=404)
    return found_access


@router.get(
    "/exercises/{exercise_id}/dossiers/{dossier_id}",
    name="applydesk_me_dossier",
)
def dossier(request: Request, exercise_id: str, dossier_id: str) -> Response:
    """The dossier (rulings 5, 6, 9, 13 and 25): the *Shown to
    reviewers* section only; in a blind exercise the applicant's name and
    identifiers redacted. Named by its own ID, never the application's.
    Its exercise's operators open it; an evaluator paired with it at a gate
    from the gate's send until its results are in (segment AD5). A Create
    dossiers dossier too (segment AD4F): its title, its fields, and its
    submitted application's answers."""
    found = exercise_or_404(exercise_id)
    if not _on_me(found):  # closed with its exercise (author, 2026-11-18)
        raise HTTPException(status_code=404)
    access = _admitted(request, found, dossier_id)
    entry = dossiers.hand_row(found.public_id, dossier_id)
    app = (
        sample_data.by_dossier(found.public_id, dossier_id)
        if entry is not None
        else dossier_or_404(found, dossier_id)
    )
    if app is not None and app.state == "Draft":  # as its photos (segment AD5)
        raise HTTPException(status_code=404)
    if access.gates or access.past:
        evaluators.record_view(
            _person(request),
            current_identity(request),
            found.public_id,
            dossier_id,
            # A past evaluator's reopened read says so (the cumulative read).
            access.gates + tuple(f"{g} (opened again)" for g in access.past),
        )
    keys = visibility_grid.reader_keys(found, access.gates, access.past)
    shown: tuple[tuple[str, str, str], ...] = ()
    if entry is not None:
        shown = visibility_grid.dossier_answers(found, entry, app, keys)
    elif app is not None:
        shown = extract.viewed_answers(found, app, keys)
    return render(
        request,
        "applydesk/me/dossier.html",
        area=USER_LOBBY,
        exercise=found,
        dossier_id=dossier_id,
        entry=entry,
        application=app,
        shown=shown,
        earlier=visibility_grid.viewed_results(
            found.public_id, app.public_id if app is not None else dossier_id, keys
        ),
        **pictures_at(
            request,
            photos.held_by(app.public_id) if app is not None else {},
            f"/me/exercises/{found.public_id}/dossiers/{dossier_id}/photos/",
            sample_data.timezone(found),
        ),
    )


@router.get(
    "/exercises/{exercise_id}/applications/{application_id}/photos/{key}.jpg",
    name="applydesk_me_application_photo",
)
def application_photo(
    request: Request, exercise_id: str, application_id: str, key: str
) -> Response:
    """A picture an applicant's application holds (segment AD4E): to its
    applicant only, as the application page itself."""
    found = exercise_or_404(exercise_id)
    if not _on_me(found):  # as the application page (the cumulative read)
        raise HTTPException(status_code=404)
    app = application_or_404(found, application_id)
    if not participant.owns(_person(request), app.public_id):
        raise HTTPException(status_code=404)
    return picture_response(request, photos.read(app.public_id, key))


@router.get(
    "/exercises/{exercise_id}/dossiers/{dossier_id}/photos/{key}.jpg",
    name="applydesk_me_dossier_photo",
)
def dossier_photo(request: Request, exercise_id: str, dossier_id: str, key: str) -> Response:
    """A picture on a dossier, to whoever its page admits (segment AD4E),
    only where its question is *Shown to evaluators* and the application
    submitted, as the page shows its answers."""
    found = exercise_or_404(exercise_id)
    if not _on_me(found):
        raise HTTPException(status_code=404)
    access = _admitted(request, found, dossier_id)  # as its page (segment AD5)
    app = dossier_or_404(found, dossier_id)
    if app.state == "Draft":
        raise HTTPException(status_code=404)
    keys = visibility_grid.reader_keys(found, access.gates, access.past)
    shown = {k for _, _, k in extract.viewed_answers(found, app, keys)}
    if key not in shown:
        raise HTTPException(status_code=404)
    return picture_response(request, photos.read(app.public_id, key))
