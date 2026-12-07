"""What the Calibrator's page shows, computed from what it sends (segment
U6; brief §5.6, §6.3, §6.4). Pure: the page holds the IDs, marks, weights,
settings and tweaks and sends them with every recalculation; nothing is
kept on the server (brief §7).

A *tweak* replaces one student's calibrated mark in one column with a
whole number 0-100, which may lie outside the bounds. A blank original
cannot be tweaked. Tweaks survive a change of settings; a tweak whose
engine suggestion has moved since it was made is marked for a second look.
"""

from __future__ import annotations

import statistics
from collections.abc import Sequence
from dataclasses import dataclass
from statistics import NormalDist
from typing import Any

from utilityapps.calibrator.engine import Calibration, Settings, calibrate, xround

#: Engine 4.1.2's threshold for a scale factor worth a second look (brief
#: §6.4); a named constant, as the author may raise it to 2.0.
SCALE_REVIEW = 1.5
#: The chart's bins: below 40, then fives, the last 95-100.
BINS: tuple[tuple[float, float, str], ...] = (
    (float("-inf"), 40, "<40"),
    *((float(lo), float(lo + 5), f"{lo}–{lo + 4}") for lo in range(40, 95, 5)),
    (95, float("inf"), "95–100"),
)
_ND = NormalDist()


@dataclass(frozen=True)
class Tweak:
    """A hand-set calibrated mark: the row, the mark column, the value and
    the engine's suggestion when it was made (for the second look)."""

    row: int
    column: int
    value: int
    seen: int | None


def _overall(row: Sequence[int | None], shares: Sequence[float]) -> float:
    return xround(sum(a * (m or 0) for a, m in zip(shares, row, strict=True)), 1)


def _mean(values: list[float]) -> float | None:
    return statistics.fmean(values) if values else None


def _sd(values: list[float]) -> float | None:
    return statistics.stdev(values) if len(values) > 1 else None


def _counts(values: list[float]) -> list[int]:
    return [sum(1 for v in values if lo <= v < hi) for lo, hi, _ in BINS]


def _target_curve(n: int, mean: float, spread: float) -> list[float]:
    """Brief §6.4: n × (Φ((hi − M) / s) − Φ((lo − M) / s)) per bin."""
    if n == 0 or spread <= 0:
        return [0.0] * len(BINS)

    def cdf(x: float) -> float:
        if x == float("inf"):
            return 1.0
        if x == float("-inf"):
            return 0.0
        return _ND.cdf((x - mean) / spread)

    return [n * (cdf(hi) - cdf(lo)) for lo, hi, _ in BINS]


def _status(c: Calibration) -> str:
    if c.info.eligible == 0:
        return "No eligible students"
    if c.info.eligible == 1:
        return "1 eligible: mean shift only"
    if not c.info.sd:
        return "All eligible scores equal"
    return "OK"


def _reversals(old: list[float], new: list[float], rows: list[int]) -> set[int]:
    """The tweaked rows whose tweaks reverse their order against another
    student's (brief §5.6: flagged, not blocked, the author's Q4). ``old``
    is the engine's overall before any tweak, so a reversal the engine
    itself made is never put down to a tweak."""
    flagged: set[int] = set()
    for i in rows:
        for j in range(len(old)):
            if j != i and (old[i] - old[j]) * (new[i] - new[j]) < 0:
                flagged.add(i)
                break
    return flagged


def applied(
    marks: Sequence[Sequence[int | None]], width: int, tweaks: Sequence[Tweak]
) -> dict[tuple[int, int], Tweak]:
    """The tweaks that take effect, by cell: in range, not on a blank
    original (a blank is never tweaked), the last one for a cell winning."""
    out: dict[tuple[int, int], Tweak] = {}
    for t in tweaks:
        if 0 <= t.row < len(marks) and 0 <= t.column < width and marks[t.row][t.column] is not None:
            out[(t.row, t.column)] = t
    return out


