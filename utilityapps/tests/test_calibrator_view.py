"""What the Calibrator's page shows (segment U6 rung 5; brief §5.6, §6.4):
tweaks, their second look and rank reversals, notes, figures, the chart's
series. Synthetic data only."""

from __future__ import annotations

from utilityapps.calibrator.engine import Settings
from utilityapps.calibrator.view import BINS, Tweak, applied, compute, summary

MARKS: list[list[int | None]] = [
    [70, 65, 80],
    [60, 62, 58],
    [85, 80, 88],
    [40, 42, 44],
    [None, 70, 72],
]
W = [10, 30, 60]


def test_a_tweak_replaces_the_mark_and_says_the_engine_s() -> None:
    plain = compute(MARKS, W, Settings())
    engine = plain["rows"][0]["engine"][2]
    out = compute(MARKS, W, Settings(), [Tweak(0, 2, 99, engine)])
    row = out["rows"][0]
    assert row["final"][2] == 99 and row["engine"][2] == engine
    assert f"Tweaked column 3; the engine's mark is {engine}" in row["notes"]
    named = compute(MARKS, W, Settings(), [Tweak(0, 2, 99, engine)], ["Quiz", "Essay", "Exam"])
    assert f"Tweaked Exam; the engine's mark is {engine}" in named["rows"][0]["notes"]
    assert out["diagnostics"][4] == ["Marks tweaked by hand", 1]
    assert row["overall_new"] > plain["rows"][0]["overall_new"]


def test_a_tweak_may_go_outside_the_bounds() -> None:
    out = compute(MARKS, W, Settings(upper=90), [Tweak(1, 0, 100, None)])
    assert out["rows"][1]["final"][0] == 100


def test_a_blank_cannot_be_tweaked() -> None:
    out = compute(MARKS, W, Settings(), [Tweak(4, 0, 90, None)])
    assert out["rows"][4]["final"][0] is None
    assert out["diagnostics"][4] == ["Marks tweaked by hand", 0]


def test_a_tweak_survives_new_settings_and_asks_for_a_second_look() -> None:
    first = compute(MARKS, W, Settings(mean=75))
    seen = first["rows"][0]["engine"][2]
    later = compute(MARKS, W, Settings(mean=82), [Tweak(0, 2, seen, seen)])
    row = later["rows"][0]
    assert row["final"][2] == seen  # the tweak stands
    assert row["engine"][2] != seen
    assert row["second_look"] == [2] and row["attention"]


def test_a_tweak_that_reverses_a_rank_is_flagged_not_blocked() -> None:
    out = compute(MARKS, W, Settings(), [Tweak(1, 2, 100, None), Tweak(1, 1, 100, None)])
    row = out["rows"][1]
    assert "The tweak reverses a rank" in row["notes"] and row["attention"]
    assert out["diagnostics"][6] == ["Rank reversals", 1]


def test_notes_for_the_cutoff_and_a_blank() -> None:
    out = compute(MARKS, W, Settings())
    assert "Below cutoff, not calibrated" in out["rows"][3]["notes"]
    assert "A blank, left blank" in out["rows"][4]["notes"]


def test_the_chart_s_series() -> None:
    out = compute(MARKS, W, Settings())
    chart = out["chart"]
    assert len(chart["bins"]) == len(BINS) == 13
    assert chart["bins"][0] == "<40" and chart["bins"][-1] == "95–100"
    eligible = out["diagnostics"][0][1]
    assert sum(chart["original"]) == eligible == sum(chart["calibrated"])
    assert abs(sum(chart["target"]) - eligible) < 1e-6


def test_the_status_and_the_scale_note() -> None:
    assert compute([[10, 10, 10]], W, Settings())["status"] == "No eligible students"
    assert compute([[70, 70, 70]], W, Settings())["status"] == "1 eligible: mean shift only"
    assert compute([[70, 70, 70]] * 3, W, Settings())["status"] == "All eligible scores equal"
    tight: list[list[int | None]] = [[70, 70, 70], [71, 71, 71], [72, 72, 72], [73, 73, 73]]
    out = compute(tight, W, Settings(sd=8))
    assert out["status"] == "OK" and out["scale_note"].startswith("Review: scale ")


def test_only_tweaks_that_take_effect_are_applied() -> None:
    tweaks = [
        Tweak(0, 2, 90, None),
        Tweak(0, 2, 91, None),  # the last for a cell wins
        Tweak(4, 0, 50, None),  # a blank original: never tweaked
        Tweak(9, 0, 50, None),  # out of range
        Tweak(1, 3, 50, None),
    ]
    assert applied(MARKS, 3, tweaks) == {(0, 2): Tweak(0, 2, 91, None)}


def test_the_summary_lines_for_the_calibration_sheet() -> None:
    settings = Settings()
    lines = dict(summary(compute(MARKS, W, settings, [Tweak(0, 2, 99, None)]), settings))
    assert lines["Target mean"] == settings.mean and lines["Smoothing"] == settings.smoothing
    assert {"Current mean", "New mean", "Current SD", "New highest", "Scale factor"} <= set(lines)
    assert lines["Status"] == "OK"
    assert lines["Marks tweaked by hand"] == 1


def test_a_reversal_the_engine_made_is_not_put_down_to_a_tweak() -> None:
    """Below the cutoff a student keeps their overall, so a low target mean
    can carry a calibrated student under them: the engine's reversal. A
    one-mark tweak that keeps the engine's order is not flagged for it."""
    marks: list[list[int | None]] = [[52, 52, 52], [48, 48, 48], [80, 80, 80], [70, 70, 70]]
    s = Settings(mean=40, sd=8, lower=30, upper=95, cutoff=50, smoothing=0)
    plain = compute(marks, W, s)
    rows = plain["rows"]
    assert rows[0]["overall"] > rows[1]["overall"] > rows[0]["overall_new"]  # engine's own
    engine = rows[0]["engine"][2]
    out = compute(marks, W, s, [Tweak(0, 2, engine + 1, engine)])
    assert "The tweak reverses a rank" not in out["rows"][0]["notes"]
    assert out["diagnostics"][6] == ["Rank reversals", 0]
