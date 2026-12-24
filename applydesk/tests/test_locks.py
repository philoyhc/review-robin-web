"""A stage's status and what it locks (segment AD1K rung 2, ruling 35):
the model alone, no page reads it yet."""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime

import pytest

from applydesk import locks, sample_data, stages, timeline, workflow
from applydesk.tests import _rr
from applydesk.tests._timeline import patch_sample_timeline

RA = "wa9juxbc2t"  # stages 1–3 done, stage 4 under way (segment AD2Z: each outcome its own stage)
DRAFT = "c4xh2ndv6s"  # nothing published, a gate with no evaluators
BLANK = "n5wg8tjr3e"


def _e(public_id: str) -> sample_data.Exercise:
    e = sample_data.exercise(public_id)
    assert e is not None
    return e


def _stage(public_id: str, n: int) -> stages.Stage:
    return stages.plan_of(public_id).stages[n - 1]


def test_a_stage_completes_when_its_end_has_passed_and_its_items_are_done() -> None:
    e = _e(RA)
    assert [locks.stage_status(e, st) for st in stages.plan_of(RA).stages] == [
        "Completed",  # its form closed, its end passed
        "Completed",  # both gates' results in
        "Completed",  # Shortlisting released
        "Published",  # Interviews: its end, 4 Dec, still ahead
        "Published",  # Selection, on 4 Dec
    ]
    assert locks.exercise_status(e) == "Published"


def test_an_item_open_after_the_end_leaves_the_stage_overdue() -> None:
    e, st, selection = _e(RA), _stage(RA, 4), _stage(RA, 5)
    later = datetime(2026, 12, 5, 9)
    assert locks.stage_status(e, st, later) == "Overdue"
    assert locks.outstanding(e, st) == ("Interviews's results are not in",)
    assert locks.stage_status(e, selection, later) == "Overdue"
    assert locks.outstanding(e, selection) == ("Selection is not released",)


def test_an_extension_keeps_the_stage_open() -> None:
    """Author, 2026-11-18: moving the end later is how a stage is kept
    from completing or reopened."""
    e, st = _e(RA), _stage(RA, 4)
    assert st.when is not None
    extended = replace(st, when=stages.span(st.when.start, stages.day(2026, 12, 18)))
    assert locks.stage_status(e, extended, datetime(2026, 12, 5, 9)) == "Published"
    assert locks.end_lock(e, extended) == locks.OPEN  # the end stays editable


def test_a_draft_stage_is_draft_whatever_its_dates() -> None:
    e = _e(DRAFT)
    assert {locks.stage_status(e, st) for st in stages.plan_of(DRAFT).stages} == {"Draft"}
    assert locks.exercise_status(e) == "Draft"


def test_publishing_names_what_the_stage_lacks() -> None:
    """AD-20: Process's Outline problems block the stage, not only Home's."""
    e = _e(DRAFT)
    first, second = stages.plan_of(DRAFT).stages
    assert locks.publish_problems(e, first) == ("Stage 1 has no start and end.",)
    assert locks.publish_problems(e, second) == (
        "Selection has no start and end.",
        "Stage 1 is not published yet.",
        "Gate 1 · Selection has no evaluators.",
    )
    blank = _e(BLANK)
    assert locks.publish_problems(blank, _stage(BLANK, 1)) == (
        "Stage 1 has no start and end.",
        # Neither the code (the ID stands in) nor the description holds it
        # back (author, 2026-11-29).
        "The application form has no questions.",
    )
    assert locks.publish_problems(_e(RA), _stage(RA, 4)) == ()


