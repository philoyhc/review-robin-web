"""Segment AD2V rung 6: what released outcomes open (ruling 79). To a
candidate, the current candidate view's items of what gates and outcomes
wrote; to a past evaluator (their gate's results in), the current
evaluator view, once an outcome released to evaluators comes after their
gate: their dossier opens to them again, read-only. Resolved in Process
order, so a *Reset* closes what came before."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from applydesk import db, evaluators, sample_data, visibility, visibility_grid
from applydesk.tests._host import host_with
from applydesk.tests.test_evaluator_access import BLIND, HERS, PRIYA, _as
from applydesk.tests.test_pages import _get_as_owner

pytestmark = pytest.mark.usefixtures("applydesk_db")

EX = "wa9juxbc2t"


def _save(exercise: str, items: dict[str, list[str]], modes: dict[str, str]) -> None:
    grid = visibility_grid.grid(exercise)
    session = db.new_session()
    try:
        visibility.save(
            session,
            exercise,
            visibility.revision(exercise),
            items,
            modes,
            {},
            None,
            allowed=lambda view, item: visibility_grid.offered(grid, view, item),
            ceilinged=visibility_grid.ceilinged(grid),
            outcome_views=frozenset(v.key for v in grid.views if v.outcome),
        )
        session.commit()
    finally:
        session.close()


def _outcome_after_a_gate(exercise: str) -> tuple[visibility_grid.View, visibility_grid.Item]:
    """An outcome's candidates view and a gate result written before it."""
    grid = visibility_grid.grid(exercise)
    outcome = next(v for v in grid.views if v.outcome and v.audience == visibility.CANDIDATES)
    item = next(
        it
        for g in grid.groups
        for it in g.items
        if 0 <= it.since < outcome.at and it.key.endswith((".r1", ".entry"))
    )
    return outcome, item


def test_a_candidate_reads_what_a_released_outcome_opens(monkeypatch: pytest.MonkeyPatch) -> None:
    outcome, item = _outcome_after_a_gate(EX)
    key = outcome.key.split(":")[0]
    monkeypatch.setattr(
        visibility_grid,
        "released_to",
        lambda exercise_id, audience: (
            ((key, outcome.at),) if audience == visibility.CANDIDATES else ()
        ),
    )
    client = TestClient(host_with(("applydesk",))[0])
    path = "/applydesk/me/exercises/wa9juxbc2t/applications/m3qx8vkt2n"
    assert "data-me-opened" not in _get_as_owner(client, path).text  # nothing opened yet
    _save(EX, {outcome.key: [item.key]}, {outcome.key: "add"})
    page = _get_as_owner(client, path).text
    assert "data-me-opened" in page and "From the evaluation" in page


def test_a_reset_closes_what_an_earlier_outcome_opened() -> None:
    views = visibility.Views(
        True,
        {"o1:candidates": frozenset({"g1.r1"}), "o2:candidates": frozenset()},
        {"o1:candidates": "add", "o2:candidates": "reset"},
        {},
    )
    assert visibility.current(views, ["o1"], visibility.CANDIDATES) == {"g1.r1"}
    assert visibility.current(views, ["o1", "o2"], visibility.CANDIDATES) == frozenset()


