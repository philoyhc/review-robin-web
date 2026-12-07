"""The Calibrator's pages (segment U6; brief §6 and §8), gated by its
grant (`require_tool("calibrator")`). Every response `no-store`; nothing
is kept on the server (brief §7).

Rung 4 is the scaffold: the page's empty state, and with ``?sample=1``
its loaded state on a synthetic cohort, every control inert. Later rungs
wire the load, the live recalculation, the tweaks and the export."""

from __future__ import annotations

import random

from fastapi import APIRouter, Depends
from starlette.requests import Request
from starlette.responses import Response

from utilityapps.access import require_tool
from utilityapps.calibrator.engine import Calibration, Settings, calibrate
from utilityapps.web import templates

router = APIRouter(prefix="/calibrator", dependencies=[Depends(require_tool("calibrator"))])

_NO_STORE = {"Cache-Control": "no-store", "Pragma": "no-cache"}

#: The chart's bins (brief §6.4): below 40, then fives to 95-100.
BINS: tuple[tuple[float, float, str], ...] = (
    (0, 40, "<40"),
    *((lo, lo + 5, f"{lo}–{lo + 4}") for lo in range(40, 95, 5)),
    (95, 101, "95–100"),
)


def _sample() -> tuple[list[str], list[str], list[float], list[list[int | None]]]:
    """A synthetic cohort for the scaffold: never real data."""
    rnd = random.Random(2026)
    ids = [f"S{1000 + i}" for i in range(24)]
    headers = ["Quiz", "Essay", "Exam"]
    weights = [10.0, 30.0, 60.0]
    marks: list[list[int | None]] = []
    for _ in ids:
        ability = rnd.gauss(68, 6)
        marks.append([max(0, min(100, round(ability + rnd.gauss(0, 5)))) for _ in headers])
    marks[3][1] = None
    marks[7][0] = 0
    marks[11] = [38, 42, 40]
    return ids, headers, weights, marks


#: Engine 4.1.2's threshold for a scale factor worth a second look (brief
#: §6.4); a named constant, as the author may raise it to 2.0.
SCALE_REVIEW = 1.5


def _mean(values: list[float]) -> float | None:
    return sum(values) / len(values) if values else None


def _sd(values: list[float]) -> float | None:
    import statistics

    return statistics.stdev(values) if len(values) > 1 else None


def _counts(overall: list[float]) -> list[int]:
    return [sum(1 for o in overall if lo <= o < hi) for lo, hi, _ in BINS]


def _sample_view() -> dict[str, object]:
    ids, headers, weights, marks = _sample()
    settings = Settings()
    result: Calibration = calibrate(marks, weights, settings)
    total = sum(weights)
    new_overall = [
        round(sum(w / total * (m or 0) for w, m in zip(weights, row, strict=True)), 1)
        for row in result.suggested
    ]
    rows: list[dict[str, object]] = []
    for i, student in enumerate(ids):
        change = round(new_overall[i] - result.overall[i], 1)
        rows.append(
            {
                "id": student,
                "marks": marks[i],
                "overall": result.overall[i],
                "new": result.suggested[i],
                "new_overall": new_overall[i],
                "change": change,
                "eligible": result.targets[i] is not None,
            }
        )
    elig_old = [o for o, t in zip(result.overall, result.targets, strict=True) if t is not None]
    elig_new = [o for o, t in zip(new_overall, result.targets, strict=True) if t is not None]
    info = result.info
    status = (
        "No eligible students"
        if info.eligible == 0
        else "1 eligible: mean shift only"
        if info.eligible == 1
        else "All eligible scores equal"
        if not info.sd
        else "OK"
    )
    figures: dict[str, tuple[float | None, float, float | None]] = {
        "mean": (_mean(elig_old), settings.mean, _mean(elig_new)),
        "sd": (_sd(elig_old), settings.sd, _sd(elig_new)),
        "lower": (min(elig_old, default=None), settings.lower, min(elig_new, default=None)),
        "upper": (max(elig_old, default=None), settings.upper, max(elig_new, default=None)),
        "cutoff": (None, settings.cutoff, None),
    }
    flat = [
        (m, n)
        for row, sug in zip(marks, result.suggested, strict=True)
        for m, n in zip(row, sug, strict=True)
    ]
    largest = max((abs(new_overall[i] - result.overall[i]) for i in range(len(ids))), default=0.0)
    diagnostics: list[tuple[str, float]] = [
        ("Eligible", info.eligible),
        ("Below cutoff, left unchanged", len(ids) - info.eligible),
        ("Blank marks, left blank", sum(1 for m, _ in flat if m is None)),
        (
            "Marks at the upper bound",
            sum(1 for _, n in flat if n is not None and n >= settings.upper),
        ),
        ("Marks tweaked by hand", 0),
        ("Residual flagged", sum(1 for i in range(len(ids)) if result.flagged(i))),
        ("Rank reversals", 0),
        ("Largest change in overall", round(largest, 1)),
    ]
    return {
        "status": status,
        "scale_note": f"Review: scale {info.scale:.2f} > {SCALE_REVIEW}"
        if info.scale > SCALE_REVIEW
        else "",
        "figures": figures,
        "diagnostics": diagnostics,
        "filename": "sample_cohort.xlsx",
        "id_header": "Student",
        "headers": headers,
        "weights": weights,
        "shares": [w / total for w in weights],
        "rows": rows,
        "settings": settings,
        "info": result.info,
        "bins": [label for _, _, label in BINS],
        "before": _counts(result.overall),
        "after": _counts(new_overall),
    }


@router.get("/", name="utilities_calibrator")
def page(request: Request, sample: int = 0) -> Response:
    context: dict[str, object] = {"loaded": _sample_view() if sample else None}
    return templates.TemplateResponse(request, "calibrator/page.html", context, headers=_NO_STORE)