def test_a_published_stage_locks_what_it_holds_and_says_why() -> None:
    e = _e(RA)
    review, interviews, selection = _stage(RA, 2), _stage(RA, 4), _stage(RA, 5)
    assert locks.stage_lock(e, interviews).fixed
    assert "Interviews is published" in locks.stage_lock(e, interviews).reason
    assert locks.form_lock(e).fixed  # AD-03
    g1, o2 = review.columns[0], selection.columns[0]
    assert isinstance(g1, stages.Gate) and isinstance(o2, stages.Outcome)
    # An opened gate says the stronger reason, which a revert does not lift.
    assert locks.item_lock(e, g1).reason.startswith("Its Review Robin session has opened")
    assert locks.item_lock(e, o2).fixed  # AD-01
    assert locks.cells_lock(e, g1).fixed  # AD-04
    g3 = interviews.columns[0]
    assert isinstance(g3, stages.Gate) and not locks.cells_lock(e, g3).fixed  # not sent yet
    assert locks.blind_lock(e).fixed  # AD-05


def test_a_draft_locks_nothing() -> None:
    e = _e(DRAFT)
    st = _stage(DRAFT, 2)
    g = st.columns[0]
    assert isinstance(g, stages.Gate)
    for lock in (
        locks.stage_lock(e, st),
        locks.form_lock(e),
        locks.item_lock(e, g),
        locks.blind_lock(e),
    ):
        assert lock == locks.OPEN


def test_an_opened_gate_keeps_blind_review_fixed_in_a_draft() -> None:
    """AP9: a stage reverted to draft freed it, and turning it off after a
    blind send showed the evaluators the names."""
    e = _e(DRAFT)
    gate = _stage(DRAFT, 2).columns[0]
    for state in ("set_up", "sent"):
        _rr.put(DRAFT, gate.key, state)
        assert not locks.blind_lock(e).fixed, state
    for state in ("opened", "closed", "detached", "results_in"):
        _rr.put(DRAFT, gate.key, state)
        assert locks.blind_lock(e).opened, state


def test_a_revert_says_what_stays() -> None:
    e = _e(RA)
    assert locks.revert_warnings(e, _stage(RA, 1)) == (
        "100 submitted applications stay submitted.",
    )
    assert locks.revert_warnings(e, _stage(RA, 2)) == (
        "Gate 1's Review Robin session has opened: it stays fixed.",
        "Gate 2's Review Robin session has opened: it stays fixed.",
    )
    assert locks.revert_warnings(e, _stage(RA, 4)) == ()


def test_publishing_reads_the_outline_s_checks(monkeypatch: pytest.MonkeyPatch) -> None:
    """Codex: a gate whose Total cannot hold, or a rule reading what is
    gone, blocks its stage as Process's Outline says."""
    e = _e(RA)
    model = stages._STAGES[RA]  # pyright: ignore[reportPrivateUsage]  -- a sample's shape
    interviews, selection = model[3], model[4]
    (g3,), (o2,) = interviews.columns, selection.columns
    assert isinstance(g3, stages.Gate) and isinstance(o2, stages.Outcome) and o2.rule
    bad_gate = replace(g3, total=stages.Total(0, 999))
    bad_rule = replace(o2.rule, when=(("out", "o9", "is", "Interview"),), then="Hired")
    broken = replace(interviews, columns=(bad_gate,))
    decides = replace(selection, columns=(replace(o2, rule=bad_rule),))
    patch_sample_timeline(monkeypatch, RA, (*model[:3], broken, decides))
    problems = locks.publish_problems(e, broken) + locks.publish_problems(e, decides)
    assert any(p.startswith("Gate 3 · Interviews: the Total's") for p in problems)
    assert "Selection's rule reads an outcome no longer in the process." in problems
    assert "Selection's rule decides \u201cHired\u201d, not among its values." in problems


def test_publishing_reads_each_source(monkeypatch: pytest.MonkeyPatch) -> None:
    """Codex: a source whose panel is gone gives no evaluators, whatever
    its Total, so the stage cannot be published."""
    e = _e(RA)
    model = stages._STAGES[RA]  # pyright: ignore[reportPrivateUsage]  -- a sample's shape
    interviews = model[3]
    (g3,) = interviews.columns
    assert isinstance(g3, stages.Gate)
    gone = replace(
        g3, sources=(stages.Source("panel", "missing-panel", 2, 2),), total=stages.Total(2, 2)
    )
    broken = replace(interviews, columns=(gone,))
    patch_sample_timeline(monkeypatch, RA, (*model[:3], broken, model[4]))
    assert locks.publish_problems(e, broken) == ("Gate 3 · Interviews: source 1's panel is gone.",)


