"""Picking a dossier on the applicant's pages (segment AD4F rung 3): the
exercise page lists the free ones, each with its *Start*, or offers the only
one; the refusals said; the User Lobby's *Start* while one is free."""

from __future__ import annotations

import html
import re

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from applydesk import db, local_seed
from applydesk.models import Application, Dossier
from applydesk.tests._host import host_with
from applydesk.tests._later_form import later_form
from cordware.settings import identity_settings

pytestmark = pytest.mark.usefixtures("applydesk_db")


@pytest.fixture
def client() -> TestClient:
    return TestClient(host_with(("applydesk",))[0], follow_redirects=False)


def _mine(*titles: str) -> str:
    return later_form([(identity_settings.fake_auth_email, t, "Physics", "") for t in titles])


def _page(client: TestClient, exercise: str, query: str = "") -> str:
    got = client.get(f"/applydesk/me/exercises/{exercise}{query}")
    assert got.status_code == 200
    return html.unescape(got.text)


def _picks(page: str) -> list[str]:
    return re.findall(r'name="dossier" value="(\w+)"', page)


def _start(client: TestClient, exercise: str, dossier: str = "") -> str:
    made = client.post(
        f"/applydesk/me/exercises/{exercise}/applications", data={"dossier": dossier}
    )
    assert made.status_code == 303
    return made.headers["location"]


def test_several_free_are_listed_each_with_its_start(client: TestClient) -> None:
    exercise = _mine("Semester 1", "Semester <2>")
    page = client.get(f"/applydesk/me/exercises/{exercise}").text
    assert "data-ap-pick" in page and "Choose which of your dossiers" in page
    assert "Semester &lt;2&gt;" in page and "<2>" not in page
    first, second = _picks(page)
    # Said when a post names none.
    assert _start(client, exercise).endswith("?said=pick")
    assert "Choose which dossier to apply for." in _page(client, exercise, "?said=pick")
    where = _start(client, exercise, second)
    session = db.new_session()
    try:
        held = session.scalar(
            select(Dossier.public_id)
            .join(Application, Application.dossier_id == Dossier.id)
            .where(Application.public_id == where.rsplit("/", 1)[-1])
        )
    finally:
        session.close()
    assert held == second
    # One left: offered by name, with the draft listed beside it.
    page = _page(client, exercise)
    assert "data-ap-pick" not in page and _picks(page) == [first]
    assert "your dossier <strong>Semester 1</strong>" in page
    assert "Application 1" in page and "Continue your draft" not in page
    # The one just taken, posted again from an older page.
    assert _start(client, exercise, second).endswith("?said=dossier_taken")


def test_none_free_says_so_and_the_draft_is_still_a_form(client: TestClient) -> None:
    exercise = _mine("Only")
    (only,) = _picks(_page(client, exercise))
    where = _start(client, exercise, only)
    page = _page(client, exercise)
    assert "Each of your dossiers here already has an application." in page
    assert not _picks(page) and "Applications have closed" not in page
    assert "data-ap-form" in client.get(where).text


def test_the_lobby_offers_start_while_a_dossier_is_free(client: TestClient) -> None:
    """Whatever draft is held, and past the Form's own maximum of one."""
    exercise = _mine("A", "B")

    def pills() -> list[str]:
        page = client.get("/applydesk/me").text
        row = next(r for r in page.split("<tr")[1:] if exercise in r)
        found = re.findall(r"Tell us more[^<]*", row)
        return [*found, "Start"] if re.search(r"\bStart\b", row) else found

    assert pills()[-1] == "Start"
    first, second = _picks(_page(client, exercise))
    _start(client, exercise, first)
    assert pills()[-1] == "Start"
    _start(client, exercise, second)
    assert "Start" not in pills() and len(pills()) == 2


def test_the_seed_s_scenario_offers_local_operator_two(client: TestClient) -> None:
    made = next(m for m in local_seed.seed_local() if m.name == local_seed.LATER_FORM)
    page = _page(client, made.public_id)
    assert len(_picks(page)) == 2 and "Semester 1" in page and "Semester 2" in page
    where = _start(client, made.public_id, _picks(page)[1])
    form = client.get(where).text
    assert 'value="60"' in form and "North" in form
    again = next(m for m in local_seed.seed_local() if m.name == local_seed.LATER_FORM)
    assert not again.made and again.public_id == made.public_id
