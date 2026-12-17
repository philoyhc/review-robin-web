"""Segment 21G: Review Robin shows its own release stamp,
``REVIEWROBIN_VERSION``, ahead of the import's ``APP_VERSION``."""

from __future__ import annotations

import pytest

from app.config import Settings


def test_review_robin_reads_its_own_version_first(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("REVIEWROBIN_VERSION", raising=False)
    monkeypatch.setenv("APP_VERSION", "2026-12-17 09:00 UTC abc1234")
    assert Settings(_env_file=None).app_version == "2026-12-17 09:00 UTC abc1234"  # pyright: ignore[reportCallIssue]  -- pydantic-settings' init option
    monkeypatch.setenv("REVIEWROBIN_VERSION", "2026-12-16 15:20 UTC 32c9440")
    assert Settings(_env_file=None).app_version == "2026-12-16 15:20 UTC 32c9440"  # pyright: ignore[reportCallIssue]  -- pydantic-settings' init option