def test_a_reversed_range_is_no_dates(monkeypatch: pytest.MonkeyPatch) -> None:
    """Codex: an end before the start is refused at publishing, never
    completes a stage, and the timeline shows no dates for it."""
    e = _e(RA)
    model = stages._STAGES[RA]  # pyright: ignore[reportPrivateUsage]  -- a sample's shape
    interviews = model[3]
    assert interviews.when is not None
    back = replace(interviews, when=stages.StageDates(interviews.when.end, interviews.when.start))
    patch_sample_timeline(monkeypatch, RA, (*model[:3], back, model[4]))
    assert "Interviews ends before it starts." in locks.publish_problems(e, back)
    assert locks.stage_status(e, back, datetime(2027, 1, 1)) == "Published"
    assert timeline.of(e).stages[3].when == "Dates not set"


def test_publishing_reads_how_a_rule_compares(monkeypatch: pytest.MonkeyPatch) -> None:
    """Codex: a result compared with what is not a number, or a combined
    result likewise, blocks the stage as Process's Outline says."""
    e = _e(RA)
    model = stages._STAGES[RA]  # pyright: ignore[reportPrivateUsage]  -- a sample's shape
    selection = model[4]
    (o2,) = selection.columns
    assert isinstance(o2, stages.Outcome) and o2.rule
    bad = replace(
        o2.rule,
        when=(("res", "g3.r1", "ge", "not-a-number"), ("comb", "", "ge", "x")),
    )
    broken = replace(selection, columns=(replace(o2, rule=bad),))
    patch_sample_timeline(monkeypatch, RA, (*model[:4], broken))
    problems = locks.publish_problems(e, broken)
    assert "Selection's rule compares with \u201cnot-a-number\u201d, not a number." in problems
    assert "Selection's rule compares with \u201cx\u201d, not a number." in problems


def test_an_item_s_dates_default_to_its_stage_s() -> None:
    """Author, 2026-11-18: an item with no dates of its own runs on its
    stage's; an outcome's are the stage's start to its due."""
    first, review, short = _stage(RA, 1), _stage(RA, 2), _stage(RA, 3)
    assert stages.window(first, None) == first.when
    g1, o1 = review.columns[0], short.columns[0]
    assert isinstance(g1, stages.Gate) and isinstance(o1, stages.Outcome)
    assert stages.window(review, g1) == g1.when
    w = stages.window(short, o1)
    assert short.when is not None and w is not None
    assert (w.start, w.end) == (short.when.start, o1.due_at)
    blank = replace(o1, due_at=None)
    assert stages.window(short, blank) == short.when


def test_items_fall_inside_their_stage(monkeypatch: pytest.MonkeyPatch) -> None:
    """Author, 2026-11-18: each item's dates sit inside its stage's, and
    an outcome is due no sooner than the gates it reads close."""
    e = _e(RA)
    model = stages._STAGES[RA]  # pyright: ignore[reportPrivateUsage]  -- a sample's shape
    interviews, selection = model[3], model[4]
    (g3,), (o2,) = interviews.columns, selection.columns
    assert isinstance(g3, stages.Gate) and isinstance(o2, stages.Outcome)
    late = replace(g3, when=stages.span(stages.day(2026, 11, 9), stages.day(2026, 12, 9)))
    broken = replace(interviews, columns=(late,))
    patch_sample_timeline(monkeypatch, RA, (*model[:3], broken, selection))
    assert locks.publish_problems(e, broken) == (
        "Gate 3 · Interviews runs outside the dates of Interviews.",
    )
    backwards = replace(
        g3, when=stages.StageDates(stages.day(2026, 12, 1), stages.day(2026, 11, 10))
    )
    broken = replace(interviews, columns=(backwards,))
    after = replace(selection, columns=(replace(o2, due_at=stages.day(2026, 12, 10)),))
    patch_sample_timeline(monkeypatch, RA, (*model[:3], broken, after))
    assert locks.publish_problems(e, broken) == ("Gate 3 · Interviews ends before it starts.",)
    assert locks.publish_problems(e, after) == ("Selection is due outside the dates of Selection.",)


