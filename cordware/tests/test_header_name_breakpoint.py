"""The viewer's name beside the avatar shows from 960 px in every
application (`cordware/spec/header_chrome.md` §2; author, 2026-12-07:
Apply Desk and Utilities had drifted to 900 px)."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]

HIDDEN_BELOW_960 = [
    ("app/web/templates/base.html", "tb-name"),
    ("applydesk/templates/applydesk/base.html", "acct-name"),
    ("utilityapps/templates/utilities/base.html", "acct-name"),
]


@pytest.mark.parametrize(("path", "cls"), HIDDEN_BELOW_960)
def test_the_name_is_hidden_only_below_960_px(path: str, cls: str) -> None:
    css = (ROOT / path).read_text(encoding="utf-8")
    rule = r"@media \(max-width: (\d+)px\) \{ \." + cls + r" \{ display: none; \} \}"
    rules = re.findall(rule, css)
    assert rules == ["959"], (path, rules)


def test_residential_shows_the_name_from_960_px() -> None:
    """Residential hides the name by default and shows it in a min-width
    block: the block that unhides `.acct-name` is the 960 px one."""
    css = (ROOT / "residentialapps/web/templates/residential/base.html").read_text(encoding="utf-8")
    blocks = re.findall(r"@media \(min-width: (\d+)px\) \{((?:[^{}]|\{[^{}]*\})*)\}", css)
    shown_at = [w for w, body in blocks if ".acct-name { position: static" in body]
    assert shown_at == ["960"], shown_at
