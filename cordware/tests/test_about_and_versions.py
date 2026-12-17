"""Segment 21G: the host's About, and each application's own version
(`cordware/version.py`): its ``<APP>_VERSION``, else ``APP_VERSION``,
else ``dev``."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from cordware.main import create_app
from cordware.settings import identity_settings
from cordware.version import app_version


def test_an_application_reads_its_own_version_first(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("APPLYDESK_VERSION", raising=False)
    monkeypatch.delenv("APP_VERSION", raising=False)
    assert app_version("applydesk") == "dev"
    monkeypatch.setenv("APP_VERSION", "2026-12-17 09:00 UTC abc1234")
    assert app_version("applydesk") == "2026-12-17 09:00 UTC abc1234"
    monkeypatch.setenv("APPLYDESK_VERSION", "2026-12-16 15:20 UTC 32c9440")
    assert app_version("applydesk") == "2026-12-16 15:20 UTC 32c9440"
    monkeypatch.setenv("APPLYDESK_VERSION", "  ")
    assert app_version("applydesk") == "2026-12-17 09:00 UTC abc1234"
    assert app_version() == "2026-12-17 09:00 UTC abc1234"


def test_the_landing_page_has_about(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(identity_settings, "app_env", "local")
    monkeypatch.setattr(identity_settings, "allow_fake_auth", True)
    monkeypatch.setenv("APP_VERSION", "2026-12-16 15:20 UTC 32c9440")
    monkeypatch.setenv("CORDWARE_VERSION", "2026-12-17 09:00 UTC abc1234")  # the host's own
    client = TestClient(create_app(apps=()))
    landing = client.get("/").text
    assert 'href="/about" data-about-entry>About</a>' in landing
    about = client.get("/about").text
    assert "version 2026-12-17 09:00 UTC abc1234" in about
    assert "data-about-entry" not in about  # hidden on its own page
    assert 'href="/" data-account-back' in about
