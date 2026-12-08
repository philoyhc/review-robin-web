"""A real gate's results derived from Review Robin's answers (segment AD6
rung 5; ruling 21): each derivation, its *at least*, and ruling 30's 0s."""

from __future__ import annotations

import pytest

from applydesk.results_in import JOINED, Derived, derive


@pytest.mark.parametrize(
    ("how", "values", "expected"),
    [
        ("mean", ["4", "5", "3"], Derived(4.0, "4.0 from 3 of 3")),
        ("median", ["1", "9", "4", "5"], Derived(4.5, "4.5 from 4 of 4")),
        ("min", ["4", "2.5", "3"], Derived(2.5, "")),
        ("max", ["4", "2.5", "3"], Derived(4.0, "")),
        ("sum", ["1.25", "2.5"], Derived(3.75, "")),
        ("count", ["a", "", "b"], Derived(2.0, "")),
        ("mode", ["No", "Yes", "Yes", "No"], Derived(None, "No")),  # a tie: first answered
        ("join", ["Strong", " Clear "], Derived(None, f"Strong{JOINED}Clear")),
    ],
)
def test_each_derivation(how: str, values: list[str], expected: Derived) -> None:
    assert derive(how, values) == expected


def test_a_share_counts_the_chosen_option_whatever_its_case() -> None:
    got = derive(
        "share", ["Major concerns", "none", "major concerns", "None"], value="Major concerns"
    )
    assert got == Derived(50.0, "")


def test_fewer_answers_than_at_least_leave_it_blank() -> None:
    assert derive("mean", ["4"], at_least=2) is None
    assert derive("mean", [], at_least=1) is None
    assert derive("mean", ["4", " "], at_least=2) is None  # a blank is no answer
    assert derive("mean", ["4", "5"], at_least=2) == Derived(4.5, "4.5 from 2 of 2")


def test_ignoring_zero_leaves_out_no_view() -> None:
    assert derive("mean", ["0", "4", "5"], ignore_zero=True) == Derived(4.5, "4.5 from 2 of 3")
    assert derive("mean", ["0", "0"], ignore_zero=True) == Derived(None, "No view from 2")


def test_a_number_that_does_not_read_is_left_out() -> None:
    assert derive("mean", ["4", "n/a", "nan", "inf"]) == Derived(4.0, "4.0 from 1 of 1")
    assert derive("max", ["n/a"]) is None


def test_a_mean_s_note_counts_against_the_evaluators_paired() -> None:
    """Codex on #4446: "from 2 of 3" when three were paired and two
    scored; never fewer than answered."""
    assert derive("mean", ["4", "5"], of=3) == Derived(4.5, "4.5 from 2 of 3")
    assert derive("mean", ["4", "5"], of=1) == Derived(4.5, "4.5 from 2 of 2")


def test_a_mean_s_note_says_who_a_branch_never_asked() -> None:
    """Codex on #4446: two scores and one evaluator a branch never asked
    read "4.5 from 2 of 3 · 1 not asked"."""
    got = derive("mean", ["4", "5"], of=3, not_asked=1)
    assert got == Derived(4.5, "4.5 from 2 of 3 · 1 not asked")
    assert derive("mean", ["4", "5"], not_asked=1) == Derived(4.5, "4.5 from 2 of 3 · 1 not asked")


def test_a_sum_keeps_its_places() -> None:
    """Codex on #4446: never rounded to two places, and exact in decimal."""
    assert derive("sum", ["0.001", "0.002"]) == Derived(0.003, "")
    assert derive("sum", ["0.1", "0.2"]) == Derived(0.3, "")


def test_a_numeric_headline_is_never_blank() -> None:
    """Codex on #4446: the grid shows r1's text under its chip, so a Sum,
    Count or Share headline carries its number as text."""
    from applydesk.results_in import (
        _headline,  # pyright: ignore[reportPrivateUsage]  -- the rule under test
    )

    assert _headline(Derived(12.0, ""), "sum") == "12"
    assert _headline(Derived(66.67, ""), "share") == "66.67%"
    assert _headline(Derived(4.5, "4.5 from 2 of 3"), "mean") == "4.5 from 2 of 3"
    assert _headline(Derived(None, "Yes"), "mode") == "Yes"


def test_a_text_headline_is_what_a_rule_reads() -> None:
    """Codex on #4446: a Most common headline has no number; a rule reads
    its value as r1, as the page's script reads data-result."""
    from applydesk import rules, stages

    cell = stages.Cell("Entered", "Yes", None, head="Yes")
    assert rules._results(cell) == {"r1": "Yes"}  # pyright: ignore[reportPrivateUsage]  -- the adapter under test
    assert rules._results(stages.Cell("Entered", "No view from 2")) == {}  # pyright: ignore[reportPrivateUsage]  -- a note is no value


def test_at_least_counts_the_scores_taken_once_0s_are_left_out() -> None:
    """The cumulative read: [0, 4] with *ignore 0* is one score taken, so a
    mean of 2 or more is blank; all 0s still read *No view*."""
    assert derive("mean", ["0", "4"], at_least=2, ignore_zero=True) is None
    assert derive("mean", ["0", "0"], at_least=2, ignore_zero=True) == Derived(
        None, "No view from 2"
    )
