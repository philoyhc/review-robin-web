"""Utilities under the Cordware host: the registry entry, running alone
and beside the others, the index, route names, log stamps and the app's
favicon
(`utilityapps/spec/utilities.md`; segment U1, rung 1)."""

from __future__ import annotations

import logging
import re

from fastapi.testclient import TestClient

from cordware.main import REGISTRY, AppEntry
from utilityapps.tests._host import host_with

HEALTH = "/utilities/health"


def test_registry_entry() -> None:
    assert list(REGISTRY)[2] == "utilities"  # third (author, 2026-12-07)
    assert REGISTRY["utilities"] == AppEntry(
        path="/utilities",
        factory="utilityapps.main:create_app",
        logger="utilityapps",
        title="Cordware Utilities",
    )


def test_runs_alone() -> None:
    client = TestClient(host_with(("utilities",))[0])
    assert client.get(HEALTH).json() == {"status": "ok"}
    # `/` lists the lone application rather than redirecting to it
    # (author, 2026-10-31).
    landing = client.get("/", follow_redirects=False)
    assert landing.status_code == 200
    assert re.search(
        r'<img [^>]*><a href="/utilities/">Cordware Utilities</a>', landing.text
    )  # its icon first
    assert client.get("/reviewrobin/health").status_code == 404
    assert client.get("/supportlogs/health").status_code == 404


def test_health_needs_no_sign_in_or_settings() -> None:
    """No identity and no Graph: the probe answers whatever the request
    carries, so Easy Auth can exclude it (spec §9)."""
    client = TestClient(host_with(("utilities",))[0])
    response = client.get(HEALTH, headers={})
    assert response.status_code == 200 and response.json() == {"status": "ok"}


def test_unset_mounts_it_last_on_the_landing_page() -> None:
    client = TestClient(host_with(None)[0])
    assert client.get(HEALTH).json() == {"status": "ok"}
    page = client.get("/").text
    titles = [entry.title for entry in REGISTRY.values()]
    order = [page.index(f">{title}<") for title in titles]
    assert order == sorted(order)


def test_index_links_the_checker() -> None:
    page = TestClient(host_with(("utilities",))[0]).get("/utilities/")
    assert page.status_code == 200
    assert "<h1>Cordware Utilities</h1>" in page.text
    assert 'href="/utilities/email-check/" aria-label="Open Email Address Checker"' in page.text
    assert 'href="/"' in page.text  # the host's landing, not the mount's


def test_route_names_resolve_into_the_mount() -> None:
    """`url_for` resolves through the host's router, first mount first;
    with every application mounted ahead, the names still land here."""
    host, _ = host_with(None)
    assert host.url_path_for("utilities_health") == HEALTH
    assert host.url_path_for("utilities_home") == "/utilities/"


def test_log_records_are_stamped_utilities() -> None:
    _, handler = host_with(("utilities",))
    record = logging.LogRecord("utilityapps.main", logging.INFO, __file__, 1, "x", None, None)
    assert handler.filter(record)
    assert record.__dict__["application"] == "utilities"


def test_favicon_is_the_amber_wrench_and_alerts_keep_the_status_hue() -> None:
    """Author's ruling, 2026-10-30: the favicon is a white wrench on an
    amber `#b45309` rounded tile, and nothing on the page is painted with
    the accent, alerts least of all. Since 2026-11-01 the wrench is filled
    and runs off the bottom-right of the tile, the style of RRW's robin."""
    page = TestClient(host_with(("utilities",))[0]).get("/utilities/").text
    icon = page[page.index('<link rel="icon"') :]
    icon = icon[: icon.index('</svg>">') + 8]
    for part in (
        "viewBox='0 0 32 32'",
        "rx='7'",
        "fill='%23b45309'",
        "clip-path='url(%23t)'",
        "scale(-1.75 1.75)",
        "fill='%23fff' stroke='%23fff'",
    ):
        assert part in icon, part
    style = page[page.index("<style>") : page.index("</style>")]
    # Since segment U7 (author, 2026-12-07) the accent is also the bar's:
    # the light `--accent` token and the bar's icon, and nothing else.
    lines = [ln for ln in style.lower().splitlines() if "#b45309" in ln or "%23b45309" in ln]
    assert len(lines) == 2, lines
    assert any("--accent: #b45309" in ln for ln in lines)
    assert any(".tb-icon" in ln for ln in lines)
    assert not re.search(r"\.alert[^{]*\{[^}]*var\(--accent\)", style)
    assert re.search(r"\.alert\s*\{[^}]*border-color:\s*var\(--warn\)", style)
    assert re.search(r"\.alert strong\s*\{[^}]*color:\s*var\(--warn\)", style)


def test_the_index_tab_reads_the_app_alone() -> None:
    """The index's tab is "Cordware Utilities", not "Utilities · Cordware
    Utilities"; a tool's tab names the tool first (author, 2026-11-13)."""
    client = TestClient(host_with(("utilities",))[0])
    assert "<title>Cordware Utilities</title>" in client.get("/utilities/").text