def compute(
    marks: Sequence[Sequence[int | None]],
    weights: Sequence[float],
    settings: Settings,
    tweaks: Sequence[Tweak] = (),
    headers: Sequence[str] | None = None,
) -> dict[str, Any]:
    """Everything the page draws, as JSON-ready values. ``headers`` name the
    mark columns in a tweak's note (the author's ruling, 2026-12-07)."""
    c = calibrate(marks, weights, settings)
    total = sum(weights)
    shares = [w / total for w in weights]
    final = [list(row) for row in c.suggested]
    tweaked = applied(marks, len(weights), tweaks)
    for (r, col), t in tweaked.items():
        final[r][col] = t.value
    new_overall = [_overall(row, shares) for row in final]
    eligible = [t is not None for t in c.targets]
    rows_with_tweaks = sorted({r for r, _ in tweaked})
    engine_overall = [_overall(row, shares) for row in c.suggested]
    reversed_rows = _reversals(engine_overall, new_overall, rows_with_tweaks)
    rows: list[dict[str, Any]] = []
    for i, row in enumerate(marks):
        notes: list[str] = []
        second: list[int] = []
        if not eligible[i]:
            notes.append("Below cutoff, not calibrated")
        else:
            if any(m is not None and m > settings.upper for m in row):
                notes.append("A mark above the upper bound, kept")
            if any(
                m is not None
                and m > 0
                and s is not None
                and s in (settings.lower, settings.upper)
                and m <= settings.upper
                for m, s in zip(row, c.suggested[i], strict=True)
            ):
                notes.append("Stopped at a bound")
            if c.flagged(i):
                notes.append(f"Residual {c.residual[i]:+.2f}")
        if any(m is None for m in row):
            notes.append("A blank, left blank")
        for col in range(len(weights)):
            t = tweaked.get((i, col))
            if t is None:
                continue
            engine = c.suggested[i][col]
            name = headers[col] if headers is not None else f"column {col + 1}"
            notes.append(f"Tweaked {name}; the engine's mark is {engine}")
            if t.seen is not None and t.seen != engine:
                second.append(col)
        if i in reversed_rows:
            notes.append("The tweak reverses a rank")
        rows.append(
            {
                "engine": c.suggested[i],
                "final": final[i],
                "overall": c.overall[i],
                "overall_new": new_overall[i],
                "change": xround(new_overall[i] - c.overall[i], 1),
                "eligible": eligible[i],
                "notes": notes,
                "second_look": second,
                "attention": bool(c.flagged(i) or second or i in reversed_rows),
            }
        )
    old_e = [o for o, e in zip(c.overall, eligible, strict=True) if e]
    new_e = [o for o, e in zip(new_overall, eligible, strict=True) if e]
    spread = max(settings.sd, c.info.sd or 0.0)
    flat = [(m, f) for r, fr in zip(marks, final, strict=True) for m, f in zip(r, fr, strict=True)]
    largest = max((abs(r["change"]) for r in rows), default=0.0)
    return {
        "rows": rows,
        "figures": {
            "mean": [_mean(old_e), settings.mean, _mean(new_e)],
            "sd": [_sd(old_e), settings.sd, _sd(new_e)],
            "lower": [min(old_e, default=None), settings.lower, min(new_e, default=None)],
            "upper": [max(old_e, default=None), settings.upper, max(new_e, default=None)],
            "cutoff": [None, settings.cutoff, None],
        },
        "scale": c.info.scale,
        "status": _status(c),
        "scale_note": (
            f"Review: scale {c.info.scale:.2f} > {SCALE_REVIEW}"
            if c.info.scale > SCALE_REVIEW
            else ""
        ),
        "chart": {
            "bins": [label for _, _, label in BINS],
            "original": _counts(old_e),
            "calibrated": _counts(new_e),
            "target": _target_curve(len(old_e), settings.mean, spread),
        },
        "diagnostics": [
            ["Eligible", c.info.eligible],
            ["Below cutoff, left unchanged", len(marks) - c.info.eligible],
            ["Blank marks, left blank", sum(1 for m, _ in flat if m is None)],
            [
                "Marks at the upper bound",
                sum(1 for _, f in flat if f is not None and f == settings.upper),
            ],
            ["Marks tweaked by hand", len(tweaked)],
            ["Residual flagged", sum(1 for i in range(len(marks)) if c.flagged(i))],
            ["Rank reversals", len(reversed_rows)],
            ["Largest change in overall", largest],
        ],
    }


def summary(
    result: dict[str, Any], settings: Settings
) -> list[tuple[str, str | int | float | None]]:
    """The export's Calibration sheet lines (brief §4.2): the six settings,
    current and new figures, the scale, status and note, every diagnostic."""
    f = result["figures"]
    lines: list[tuple[str, str | int | float | None]] = [
        ("Target mean", settings.mean),
        ("Target SD", settings.sd),
        ("Lower bound", settings.lower),
        ("Upper bound", settings.upper),
        ("Cutoff", settings.cutoff),
        ("Smoothing", settings.smoothing),
    ]
    for key, label in (("mean", "mean"), ("sd", "SD"), ("lower", "lowest"), ("upper", "highest")):
        current, _, new = f[key]
        lines.append((f"Current {label}", None if current is None else round(current, 2)))
        lines.append((f"New {label}", None if new is None else round(new, 2)))
    lines += [
        ("Scale factor", round(result["scale"], 4)),
        ("Status", result["status"]),
        ("Scale note", result["scale_note"] or "–"),
    ]
    lines += [(label, value) for label, value in result["diagnostics"]]
    return lines
