"""Segment 21G: Residential's account menu offers *Switch to …* for each
other fake account on a local run, as every application's does."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from cordware.settings import identity_settings
from residentialapps.residentialops.main import create_app as ops_app


def test_the_menu_lists_every_other_account(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(identity_settings, "app_env", "local")
    monkeypatch.setattr(identity_settings, "allow_fake_auth", True)
    monkeypatch.setattr(identity_settings, "super_admin_emails", [])
    monkeypatch.setattr(identity_settings, "fake_auth_alt_email", "divya.petrova@example.edu")
    monkeypatch.setattr(identity_settings, "fake_auth_alt_name", "Divya Petrova")
    monkeypatch.setattr(identity_settings, "fake_auth_more", "priya.rao@example.edu=Priya Rao")
    page = TestClient(ops_app()).get("/").text
    assert page.count("data-switch-identity") == 2
    assert "data-switch-identity>Switch to Priya Rao</a>" in page


def test_no_switch_without_fake_auth(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(identity_settings, "allow_fake_auth", False)
    assert "data-switch-identity" not in TestClient(ops_app()).get("/").text
