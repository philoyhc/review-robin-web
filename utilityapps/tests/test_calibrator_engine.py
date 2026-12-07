"""The calibration engine (segment U6 rung 2) against the rules of record:
`utilityapps/docs/calibration_reference.py.txt`, run here as the oracle,
unchanged. Synthetic data only. Agreement with a recalculation in Excel
itself is not claimed: the reference re-implements engine 4.1.2 from its
formulas, and no Excel results have been supplied yet."""

from __future__ import annotations

import random
import statistics
import time
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import pytest

from utilityapps.calibrator.engine import Settings, calibrate, overalls, targets

ROOT = Path(__file__).resolve().parents[2]
REFERENCE = ROOT / "utilityapps" / "docs" / "calibration_reference.py.txt"


@pytest.fixture(scope="module")
def ref() -> dict[str, Any]:
    namespace: dict[str, Any] = {"__name__": "calibration_reference"}
    exec(compile(REFERENCE.read_text(encoding="utf-8"), str(REFERENCE), "exec"), namespace)
    return namespace


def _p(s: Settings) -> dict[str, float]:
    return dict(M=s.mean, S=s.sd, lo=s.lower, hi=s.upper, cut=s.cutoff, lam=s.smoothing * 100)


def test_the_reference_passes_its_own_checks(ref: dict[str, Any]) -> None:
    ref["self_check"]()


def test_the_worked_example(ref: dict[str, Any]) -> None:
    """The methodology document's four students, weights 5, 10, 15."""
    rows = ref["cohort"](90, 3, 7)
    rows[0:4] = [[88, 72, 65], [60, 78, 70], [93, 90, 68], [52, 55, 74]]
    out = calibrate(rows, [5, 10, 15], Settings(75, 8, 50, 95, 50, 0.5))
    assert out.suggested[:4] == [[92, 77, 69], [65, 82, 74], [95, 95, 80], [54, 56, 76]]
    assert out.overall[:4] == [71.2, 71.0, 79.5, 64.0]
    assert [round(t or 0, 2) for t in out.targets[:4]] == [75.56, 75.24, 87.42, 65.66]
    assert round(out.info.scale, 2) == 1.44


@pytest.mark.parametrize("seed", range(60))
def test_the_port_agrees_with_the_reference(ref: dict[str, Any], seed: int) -> None:
    """Unequal weights, blanks, zeros, marks above the bound, a student
    below the cutoff, every smoothing: the same whole marks as the rules
    of record, and the same residuals."""
    rnd = random.Random(seed)
    k = rnd.choice([2, 3, 4, 5])
    weights = [rnd.choice([5, 10, 15, 20, 25, 40]) for _ in range(k)]
    rows: list[list[int | None]] = ref["cohort"](80, k, seed, mean=rnd.choice([55, 71, 88]))
    rows[0][0] = 0
    rows[1][k - 1] = None
    rows[2] = [30] * k
    rows[3][0] = 97
    s = Settings(
        mean=rnd.choice([70, 75, 78]),
        sd=rnd.choice([6, 8, 10]),
        lower=50,
        upper=rnd.choice([90, 95]),
        cutoff=50,
        smoothing=rnd.choice([0, 0.25, 0.5, 1]),
    )
    ov, goal, res, info = ref["weighted"](rows, weights, _p(s))
    out = calibrate(rows, weights, s)
    assert out.overall == ov
    assert out.targets == pytest.approx(goal)
    assert out.suggested == [r[0] for r in res]
    assert out.residual == pytest.approx([r[1] for r in res])
    assert out.info.scale == pytest.approx(info["scale"])


def test_equal_weights_match_engine_4_1_2_bar_the_lower_bound_flaw(ref: dict[str, Any]) -> None:
    s = Settings(75, 7, 50, 90, 50, 0.5)
    differ = 0
    for seed in range(10):
        rows = ref["cohort"](90, 3, seed)
        old = [r[0] for r in ref["current"](rows, _p(s))[2]]
        new = calibrate(rows, [1, 1, 1], s).suggested
        differ += sum(1 for a, b in zip(old, new, strict=True) if a != b)
    assert differ <= 1


def test_blanks_zeros_and_kept_marks_are_protected() -> None:
    rows: list[list[int | None]] = [[None, 70, 0], [96, 60, 70], [60, 62, 64], [80, 82, 84]]
    out = calibrate(rows, [1, 1, 1], Settings(80, 8, 50, 95, 0, 0.5))
    assert out.suggested[0][0] is None and out.suggested[0][2] == 0
    assert out.suggested[1][0] == 96


def test_below_the_cutoff_is_left_alone() -> None:
    rows: list[list[int | None]] = [[40, 42, 44], [70, 72, 74], [80, 82, 84]]
    out = calibrate(rows, [1, 1, 1], Settings(75, 8, 50, 95, 50, 0.5))
    assert out.targets[0] is None and out.suggested[0] == [40, 42, 44]
    assert out.residual[0] == 0.0


def test_no_eligible_and_one_eligible() -> None:
    none = calibrate([[10, 20], [30, 20]], [1, 1], Settings(cutoff=50))
    assert none.info.eligible == 0 and none.suggested == [[10, 20], [30, 20]]
    one = calibrate([[10, 20], [60, 70]], [1, 1], Settings(mean=75, cutoff=50))
    assert one.info.eligible == 1 and one.info.scale == 1.0
    assert one.targets[1] == pytest.approx(75.0)  # a mean shift only


def test_all_eligible_overalls_equal() -> None:
    out = calibrate([[70, 70]] * 5, [1, 1], Settings(mean=75, smoothing=0.5))
    assert out.info.sd == 0.0
    assert {o for o in out.suggested[0] if o is not None} == {75}


