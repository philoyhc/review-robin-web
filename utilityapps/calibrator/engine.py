"""The calibration engine (segment U6; the rules of record are
`utilityapps/docs/calibration_reference.py.txt`, adopted 2026-12-06).

A pure module: no web, file or database code, so the larger application
can take it over unchanged. It ports the reference's ``targets`` and
``weighted`` and computes what they compute; the port is faster (positions
by bisection over the sorted eligible overalls, one target per distinct
overall) and typed.

Terms (brief §5.2): a mark column's *share* is its weight over the sum of
the weights; a student's *overall* is the sum of share × mark, rounded to
one decimal half away from zero, a blank counting as zero; a student is
*eligible* when their overall is at or above the cutoff; a mark above the
upper bound is *kept*; a blank stays blank and a zero stays zero; an
*active* mark (above zero, not kept) is the only kind that moves.
"""

from __future__ import annotations

import itertools
import math
import statistics
from bisect import bisect_left, bisect_right
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from statistics import NormalDist

_ND = NormalDist()

Mark = int | None


@dataclass(frozen=True)
class Settings:
    """The six targets (brief §5.1). ``smoothing`` runs 0 (a straight-line
    adjustment) to 1 (a bell curve)."""

    mean: float = 75.0
    sd: float = 8.0
    lower: float = 50.0
    upper: float = 95.0
    cutoff: float = 50.0
    smoothing: float = 0.5

    def problems(self) -> dict[str, str]:
        """Each invalid setting's message, by field name (empty when valid)."""
        out: dict[str, str] = {}
        for name in ("mean", "lower", "upper", "cutoff"):
            if not 0 <= getattr(self, name) <= 100:
                out[name] = "Between 0 and 100."
        if self.sd <= 0:
            out["sd"] = "Above zero."
        if not 0 <= self.smoothing <= 1:
            out["smoothing"] = "Between 0 and 1."
        if self.lower >= self.upper and "lower" not in out and "upper" not in out:
            out["lower"] = "Below the upper bound."
        return out


@dataclass(frozen=True)
class CohortInfo:
    """The eligible students' count, mean and sample SD of overall, and the
    scale factor (max(1, target SD / SD))."""

    eligible: int
    mean: float | None
    sd: float | None
    scale: float


@dataclass(frozen=True)
class Calibration:
    overall: list[float]
    targets: list[float | None]
    suggested: list[list[Mark]]
    #: Target overall minus achieved overall, in overall points (0 below
    #: the cutoff).
    residual: list[float]
    info: CohortInfo
    #: The smallest weight share: a residual this size or more is flagged.
    min_share: float

    def flagged(self, index: int) -> bool:
        return abs(self.residual[index]) >= self.min_share - 1e-9


def xround(x: float, n: int = 0) -> float:
    """Excel's ROUND: half away from zero."""
    q = 10**n
    return math.floor(abs(x) * q + 0.5) / q * (1 if x >= 0 else -1)


def _clamp(v: float, lo: float, hi: float) -> float:
    return lo if v < lo else hi if v > hi else v


def shares(weights: Sequence[float]) -> list[float]:
    total = sum(weights)
    return [w / total for w in weights]


def overalls(marks: Sequence[Sequence[Mark]], weights: Sequence[float]) -> list[float]:
    w = shares(weights)
    return [xround(sum(a * (m or 0) for a, m in zip(w, row, strict=True)), 1) for row in marks]


def targets(overall: Sequence[float], s: Settings) -> tuple[list[float | None], CohortInfo]:
    """Each student's target overall (None below the cutoff), brief §5.3."""
    elig = sorted(o for o in overall if o >= s.cutoff)
    n = len(elig)
    if n == 0:
        return [None] * len(overall), CohortInfo(0, None, None, 1.0)
    mu = statistics.fmean(elig)
    sd = statistics.stdev(elig) if n > 1 else 0.0
    scale = max(1.0, s.sd / sd) if sd else 1.0
    shift = s.mean - scale * mu
    lam = s.smoothing
    spread_to = max(s.sd, sd)

    z_of: dict[float, float] = {}

    def z(o: float) -> float:
        if o not in z_of:
            below = bisect_left(elig, o)
            equal = bisect_right(elig, o) - below
            z_of[o] = _ND.inv_cdf((below + equal / 2) / n)
        return z_of[o]

    nscore = 1.0
    if n >= 2:
        sz = statistics.stdev([z(e) for e in elig])
        nscore = 1 / sz if sz else 1.0

    def blend(o: float) -> float:
        return (1 - lam) * (shift + scale * o) + lam * (s.mean + spread_to * nscore * z(o))

    spread = 1.0
    if lam != 0 and n >= 2:
        sb = statistics.stdev([blend(e) for e in elig])
        spread = spread_to / sb if sb else 1.0
    out: list[float | None] = []
    for o in overall:
        if o < s.cutoff:
            out.append(None)
        elif lam == 0:
            out.append(shift + scale * o)
        else:
            out.append(s.mean + (blend(o) - s.mean) * spread)
    return out, CohortInfo(n, mu, sd, scale)


