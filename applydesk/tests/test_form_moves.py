"""The form's moves, Home's next step (ruling 76, segment AD2C rung 9),
its closing on its date and reopening (segment AD3 rung 1), and a
published stage's locks on a Process save (ruling 35): the form opens
once the exercise is published, each move audited; a published
stage keeps its name and dates until reverted, and the revert is
audited."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from applydesk import (
    db,
    extract,
    handoff,
    local_seed,
    locks,
    process_store,
    sample_data,
    stages,
    workflow,
)
from applydesk.lookups import exercise_or_404
from applydesk.models import AuditEvent, Exercise
from applydesk.models import Stage as StageRow
from applydesk.process_store import Refused
from applydesk.tests._host import host_with

LOBBY = "/applydesk/operator/exercises"
DRAFT = "c4xh2ndv6s"  # a draft exercise with a form
OPEN = "r6tm4kq9wz"  # published, its form open
DONE = "wa9juxbc2t"  # published, its form closed


def _client() -> TestClient:
    return TestClient(host_with(("applydesk",))[0], follow_redirects=False)


def _events(kind: str) -> int:
    session = db.new_session()
    try:
        return len(list(session.scalars(select(AuditEvent).where(AuditEvent.event_type == kind))))
    finally:
        session.close()


def test_home_offers_the_form_s_next_move() -> None:
    client = _client()
    draft = client.get(f"{LOBBY}/{DRAFT}").text
    assert ">Open form</button>" in draft and "data-tl-form disabled" in draft
    assert "A draft&#39;s form opens once the exercise is published." in draft
    opened = client.get(f"{LOBBY}/{OPEN}").text
    assert ">Close form</button>" in opened and "data-tl-form disabled" not in opened
    assert 'name="to" value="closed"' in opened
    done = client.get(f"{LOBBY}/{DONE}").text  # closed, a gate's results in: nothing to do
    assert "data-tl-form " not in done and "data-tl-form>" not in done


def test_closing_the_form_moves_it_forward_once_and_audits_it() -> None:
    client = _client()
    moved = client.post(f"{LOBBY}/{OPEN}/form/move", data={"to": "closed"})
    assert moved.status_code == 303 and "form_said=closed" in moved.headers["location"]
    assert workflow.form_state(exercise_or_404(OPEN)) == "Closed"
    assert _events("exercise.form_closed") == 1
    # The timeline was recorded first, as Process would save it.
    assert stages.plan_of(OPEN).stages[0].key
    again = client.post(f"{LOBBY}/{OPEN}/form/move", data={"to": "closed"})
    assert "form_said=form_state" in again.headers["location"]
    home = client.get(again.headers["location"].removeprefix("http://testserver")).text
    assert "The form has moved since this page opened" in home
    assert _events("exercise.form_closed") == 1


def test_a_draft_s_form_does_not_open() -> None:
    session = db.new_session()
    try:
        with pytest.raises(Refused) as draft:
            process_store.move_form(session, DRAFT, "open", False, None)
        assert draft.value.key == "draft"
    finally:
        session.close()
    refused = _client().post(f"{LOBBY}/{DRAFT}/form/move", data={"to": "open"})
    assert "form_said=draft" in refused.headers["location"]
    assert _client().post(f"{LOBBY}/{DRAFT}/form/move", data={"to": "sideways"}).status_code == 400


def test_a_published_stage_keeps_its_name_and_dates_until_reverted() -> None:
    built = tuple(replace(st, status="Published") for st in stages.plan_of(DONE).stages)
    session = db.new_session()
    try:
        process_store.save(session, DONE, built, process_store.revision(DONE), None)
        session.commit()
        stored = process_store.load(session, DONE)
        assert stored is not None
        renamed = (replace(stored.stages[0], name="Renamed"), *stored.stages[1:])
        with pytest.raises(Refused) as locked:
            process_store.save(session, DONE, renamed, process_store.revision(DONE), None)
        assert locked.value.key == "published" and "revert it to draft" in str(locked.value)
        session.rollback()
        # Reverted to draft, the same change saves, and the revert is audited.
        reverted = (
            replace(stored.stages[0], name="Renamed", status="Draft", revert_reason="Wrong name"),
            *stored.stages[1:],
        )
        process_store.save(session, DONE, reverted, process_store.revision(DONE), None)
        session.commit()
    finally:
        session.close()
    assert _events("exercise.stage_reverted") == 1
    session = db.new_session()
    try:
        event = session.scalar(
            select(AuditEvent).where(AuditEvent.event_type == "exercise.stage_reverted")
        )
        assert event is not None and event.detail["reason"] == "Wrong name"
    finally:
        session.close()


def _published() -> tuple[stages.Stage, ...]:
    built = tuple(replace(st, status="Published") for st in stages.plan_of(DONE).stages)
    session = db.new_session()
    try:
        process_store.save(session, DONE, built, process_store.revision(DONE), None)
        session.commit()
        stored = process_store.load(session, DONE)
        assert stored is not None
        return stored.stages
    finally:
        session.close()


def test_a_published_stage_s_end_is_extended() -> None:
    """The cold read on rungs 7-10: its end stays editable (ruling 35), an
    extension keeping it open; its start, and who sees it, do not."""
    stored = _published()
    first = stored[0]
    assert first.when is not None
    later = replace(first.when, end=first.when.end + timedelta(days=7))
    session = db.new_session()
    try:
        process_store.save(
            session,
            DONE,
            (replace(first, when=later), *stored[1:]),
            process_store.revision(DONE),
            None,
        )
        session.commit()
        for change in (
            replace(first, when=replace(later, start=later.start - timedelta(days=1))),
            replace(first, when=later, shown=not first.shown),
        ):
            with pytest.raises(Refused) as locked:
                process_store.save(
                    session, DONE, (change, *stored[1:]), process_store.revision(DONE), None
                )
            assert locked.value.key == "published"
            session.rollback()
    finally:
        session.close()


def test_a_published_group_s_gates_keep_who_sees_them() -> None:
    """Codex on #4321: one gate of a published group hidden, its sibling
    still shown, leaves the stage shown; the save refuses it all the same."""
    stored = _published()
    review = stored[1]
    first = review.columns[0]
    assert isinstance(first, stages.Gate) and len(review.columns) > 1
    changed = list(stored)
    changed[1] = replace(review, columns=(replace(first, shown=False), *review.columns[1:]))
    session = db.new_session()
    try:
        with pytest.raises(Refused) as locked:
            process_store.save(session, DONE, tuple(changed), process_store.revision(DONE), None)
        assert locked.value.key == "published"
    finally:
        session.close()


def test_nothing_is_added_to_a_published_stage() -> None:
    """The page disables a published stage's adds; a save refuses them too."""
    stored = _published()
    # Interviews' gate moved into Review, both published (segment AD2Z:
    # Review holds gates alone, Interviews its one gate).
    review, interviews = stored[1], stored[3]
    moved = interviews.columns[0]
    assert isinstance(moved, stages.Gate)
    changed = list(stored)
    changed[1] = replace(review, columns=(*review.columns, moved))
    changed[3] = replace(interviews, columns=())
    session = db.new_session()
    try:
        with pytest.raises(Refused) as locked:
            process_store.save(session, DONE, tuple(changed), process_store.revision(DONE), None)
        assert locked.value.key == "published" and "add to it" in str(locked.value)
    finally:
        session.close()


