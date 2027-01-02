"""The evaluator's card on `/me` is a table per gate (author, 2027-01-02):
name, email, each result released to evaluators since, and Dossier ID; a
blind exercise's rows are their IDs alone."""

from __future__ import annotations

import dataclasses
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from applydesk import db, evaluators, sample_data, seed, stages, visibility, visibility_grid
from applydesk.models import Exercise, Outcome, OutcomeRelease, Person
from applydesk.tests.test_evaluator_access import BLIND, PRIYA, _as, _exercise, _identity

pytestmark = pytest.mark.usefixtures("applydesk_db")

EX = "wa9juxbc2t"


def _found(*gates: str, n: int = 999) -> tuple[evaluators.Reviewing, ...]:
    plan = stages.plan_of(EX)
    rows = tuple(r.dossier for r in plan.rows if r.dossier.public_id)
    by_key = {c.key: c for c in plan.columns if isinstance(c, stages.Gate)}
    return tuple(evaluators.Reviewing(by_key[g], rows[:n]) for g in gates)


def _release(monkeypatch: pytest.MonkeyPatch, *keys: str) -> None:
    at = {c.key: n for n, c in enumerate(stages.plan_of(EX).columns)}

    def to(exercise_id: str, audience: str) -> tuple[tuple[str, int], ...]:
        return tuple((k, at[k]) for k in keys) if audience == visibility.EVALUATORS else ()

    monkeypatch.setattr(visibility_grid, "released_to", to)


def _ex() -> sample_data.Exercise:
    return _exercise(EX)


def test_rows_go_by_name_with_their_email_and_result(monkeypatch: pytest.MonkeyPatch) -> None:
    _release(monkeypatch, "o1")
    [t] = evaluators.tables(_ex(), _found("g1"), results=True)
    assert [o.key for o in t.outcomes] == ["o1"] and t.long
    names = [r.name.casefold() for r in t.rows]
    assert names == sorted(names)
    aisha = next(r for r in t.rows if r.public_id == "p3bd7kq2wx")
    assert aisha.email == "aisha.bello@example.edu"
    assert aisha.results == (evaluators.Shown("Re-appointment", True, 0),)
    assert {r.results[0].value for r in t.rows if not r.results[0].on} <= {"Not shortlisted", ""}


def test_only_a_result_released_to_evaluators_after_the_gate_shows(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _release(monkeypatch)
    [t] = evaluators.tables(_ex(), _found("g1"), results=True)
    assert t.outcomes == () and all(r.results == () for r in t.rows)
    _release(monkeypatch, "o1")  # before Gate 3
    [t] = evaluators.tables(_ex(), _found("g3"), results=True)
    assert t.outcomes == ()
    # A gate still in its window shows none, whatever is released.
    [t] = evaluators.tables(_ex(), _found("g1"))
    assert t.outcomes == ()


def test_an_undecided_dossier_reads_none_yet(monkeypatch: pytest.MonkeyPatch) -> None:
    _release(monkeypatch, "o1", "o2")
    [t] = evaluators.tables(_ex(), _found("g1"), results=True)
    assert [o.key for o in t.outcomes] == ["o1", "o2"]
    # Selection is *Pending* for all: never the word, which is the operators'.
    assert {r.results[1].value for r in t.rows} == {""}


def test_a_blind_exercise_holds_neither_name_nor_email() -> None:
    blind = dataclasses.replace(_ex(), blind=True)
    [t] = evaluators.tables(blind, _found("g1"))
    assert all(r.name == r.email == "" for r in t.rows)
    assert [r.public_id for r in t.rows] == sorted(r.public_id for r in t.rows)


def test_a_blind_exercise_s_page_has_no_email(monkeypatch: pytest.MonkeyPatch) -> None:
    page = _as(monkeypatch, PRIYA).get(f"/applydesk/me/exercises/{BLIND}").text
    card = page.split("data-me-review ")[1].split("</section>")[0]
    for r in evaluators.reviewing(_exercise(BLIND), _identity(PRIYA)):
        for d in r.dossiers:
            assert d.email not in card and d.name not in card
            assert f"/dossiers/{d.public_id}" in card
    assert ">Email<" not in card and ">Name<" not in card
    assert "Dossier ID" in card


DIVYA = "divya.petrova@example.edu"  # reviewed at Gate 1


def _seeded(audience: str = "", *, opens: bool = False, blind: bool = False) -> None:
    """The sample's own releases and views, which let Divya back in by
    Shortlisting; with ``audience``, Selection released to it too."""
    session = db.new_session()
    try:
        owner = session.scalars(select(Person.id).order_by(Person.id)).first()
        assert owner is not None and seed.visibility_sample(session, owner)
        found = session.scalars(select(Exercise).where(Exercise.public_id == EX)).one()
        found.blind = blind or found.blind
        o2 = session.scalars(
            select(Outcome).where(Outcome.exercise_id == found.id, Outcome.key == "o2")
        ).one()
        if audience:
            at = datetime(2026, 11, 16, tzinfo=UTC)  # the sample's day is 17 Nov
            later = at + timedelta(days=30) if opens else None
            session.add(
                OutcomeRelease(outcome_id=o2.id, audience=audience, released_at=at, opens_at=later)
            )
        session.commit()
    finally:
        session.close()


def _card(monkeypatch: pytest.MonkeyPatch) -> str:
    page = _as(monkeypatch, DIVYA).get(f"/applydesk/me/exercises/{EX}").text
    return page.split("data-me-review ")[1].split("</section>")[0]


@pytest.mark.parametrize(
    ("audience", "opens", "selection"),
    [
        ("", False, False),
        ("applicants", False, False),
        ("reviewers", True, False),
        ("reviewers", False, True),
    ],
)
def test_the_page_follows_the_releases_as_stored(
    monkeypatch: pytest.MonkeyPatch, audience: str, opens: bool, selection: bool
) -> None:
    """Released to applicants alone, or still to open, an outcome has no
    column and no filter."""
    _seeded(audience, opens=opens)
    card = _card(monkeypatch)
    assert card.count('data-rv-filter="0"') == 1 and "Re-appointment" in card
    assert ('data-rv-filter="1"' in card) is selection
    assert ("Selection" in card) is selection


def test_a_withdrawn_release_closes_the_dossiers_again(monkeypatch: pytest.MonkeyPatch) -> None:
    _seeded()
    assert "Re-appointment" in _card(monkeypatch)
    session = db.new_session()
    try:
        for row in session.scalars(
            select(OutcomeRelease).where(OutcomeRelease.audience == "reviewers")
        ):
            row.withdrawn_at = datetime(2026, 11, 17, tzinfo=UTC)
        session.commit()
    finally:
        session.close()
    page = _as(monkeypatch, DIVYA).get(f"/applydesk/me/exercises/{EX}")
    assert "data-me-review" not in page.text


def test_a_blind_exercise_reopened_shows_results_by_id_alone(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _seeded(blind=True)
    card = _card(monkeypatch)
    assert "p3bd7kq2wx" in card and "Re-appointment" in card
    assert "Aisha Bello" not in card and "aisha bello" not in card and "@" not in card


def test_ten_or_fewer_have_no_search() -> None:
    [ten] = evaluators.tables(_ex(), _found("g1", n=10))
    [eleven] = evaluators.tables(_ex(), _found("g1", n=11))
    assert not ten.long and eleven.long