def test_an_unreachable_target_stops_at_the_bounds_and_is_flagged() -> None:
    """0, 80, 80 with bounds 50 to 90: the active marks can reach 180 at
    most, a third of the way short of a high target."""
    low: list[int | None] = [60, 60, 60]
    high: list[int | None] = [85, 85, 85]
    rows: list[list[int | None]] = [[0, 80, 80], *[low] * 5, *[high] * 5]
    out = calibrate(rows, [1, 1, 1], Settings(90, 8, 50, 90, 0, 0))
    assert out.suggested[0][0] == 0
    assert max(m or 0 for m in out.suggested[0]) <= 90
    assert out.flagged(0)


@pytest.mark.parametrize("smoothing", [0.0, 0.5, 1.0])
def test_spread_never_shrinks_and_order_is_kept(ref: dict[str, Any], smoothing: float) -> None:
    rows = ref["cohort"](150, 3, 3)
    s = Settings(75, 4, 40, 100, 0, smoothing)
    ov = overalls(rows, [1, 2, 3])
    goal, info = targets(ov, s)
    sd_t = statistics.stdev(t for t in goal if t is not None)
    assert sd_t >= (info.sd or 0) - 1e-6
    pairs = sorted((o, t) for o, t in zip(ov, goal, strict=True) if t is not None)
    assert len(pairs) == len(ov)  # cutoff 0: every student has a target
    assert all(a[1] <= b[1] + 1e-9 for a, b in zip(pairs, pairs[1:]) if a[0] < b[0])
    mean_t = statistics.fmean(t for t in goal if t is not None)
    assert mean_t == pytest.approx(75, abs=1e-6 if smoothing == 0 else 0.15)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("mean", 101),
        ("sd", 0),
        ("sd", float("nan")),
        ("sd", float("inf")),
        ("lower", 96),
        ("cutoff", -1),
        ("cutoff", float("nan")),
        ("smoothing", 1.5),
    ],
)
def test_invalid_settings_are_named(field: str, value: float) -> None:
    s = Settings(**{field: value})  # pyright: ignore[reportArgumentType]  -- one field at a time
    assert s.problems()
    with pytest.raises(ValueError):
        calibrate([[70]], [1], s)


def test_a_recalculation_at_1200_rows_is_quick(ref: dict[str, Any]) -> None:
    """Brief §5.5 asks well under 50 ms at 1,200 rows; it is about 45 ms on
    an idle machine. A wall-clock bound fails on a loaded CI runner (159 ms
    under xdist on #4424), so the guard is relative: at least twice as fast
    as the reference, timed in the same process, best of three each."""
    rows = ref["cohort"](1200, 4, 11)
    weights = [10, 20, 30, 40]
    p = _p(Settings())
    ours = min(_timed(rows) for _ in range(3))
    theirs = min(_timed_ref(ref, rows, weights, p) for _ in range(3))
    assert ours * 2 < theirs, (ours, theirs)


def _timed_ref(
    ref: dict[str, Any], rows: list[list[int | None]], weights: list[int], p: dict[str, float]
) -> float:
    start = time.perf_counter()
    ref["weighted"](rows, weights, p)
    return time.perf_counter() - start


def _timed(rows: list[list[int | None]], weights: Sequence[float] | None = None) -> float:
    start = time.perf_counter()
    calibrate(rows, weights or [10, 20, 30, 40], Settings())
    return time.perf_counter() - start


@pytest.mark.parametrize("weight", [0, -1, float("nan"), float("inf")])
def test_a_weight_must_be_a_finite_number_above_zero(weight: float) -> None:
    with pytest.raises(ValueError, match="every weight"):
        calibrate([[70, 60]], [1, weight], Settings())


def test_an_empty_cohort() -> None:
    out = calibrate([], [1, 2], Settings())
    assert out.suggested == [] and out.info.eligible == 0


@pytest.mark.parametrize("seed", range(16))
def test_the_port_agrees_at_many_columns(ref: dict[str, Any], seed: int) -> None:
    """Up to the twelve-column cap, equal weights among them (where many
    subsets tie on their total), with the reference's planted rows."""
    rnd = random.Random(seed)
    k = rnd.choice([6, 8, 10, 12])
    weights = [10] * k if seed % 2 else [rnd.choice([1, 2.5, 5, 7.3, 10, 25]) for _ in range(k)]
    rows: list[list[int | None]] = ref["cohort"](40, k, seed, mean=rnd.choice([55, 71, 88]))
    rows[0][0] = 0
    rows[1][k - 1] = None
    rows[2] = [30] * k
    rows[3][0] = 97
    s = Settings(smoothing=rnd.choice([0, 0.5, 1]), upper=rnd.choice([90, 95]))
    _, _, res, _ = ref["weighted"](rows, weights, _p(s))
    assert calibrate(rows, weights, s).suggested == [r[0] for r in res]


def test_twelve_columns_cost_about_what_four_do(ref: dict[str, Any]) -> None:
    """The last-fraction step looks only at subsets near the gap, so twelve
    columns cost a few times four, not the 2**k the plain search costs
    (about 4 s at 1,200 rows before; about 80 ms now, 28 ms for four)."""
    four = ref["cohort"](1200, 4, 11)
    twelve = ref["cohort"](1200, 12, 11)
    t4 = min(_timed(four) for _ in range(3))
    t12 = min(_timed(twelve, [5, 10, 15, 20, 25, 40] * 2) for _ in range(3))
    assert t12 < 8 * t4, (t4, t12)