_SPAN = 400.0
#: How far below the exact shift the reference's bisection lands: its last
#: accepted midpoint, never the exact value (the reference's `weighted`).
_BELOW = 1e-12


def _shift(
    raw: Sequence[int],
    active: Sequence[bool],
    wa: Sequence[float],
    target: float,
    lo: float,
    hi: float,
    tot: Callable[[float], float],
) -> float:
    """The common shift: the largest c in [-400, 400] with tot(c) ≤ target,
    as the reference's 60-step bisection finds it, computed exactly. tot is
    piecewise linear and non-decreasing, its corners where a mark meets a
    bound, so the answer lies on the segment after the last corner at or
    under the target."""
    corners = sorted(
        {-_SPAN, _SPAN}
        | {
            c
            for x, a in zip(raw, active, strict=True)
            if a
            for c in (lo - x, hi - x)
            if -_SPAN < c < _SPAN
        }
    )
    values = [tot(c) for c in corners]
    if values[-1] <= target:
        return _SPAN - _BELOW
    j = max(i for i, v in enumerate(values) if v <= target) if values[0] <= target else 0
    if values[0] > target:
        return -_SPAN
    c0, c1, v0, v1 = corners[j], corners[j + 1], values[j], values[j + 1]
    exact = c0 + (target - v0) * (c1 - c0) / (v1 - v0)
    return exact - _BELOW


def _suggest(
    row: Sequence[Mark], w: Sequence[float], t: float, lo: float, hi: float
) -> tuple[list[Mark], float]:
    """One eligible student's whole marks for target overall ``t`` (brief
    §5.4): one common shift, then the last fraction on the freely moving
    deliverables whose shares come nearest the gap."""
    k = len(w)
    raw = [m or 0 for m in row]
    kept = [x > hi for x in raw]
    active = [x > 0 and not f for x, f in zip(raw, kept, strict=True)]
    fixed = sum(a * x for a, x, f in zip(w, raw, kept, strict=True) if f)
    wa = [a if act else 0.0 for a, act in zip(w, active, strict=True)]
    target = _clamp(t - fixed, sum(wa) * lo, sum(wa) * hi)

    def val(c: float) -> list[float]:
        return [_clamp(x + c, lo, hi) if a else 0.0 for x, a in zip(raw, active, strict=True)]

    def tot(c: float) -> float:
        return sum(a * v for a, v in zip(wa, val(c), strict=True))

    a_ = _shift(raw, active, wa, target, lo, hi, tot)
    base = [math.floor(v + 1e-9) if act else 0 for v, act in zip(val(a_), active, strict=True)]
    gap = target - sum(a * b for a, b in zip(wa, base, strict=True))
    cand = [i for i in range(k) if active[i] and base[i] < hi and lo <= raw[i] + a_ < hi]
    up = target >= sum(a * x for a, x in zip(wa, raw, strict=True))
    best_key: tuple[float, float, tuple[int, ...]] | None = None
    best: tuple[int, ...] = ()
    for size in range(len(cand) + 1):
        for sub in itertools.combinations(cand, size):
            total = sum(wa[i] for i in sub)
            order = sub if up else tuple(-i for i in reversed(sub))
            key = (round(abs(gap - total), 9), -round(total, 9), order)
            if best_key is None or key < best_key:
                best_key, best = key, sub
    out: list[Mark] = []
    for i in range(k):
        if row[i] is None:
            out.append(None)
        elif raw[i] == 0 or raw[i] > hi:
            out.append(raw[i])
        else:
            out.append(base[i] + (1 if i in best else 0))
    achieved = sum(a * (m or 0) for a, m in zip(w, out, strict=True))
    return out, t - achieved


def calibrate(
    marks: Sequence[Sequence[Mark]], weights: Sequence[float], s: Settings
) -> Calibration:
    """The whole cohort, calibrated. Raises ValueError on invalid settings
    or a row whose length is not the weights'."""
    if s.problems():
        raise ValueError(f"invalid settings: {s.problems()}")
    if not weights or any(w <= 0 for w in weights):
        raise ValueError("every weight must be above zero")
    if any(len(row) != len(weights) for row in marks):
        raise ValueError("every row needs one mark per weight")
    w = shares(weights)
    overall = overalls(marks, weights)
    goal, info = targets(overall, s)
    memo: dict[tuple[tuple[Mark, ...], float], tuple[list[Mark], float]] = {}
    suggested: list[list[Mark]] = []
    residual: list[float] = []
    for row, t in zip(marks, goal, strict=True):
        if t is None:
            suggested.append(list(row))
            residual.append(0.0)
            continue
        key = (tuple(row), t)
        if key not in memo:
            memo[key] = _suggest(row, w, t, s.lower, s.upper)
        sug, res = memo[key]
        suggested.append(list(sug))
        residual.append(res)
    return Calibration(overall, goal, suggested, residual, info, min(w))