def test_an_outcome_reads_its_gates_wherever_they_sit(monkeypatch: pytest.MonkeyPatch) -> None:
    """Codex: a gate in an earlier stage, read by an outcome in the next,
    still closes before the outcome is due."""
    e = _e(RA)
    model = stages._STAGES[RA]  # pyright: ignore[reportPrivateUsage]  -- a sample's shape
    interviews, selection = model[3], model[4]
    (g3,), (o2,) = interviews.columns, selection.columns
    assert isinstance(g3, stages.Gate) and isinstance(o2, stages.Outcome)
    late = replace(
        interviews,
        columns=(replace(g3, when=stages.span(stages.day(2026, 11, 9), stages.day(2026, 12, 2))),),
    )
    on = stages.span(stages.day(2026, 11, 20), stages.day(2026, 11, 20))
    early = replace(selection, when=on, columns=(replace(o2, due_at=stages.day(2026, 11, 20, 17)),))
    patch_sample_timeline(monkeypatch, RA, (*model[:3], late, early))
    assert "Selection is due before Interviews closes." in locks.publish_problems(e, early)


@pytest.mark.parametrize("public_id", [RA, "k7mfr3pq8z"])
def test_every_published_sample_stage_passes_its_own_checks(public_id: str) -> None:
    """Codex: a sample stage shown as published must be publishable."""
    e = _e(public_id)
    for st in stages.plan_of(public_id).stages:
        if st.status == "Published":
            assert locks.publish_problems(e, st) == (), st.label


def test_a_release_waits_on_its_owed_emails() -> None:
    """AD-21: Released stays off while an email it sends is owed; a
    release already made may be withdrawn."""
    e, short, selection = _e(RA), _stage(RA, 3), _stage(RA, 5)
    (o1,), (o2,) = short.columns, selection.columns
    assert isinstance(o1, stages.Outcome) and isinstance(o2, stages.Outcome)
    assert locks.release_lock(e, o1) == locks.OPEN  # released already
    lock = locks.release_lock(e, o2)
    assert lock.fixed
    assert lock.reason == (
        "Write its emails on Emails first: Selection: Outcome · Applicants;"
        " Selection: Outcome · Evaluators"
    )


def test_a_released_outcome_carries_its_owed_emails(monkeypatch: pytest.MonkeyPatch) -> None:
    """Codex: withdrawn on the page and released again, an outcome waits
    on its owed emails as any other."""
    e, short = _e(RA), _stage(RA, 3)
    (o1,) = short.columns
    assert isinstance(o1, stages.Outcome)
    assert locks.release_lock(e, o1).owed == ""  # its emails are written
    monkeypatch.setitem(workflow._WRITTEN, RA, frozenset())  # pyright: ignore[reportPrivateUsage]  -- a sample's shape
    lock = locks.release_lock(e, o1)
    assert not lock.fixed and lock.owed.startswith("Write its emails on Emails first:")


def test_a_published_create_dossiers_stage_is_completed() -> None:
    """Codex on #4311: Create dossiers is undated setup (segment AD2Z), so
    once published it is Completed, never left Published for want of an
    end, and its exercise can complete."""
    e = _e(RA)
    setup = stages.Stage(1, "People", None, status="Published", candidates=True)
    assert locks.stage_status(e, setup) == "Completed"
    assert locks.stage_status(e, replace(setup, status="Draft")) == "Draft"