def test_an_item_moved_past_its_outcome_is_not_carried_on(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Codex on #4465: ``o1`` adds ``g1.r1`` and ``o2`` continues it; Process
    then moves ``g1`` between them. ``o1`` may no longer name it, so ``o2``
    carries nothing on, though the item now comes before ``o2``."""
    views = visibility.Views(
        True,
        {"o1:candidates": frozenset({"g1.r1"}), "o2:candidates": frozenset()},
        {"o1:candidates": "add", "o2:candidates": "continue"},
        {},
    )
    monkeypatch.setattr(visibility_grid, "_live", lambda exercise_id: {"g1.r1": 5})
    released = (("o1", 3), ("o2", 8))
    got = visibility_grid._resolved(views, EX, released, visibility.CANDIDATES)  # pyright: ignore[reportPrivateUsage]  -- the rule under test
    assert got == frozenset()
    # Before the move it was carried on.
    monkeypatch.setattr(visibility_grid, "_live", lambda exercise_id: {"g1.r1": 1})
    got = visibility_grid._resolved(views, EX, released, visibility.CANDIDATES)  # pyright: ignore[reportPrivateUsage]  -- the rule under test
    assert got == {"g1.r1"}


def test_a_past_evaluator_reads_their_dossier_again(monkeypatch: pytest.MonkeyPatch) -> None:
    grid = visibility_grid.grid(BLIND)
    gate = next(v for v in grid.views if not v.outcome)
    outcome = next(
        v
        for v in grid.views
        if v.outcome and v.audience == visibility.EVALUATORS and v.at > gate.at
    )
    question = next(it for it in grid.groups[0].items)
    key = outcome.key.split(":")[0]
    monkeypatch.setattr(evaluators, "gates_for", lambda e, i, d: ())
    monkeypatch.setattr(evaluators, "past_gates_for", lambda e, i, d: (gate.key,))
    monkeypatch.setattr(
        visibility_grid,
        "released_to",
        lambda exercise_id, audience: (
            ((key, outcome.at),) if audience == visibility.EVALUATORS else ()
        ),
    )
    client = _as(monkeypatch, PRIYA)
    url = f"/applydesk/me/exercises/{BLIND}/dossiers/{HERS}"
    _save(BLIND, {}, {})  # saved, but the outcome opens nothing: still closed
    assert client.get(url).status_code == 404
    _save(BLIND, {outcome.key: [question.key]}, {outcome.key: "add"})
    page = client.get(url)
    assert page.status_code == 200
    assert f"<dt>{question.label}</dt>" in page.text
    # A past evaluator of no gate before the outcome is not let in.
    monkeypatch.setattr(
        visibility_grid,
        "released_to",
        lambda exercise_id, audience: (
            ((key, gate.at - 1),) if audience == visibility.EVALUATORS else ()
        ),
    )
    assert client.get(url).status_code == 404
    assert sample_data.exercise(BLIND) is not None


PAST = "divya.petrova@example.edu"  # paired at the model's g1, its results in
PAST_DOSSIER = "p3bd7kq2wx"


def test_a_real_past_pairing_reopens_only_once_a_view_names_something(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The cumulative read: `past_gates_for` read for real, not patched."""
    from cordware.identity import Identity

    who = Identity(principal_id=f"o-{PAST}", email=PAST, name=PAST, tenant_id="t")
    found = sample_data.exercise(EX)
    assert found is not None
    assert evaluators.past_gates_for(found, who, PAST_DOSSIER) == ("g1",)
    grid = visibility_grid.grid(EX)
    g1 = next(v for v in grid.views if v.key == "g1")
    outcome = next(
        v for v in grid.views if v.outcome and v.audience == visibility.EVALUATORS and v.at > g1.at
    )
    key = outcome.key.split(":")[0]
    monkeypatch.setattr(
        visibility_grid,
        "released_to",
        lambda exercise_id, audience: (
            ((key, outcome.at),) if audience == visibility.EVALUATORS else ()
        ),
    )
    client = _as(monkeypatch, PAST)
    url = f"/applydesk/me/exercises/{EX}/dossiers/{PAST_DOSSIER}"
    assert client.get(url).status_code == 404  # views not saved: nothing reopens
    question = next(it for it in grid.groups[0].items)
    _save(EX, {outcome.key: [question.key]}, {outcome.key: "add"})
    page = client.get(url)
    assert page.status_code == 200 and f"<dt>{question.label}</dt>" in page.text


def test_the_release_line_names_its_audiences() -> None:
    """`released_to` reads the outcome's released line as Process writes it."""
    word = visibility_grid._RELEASE_WORD  # pyright: ignore[reportPrivateUsage]  -- the parse under test
    for line, candidates, evaluators_too in (
        ("6 Nov · to applicants and reviewers", True, True),
        ("6 Nov · to applicants", True, False),
        ("6 Nov · to reviewers", False, True),
        ("6 Nov", True, True),  # no audience named: both
    ):
        to = line.partition(" · ")[2].lower()
        assert (not to or word[visibility.CANDIDATES] in to) is candidates, line
        assert (not to or word[visibility.EVALUATORS] in to) is evaluators_too, line


def test_a_candidate_reads_only_what_is_named_reset_and_decided(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The cumulative read: an item no view names stays off the page; a
    later Reset closes what an earlier outcome opened; an outcome not
    decided for the candidate opens nothing to them."""
    from applydesk import stages

    grid = visibility_grid.grid(EX)
    outcomes = [v for v in grid.views if v.outcome and v.audience == visibility.CANDIDATES]
    first = outcomes[0]
    items = [
        it for g in grid.groups for it in g.items if 0 <= it.since < first.at and "." in it.key
    ]
    named, unnamed = items[0], items[1]
    key = first.key.split(":")[0]
    monkeypatch.setattr(
        visibility_grid,
        "released_to",
        lambda exercise_id, audience: (
            ((key, first.at),) if audience == visibility.CANDIDATES else ()
        ),
    )
    _save(EX, {first.key: [named.key]}, {first.key: "add"})
    views = visibility.of(EX)
    row = "m3qx8vkt2n"
    seen = visibility_grid.candidate_view(views, EX, row)
    assert named.key in seen and unnamed.key not in seen
    # Undecided at the outcome: nothing opens.
    plan = stages.plan_of(EX)
    undecided = next(
        r.dossier.key
        for r in plan.rows
        if r.application is not None
        and (c := r.cells.get(key)) is not None
        and c.value not in next(o for o in plan.columns if o.key == key).values  # pyright: ignore[reportAttributeAccessIssue]  -- an Outcome
    )
    assert visibility_grid.candidate_view(views, EX, undecided) == frozenset()


def test_the_browser_checks_views_open_every_surface() -> None:
    """`seed --samples --visibility`: the RA sample's views saved once, so
    Aisha reads what Shortlisting opens and Divya, a past evaluator at Peer
    review, is let back in."""
    from sqlalchemy import select

    from applydesk import seed
    from applydesk.models import Person
    from cordware.identity import Identity

    session = db.new_session()
    try:
        owner_id = session.scalars(select(Person.id).order_by(Person.id)).first()
        assert owner_id is not None
        assert seed.visibility_sample(session, owner_id)
        assert not seed.visibility_sample(session, owner_id)  # once
    finally:
        session.close()
    views = visibility.of(EX)
    assert views.saved
    from applydesk import form_store

    assert form_store.stored(EX) is not None  # its form kept: a ceiling may be set
    assert visibility_grid.candidate_view(views, EX, "m3qx8vkt2n") == {"g1.r1", "g1.entry"}
    assert [k for k, _ in visibility_grid.released_to(EX, visibility.EVALUATORS)] == ["o1"]
    found = sample_data.exercise(EX)
    assert found is not None
    who = Identity(principal_id="o-d", email="divya.petrova@example.edu", name="D", tenant_id="t")
    access = evaluators.access(found, who, "p3bd7kq2wx")
    assert access is not None and access.past == ("g1",)


def test_a_reopened_dossier_is_listed_on_the_lobby_and_the_exercise_page(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Codex on cordware#247: what `access` reopens to a past evaluator is
    listed too, on the User Lobby's count and the exercise page's card, so
    it is found without a kept link; nothing before a view names it."""
    from cordware.identity import Identity

    who = Identity(principal_id=f"o-{PAST}", email=PAST, name=PAST, tenant_id="t")
    found = sample_data.exercise(EX)
    assert found is not None
    grid = visibility_grid.grid(EX)
    g1 = next(v for v in grid.views if v.key == "g1")
    outcome = next(
        v for v in grid.views if v.outcome and v.audience == visibility.EVALUATORS and v.at > g1.at
    )
    key = outcome.key.split(":")[0]
    monkeypatch.setattr(
        visibility_grid,
        "released_to",
        lambda exercise_id, audience: (
            ((key, outcome.at),) if audience == visibility.EVALUATORS else ()
        ),
    )
    assert evaluators.reopened(found, who) == ()  # views not saved: nothing reopens
    assert EX not in evaluators.counts((found,), who)
    question = next(it for it in grid.groups[0].items)
    _save(EX, {outcome.key: [question.key]}, {outcome.key: "add"})
    listed = evaluators.reopened(found, who)
    assert [r.gate.key for r in listed] == ["g1"]
    assert PAST_DOSSIER in {d.public_id for r in listed for d in r.dossiers}
    count = evaluators.counts((found,), who)[EX]
    # Each reopened dossier once, and none reviewed now: the pill says so.
    assert count.n == len({d.public_id for r in listed for d in r.dossiers})
    assert count.now is False
    lobby = _as(monkeypatch, PAST).get("/applydesk/me").text
    assert "Dossiers reviewed" in lobby
    client = _as(monkeypatch, PAST)
    page = client.get(f"/applydesk/me/exercises/{EX}")
    assert page.status_code == 200
    card = page.text.split("data-me-review ")[1].split("</section>")[0]
    assert "Dossiers you reviewed" in card and "data-me-reopened" in card
    assert f"/dossiers/{PAST_DOSSIER}" in card


def test_a_past_gate_after_the_released_outcome_is_not_reopened(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The cold read: only a gate before the latest outcome released to
    evaluators is reopened, as `access` admits."""
    from cordware.identity import Identity

    who = Identity(principal_id=f"o-{PAST}", email=PAST, name=PAST, tenant_id="t")
    found = sample_data.exercise(EX)
    assert found is not None
    grid = visibility_grid.grid(EX)
    g1 = next(v for v in grid.views if v.key == "g1")
    outcome = next(
        v for v in grid.views if v.outcome and v.audience == visibility.EVALUATORS and v.at > g1.at
    )
    key = outcome.key.split(":")[0]
    question = next(it for it in grid.groups[0].items)
    _save(EX, {outcome.key: [question.key]}, {outcome.key: "add"})
    monkeypatch.setattr(
        visibility_grid,
        "released_to",
        lambda exercise_id, audience: (
            ((key, g1.at - 1),) if audience == visibility.EVALUATORS else ()
        ),
    )
    assert evaluators.reopened(found, who) == ()
    assert EX not in evaluators.counts((found,), who)
