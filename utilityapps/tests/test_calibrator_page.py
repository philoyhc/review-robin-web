"""The Calibrator's page (segment U6 rung 4, the scaffold): gated by its
grant, the empty state, and the loaded state on a synthetic sample with
every control inert."""

from __future__ import annotations

import re

import pytest
from fastapi.testclient import TestClient

from cordware.settings import identity_settings
from utilityapps.tests._host import host_with

PAGE = "/utilities/calibrator/"


@pytest.fixture
def client(utility_db: None) -> TestClient:
    return TestClient(host_with(("utilities",))[0])


def test_the_empty_state(client: TestClient) -> None:
    page = client.get(PAGE)
    assert page.status_code == 200
    assert page.headers["cache-control"] == "no-store"
    text = page.text
    assert "<h1>Calibrator</h1>" in text
    assert "Row 1 holds the <strong>weights</strong>" in text
    assert re.search(r'<input type="file" id="cal-file"[^>]*disabled>', text)
    assert 'class="cal-grid"' not in text


def test_the_loaded_state_on_the_sample(client: TestClient) -> None:
    text = client.get(PAGE, params={"sample": 1}).text
    assert "sample_cohort.xlsx" in text
    assert "24 students" in text
    for heading in (
        "Components and weights",
        "Marks",
        "Calibration",
        "Overall scores",
        "Diagnostics",
    ):
        assert f">{heading}</h2>" in text, heading
    for label in ("Mean", "SD", "Lower bound", "Upper bound", "Cutoff", "Smoothing λ"):
        assert f'<th scope="row">{label}</th>' in text, label
    assert 'aria-label="Raise Mean by 1"' in text
    assert "0 = linear" in text and "1 = bell" in text
    assert "Below cutoff, unchanged" in text  # the sample's student under 50
    assert "Showing 24 of 24" in text
    assert "<button" in text and "disabled>Export Excel</button>" in text


def test_the_defaults_are_the_author_s(client: TestClient) -> None:
    """Q2 (author, 2026-12-07): 75, 8, 50, 95, 50 and 0.50."""
    text = client.get(PAGE, params={"sample": 1}).text
    for field, value in (
        ("mean", "75"),
        ("sd", "8"),
        ("lower", "50"),
        ("upper", "95"),
        ("cutoff", "50"),
        ("smoothing", "0.50"),
    ):
        assert f'id="cal-{field}" value="{value}"' in text, field


def test_someone_not_granted_gets_a_403(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(identity_settings, "fake_auth_super_admin", False)
    assert client.get(PAGE).status_code == 403