def test_the_form_keeps_its_state_when_it_moves_stage() -> None:
    """The cold read on rungs 7-10: a closed form moved to another stage
    stays closed, rather than reseeded open from the sample."""
    client = _client()
    client.post(f"{LOBBY}/{OPEN}/form/move", data={"to": "closed"})
    session = db.new_session()
    try:
        stored = process_store.load(session, OPEN)
        assert stored is not None
        (first,) = stored.stages
        # Its stage reverted (FA2), the form moved on to a new one after it.
        later = replace(first, key="", name="Next", status="Draft", columns=())
        moved = (replace(first, form=False, status="Draft"), later)
        process_store.save(session, OPEN, moved, stored.revision, None)
        session.commit()
        assert process_store.form_state(session, OPEN) == "closed"
        # Its own form stage: each sample's timeline is stored (segment AD2H).
        holder = session.scalar(
            select(StageRow)
            .join(Exercise, Exercise.id == StageRow.exercise_id)
            .where(
                Exercise.public_id == OPEN,
                StageRow.kind == "form",
                StageRow.retired_at.is_(None),
            )
        )
        assert holder is not None and holder.form_closed_at is not None  # moved with it
    finally:
        session.close()


def test_a_first_save_refused_says_so_on_home(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(*_: object, **__: object) -> int:
        raise Refused("A rule reads amiss.")

    monkeypatch.setattr(process_store, "save", refuse)
    moved = _client().post(f"{LOBBY}/{OPEN}/form/move", data={"to": "closed"})
    assert "form_said=unsaved" in moved.headers["location"]


def test_a_draft_made_published_by_its_stages_opens_its_form() -> None:
    """Codex on #4161: an exercise made as a draft is published by
    publishing a stage; its form then opens, though the sample's stored
    state still says Draft."""
    built = stages.plan_of(DRAFT).stages
    session = db.new_session()
    try:
        published = (replace(built[0], status="Published"), *built[1:])
        process_store.save(session, DRAFT, published, process_store.revision(DRAFT), None)
        session.commit()
    finally:
        session.close()
    exercise = exercise_or_404(DRAFT)
    assert exercise.state == "Draft"  # the sample's own, unchanged
    action = workflow.form_action(exercise)
    assert action is not None and action[1:] == ("open", "")
    moved = _client().post(f"{LOBBY}/{DRAFT}/form/move", data={"to": "open"})
    assert "form_said=open" in moved.headers["location"]
    assert workflow.form_state(exercise_or_404(DRAFT)) == "Open"


def test_the_form_keeps_its_state_when_removed_and_added_back_later() -> None:
    """Codex on #4161: a closed form removed in one save and added to
    another stage in the next stays closed, rather than reseeded open."""
    _client().post(f"{LOBBY}/{OPEN}/form/move", data={"to": "closed"})
    session = db.new_session()
    try:
        stored = process_store.load(session, OPEN)
        assert stored is not None
        (first,) = stored.stages
        without = (replace(first, form=False, status="Draft"),)
        process_store.save(session, OPEN, without, stored.revision, None)
        session.commit()
        again = process_store.load(session, OPEN)
        assert again is not None
        later = replace(first, key="", name="Next", status="Draft", columns=())
        back = (again.stages[0], later)
        process_store.save(session, OPEN, back, again.revision, None)
        session.commit()
        assert process_store.form_state(session, OPEN) == "closed"
    finally:
        session.close()


def test_a_reopened_form_stays_open_when_removed_and_added_back() -> None:
    """Codex on #4548: closed on one stage, moved, reopened on the next,
    then removed and added back: the first stage's record is out of date."""
    _client().post(f"{LOBBY}/{OPEN}/form/move", data={"to": "closed"})
    session = db.new_session()

    def save(*built: stages.Stage) -> tuple[stages.Stage, ...]:
        process_store.save(session, OPEN, built, process_store.revision(OPEN), None)
        session.commit()
        stored = process_store.load(session, OPEN)
        assert stored is not None
        return stored.stages

    try:
        stored = process_store.load(session, OPEN)
        assert stored is not None
        (first,) = stored.stages
        later = replace(first, key="", name="Next", status="Draft", columns=())
        bare, held = save(replace(first, form=False, status="Draft"), later)
        process_store.move_form(session, OPEN, "reopened", True, None)
        session.commit()
        bare, empty = save(bare, replace(held, form=False))
        save(bare, replace(empty, form=True))
        assert process_store.form_state(session, OPEN) == "open"
    finally:
        session.close()


def test_a_draft_published_by_its_stages_opens_its_gate_pages() -> None:
    """Codex on cordware#230: an exercise made a draft and published by
    publishing a stage kept 404ing its gate's Evaluations page and
    bundle, read from its own state; Process's gate card and Evaluations
    kept saying it waits for publishing. Its stages say it is published."""
    plan = stages.plan_of(DRAFT)
    (gate,) = (c for c in plan.columns if isinstance(c, stages.Gate))
    client = _client()
    page = client.get(f"{LOBBY}/{DRAFT}/evaluations/{gate.key}").text
    assert "data-ev-draft" in page  # to read alone (ruling 60)
    session = db.new_session()
    try:
        published = tuple(replace(st, status="Published") for st in plan.stages)
        process_store.save(session, DRAFT, published, process_store.revision(DRAFT), None)
        session.commit()
    finally:
        session.close()
    assert exercise_or_404(DRAFT).state == "Draft"  # its own, as before
    assert "data-ev-draft" not in client.get(f"{LOBBY}/{DRAFT}/evaluations/{gate.key}").text
    process = client.get(f"{LOBBY}/{DRAFT}/process").text
    assert f"/evaluations/{gate.key}" in process
    assert "Once the exercise is published" not in process
    evaluations = client.get(f"{LOBBY}/{DRAFT}/evaluations").text
    assert "data-ev-draft" not in evaluations
    # The rest of the gate path reads it so too (the cold read on #4234):
    # its bundle, an old gate_<n> link, Home's gate link and next step,
    # and Extract.
    kind = handoff.KINDS[0]
    assert client.get(f"{LOBBY}/{DRAFT}/evaluations/{gate.key}/{kind}.csv").status_code == 200
    old = client.get(f"{LOBBY}/{DRAFT}/evaluations/gate_{gate.number}")
    assert old.status_code == 302 and old.headers["location"].endswith(f"/evaluations/{gate.key}")
    home = client.get(f"{LOBBY}/{DRAFT}").text
    assert f"/evaluations/{gate.key}" in home
    assert "A draft: the timeline" not in home
    assert not extract.of(exercise_or_404(DRAFT)).draft


def test_process_reads_its_revision_before_its_timeline(monkeypatch: pytest.MonkeyPatch) -> None:
    """Codex on cordware#230: read after the timeline, a save landing
    between would pair the old timeline with the new revision, and the
    page's next save would overwrite that save unrefused."""
    reads: list[str] = []
    plan_of, revision = stages.plan_of, workflow.process_revision

    def watched_plan(exercise_id: str) -> stages.Plan:
        reads.append("plan")
        return plan_of(exercise_id)

    def watched_revision(exercise_id: str) -> int:
        reads.append("revision")
        return revision(exercise_id)

    monkeypatch.setattr(stages, "plan_of", watched_plan)
    monkeypatch.setattr(workflow, "process_revision", watched_revision)
    assert _client().get(f"{LOBBY}/{DONE}/process").status_code == 200
    assert "revision" in reads and "plan" in reads
    assert reads.index("revision") < reads.index("plan")


def test_a_draft_published_by_its_stages_fixes_its_code() -> None:
    """Codex on cordware#230: G2 fixes a published exercise's code and who
    may apply, on Details and in the Lobby; an exercise published by its
    stages kept both editable, read from its own state."""
    from applydesk import exercises

    plan = stages.plan_of(DRAFT)
    session = db.new_session()
    try:
        published = tuple(replace(st, status="Published") for st in plan.stages)
        process_store.save(session, DRAFT, published, process_store.revision(DRAFT), None)
        session.commit()
    finally:
        session.close()
    shown, revision = exercises.stored_at(exercise_or_404(DRAFT))
    details = {
        "revision": revision,
        "name": shown.name,
        "code": "NEW-CODE",
        "description": shown.summary,
        "contact": shown.help_contact,
        "expected": "",
        "timezone": shown.timezone or sample_data.DEFAULT_TIMEZONE,
        "eligibility": shown.eligibility,
        "blind": shown.blind,
    }
    reply = _client().post(f"{LOBBY}/{DRAFT}/details", json=details)
    assert reply.status_code in (400, 409, 422), reply.text
    assert "Fixed once published" in reply.text
    session = db.new_session()
    try:
        with pytest.raises(exercises.Refused) as refused:
            exercises.save_panel(session, DRAFT, shown.name, "NEW-CODE", [], revision, None)
        assert refused.value.key == "code_fixed"
    finally:
        session.rollback()
        session.close()


def test_a_published_stage_keeps_its_gates_order() -> None:
    """Ruling 84's grips keep a published stage's items in place; a save
    swapping its gates is refused too (cold read on AD2I)."""
    stored = _published()
    at = next(
        i for i, st in enumerate(stored) if sum(isinstance(c, stages.Gate) for c in st.columns) > 1
    )
    st = stored[at]
    gates = [c for c in st.columns if isinstance(c, stages.Gate)]
    others = [c for c in st.columns if not isinstance(c, stages.Gate)]
    changed = list(stored)
    changed[at] = replace(st, columns=(gates[1], gates[0], *gates[2:], *others))
    session = db.new_session()
    try:
        with pytest.raises(Refused) as locked:
            process_store.save(session, DONE, tuple(changed), process_store.revision(DONE), None)
        assert locked.value.key == "published" and "reorder its gates" in str(locked.value)
    finally:
        session.close()


# --- Closing on its date, and reopening (segment AD3 rung 1) ---------------


def _end(exercise_id: str, end: datetime | None) -> None:
    """The form's stage ends at ``end``, the exercise's wall clock."""
    session = db.new_session()
    try:
        row = session.scalars(
            select(StageRow)
            .join(Exercise, Exercise.id == StageRow.exercise_id)
            .where(Exercise.public_id == exercise_id, StageRow.kind == "form")
        ).one()
        row.ends_at = end.replace(tzinfo=UTC) if end is not None else None
        session.commit()
    finally:
        session.close()


def _now(exercise_id: str) -> datetime:
    return sample_data.now(exercise_or_404(exercise_id))


def _grant() -> str:
    """The local seed's exercise with an open form, on the real clock."""
    return next(m for m in local_seed.seed_local() if m.name == local_seed.OPEN_FORM).public_id


def test_an_open_form_closes_when_its_stage_ends_and_opens_with_a_later_end() -> None:
    grant = _grant()
    client = _client()
    closed = _events("exercise.form_closed")  # the seed closes another's
    now = _now(grant)
    _end(grant, now + timedelta(days=3))
    assert workflow.form_state(exercise_or_404(grant)) == "Open"
    _end(grant, now - timedelta(days=1))
    exercise = exercise_or_404(grant)
    assert workflow.form_state(exercise) == "Closed"
    # Its stage does not wait on the form, which closed with it.
    st = stages.plan_of(grant).form_stage
    assert st is not None and locks.outstanding(exercise, st) == ()
    assert locks.stage_status(exercise, st) == "Completed"
    home = client.get(f"{LOBBY}/{grant}").text
    when = stages.closes_text(grant)
    assert "Closed on its date · " in home and f"The form closed on its date, {when}." in home
    assert "move its stage&#39;s end later on Process." in home
    assert "data-tl-form>" not in home and "Close form</button>" not in home
    assert f"Applications closed on {when}." in client.get(f"/applydesk/me/exercises/{grant}").text
    assert _events("exercise.form_closed") == closed  # nobody acted
    _end(grant, now + timedelta(days=3))
    assert workflow.form_state(exercise_or_404(grant)) == "Open"


def test_a_form_never_opened_holds_its_stage() -> None:
    """It does not close on its date, so the stage waits on it."""
    grant = _grant()
    _end(grant, _now(grant) - timedelta(days=1))
    session = db.new_session()
    try:
        for row in session.scalars(select(StageRow).where(StageRow.kind == "form")):
            row.form_state = "draft"
        session.commit()
    finally:
        session.close()
    exercise = exercise_or_404(grant)
    st = stages.plan_of(grant).form_stage
    assert st is not None and locks.outstanding(exercise, st) == ("the form was never opened",)
    assert locks.stage_status(exercise, st) == "Overdue"


def test_a_form_with_no_end_stays_open_until_closed() -> None:
    grant = _grant()
    _end(grant, None)
    assert workflow.form_state(exercise_or_404(grant)) == "Open"


def test_an_operator_reopens_a_form_they_closed() -> None:
    client = _client()
    client.post(f"{LOBBY}/{OPEN}/form/move", data={"to": "closed"})
    home = client.get(f"{LOBBY}/{OPEN}").text
    assert ">Reopen form</button>" in home and "The form was closed on " in home
    moved = client.post(f"{LOBBY}/{OPEN}/form/move", data={"to": "reopened"})
    assert "form_said=reopened" in moved.headers["location"]
    assert workflow.form_state(exercise_or_404(OPEN)) == "Open"
    assert _events("exercise.form_reopened") == 1
    again = client.post(f"{LOBBY}/{OPEN}/form/move", data={"to": "reopened"})
    assert "form_said=form_state" in again.headers["location"]


def test_a_closed_form_does_not_reopen_past_its_end() -> None:
    client = _client()
    client.post(f"{LOBBY}/{OPEN}/form/move", data={"to": "closed"})
    _end(OPEN, _now(OPEN) - timedelta(days=1))
    home = client.get(f"{LOBBY}/{OPEN}").text
    assert "Reopen form</button>" not in home and "then reopen the form." in home
    assert "Closed on its date" not in home  # an operator closed it
    refused = client.post(f"{LOBBY}/{OPEN}/form/move", data={"to": "reopened"})
    assert "form_said=past_end" in refused.headers["location"]
    # Its end moved later, it still waits to be reopened.
    _end(OPEN, _now(OPEN) + timedelta(days=3))
    assert workflow.form_state(exercise_or_404(OPEN)) == "Closed"
    assert ">Reopen form</button>" in client.get(f"{LOBBY}/{OPEN}").text


def test_a_closed_form_does_not_reopen_once_a_gate_s_results_are_in() -> None:
    client = _client()
    assert workflow.concluded_after_form(DONE)
    _end(DONE, _now(DONE) + timedelta(days=3))
    assert "Reopen form</button>" not in client.get(f"{LOBBY}/{DONE}").text
    refused = client.post(f"{LOBBY}/{DONE}/form/move", data={"to": "reopened"})
    assert "form_said=concluded" in refused.headers["location"]
    assert workflow.form_state(exercise_or_404(DONE)) == "Closed"


def test_a_later_end_does_not_reopen_the_form_once_a_gate_s_results_are_in() -> None:
    """The author, 2026-12-30: the date still changes, but the form that
    closed on it stays closed, and the page says why."""
    client = _client()
    session = db.new_session()
    try:
        row = session.scalars(
            select(StageRow)
            .join(Exercise, Exercise.id == StageRow.exercise_id)
            .where(Exercise.public_id == DONE, StageRow.kind == "form")
        ).one()
        row.form_state, row.form_closed_at = "open", None
        session.commit()
    finally:
        session.close()
    ended = _now(DONE) - timedelta(days=1)
    _end(DONE, ended)
    exercise = exercise_or_404(DONE)
    assert workflow.form_state(exercise) == "Closed" and workflow.closed_on_its_date(exercise)
    assert "so it stays closed, even if its end moves later." in workflow.form_note(exercise)

    def save(end: datetime) -> None:
        built = tuple(
            replace(st, when=replace(st.when, end=end)) if st.form and st.when else st
            for st in stages.plan_of(DONE).stages
        )
        session = db.new_session()
        try:
            process_store.save(session, DONE, built, process_store.revision(DONE), None)
            session.commit()
        finally:
            session.close()

    save(_now(DONE) + timedelta(days=3))
    exercise = exercise_or_404(DONE)
    assert workflow.form_state(exercise) == "Closed"
    assert "results in, so it stays closed" in workflow.form_note(exercise).replace("&#39;", "'")
    assert _events("exercise.form_closed") == 1
    assert client.get(f"{LOBBY}/{DONE}").status_code == 200
    save(_now(DONE) + timedelta(days=5))  # closed already: nothing more to record
    assert _events("exercise.form_closed") == 1


def test_a_new_timezone_does_not_reopen_the_form_either(monkeypatch: pytest.MonkeyPatch) -> None:
    """The end is a wall clock's, so a timezone further west would open the
    form again (the cold read, segment AD3)."""
    noon = _now(DONE)
    west = "America/New_York"

    def wall(zone: str, *, sample: bool = False) -> datetime:
        return noon - timedelta(hours=12) if zone == west else noon

    monkeypatch.setattr(process_store.clock, "wall", wall)
    _end(DONE, noon - timedelta(hours=2))
    session = db.new_session()
    try:
        exercise = session.scalars(select(Exercise).where(Exercise.public_id == DONE)).one()
        row = session.scalars(
            select(StageRow).where(StageRow.exercise_id == exercise.id, StageRow.kind == "form")
        ).one()
        row.form_state, row.form_closed_at = "open", None
        process_store.keep_form_closed(session, exercise, None, None)
        assert row.form_state == "open"  # its end has passed there too: closed by its date
        process_store.keep_form_closed(session, exercise, west, None)
        assert row.form_state == "closed" and row.form_closed_at is not None
        session.commit()
    finally:
        session.close()
    assert _events("exercise.form_closed") == 1
