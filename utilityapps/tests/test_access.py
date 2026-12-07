"""Who reaches what (segment U8 rung 5, brief §4.2 and §7): the super-admin
everything, a listed user the tools ticked for them, anyone not listed a
`403`; the gate and the registry agree; a granted user sees only their own
photos."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from cordware.settings import identity_settings
from utilityapps import db, grants
from utilityapps.access import GATES, require_super_admin
from utilityapps.grants import Person
from utilityapps.models import PhotoPocPhoto
from utilityapps.tests._host import host_with
from utilityapps.tools import TOOLS

JANE_ID = "11111111-1111-4111-8111-111111111111"
JANE = Person(JANE_ID, None, "jane.tan@example.edu", "Jane Tan")
ADMIN = "admin-object-id"


@pytest.fixture
def session(utility_db: None) -> Iterator[Session]:
    with db.new_session() as s:
        yield s


@pytest.fixture
def client(session: Session) -> TestClient:
    return TestClient(host_with(("utilities",))[0])


@pytest.fixture
def as_jane(monkeypatch: pytest.MonkeyPatch) -> None:
    """Signed in as Jane, an ordinary account (fake auth)."""
    monkeypatch.setattr(identity_settings, "fake_auth_super_admin", False)
    monkeypatch.setattr(identity_settings, "fake_auth_principal_id", JANE_ID)
    monkeypatch.setattr(identity_settings, "fake_auth_email", "jane.tan@example.edu")
    monkeypatch.setattr(identity_settings, "fake_auth_name", "Jane Tan")


def _grant(session: Session, *keys: str) -> str:
    (user,) = grants.add_people(session, [JANE], actor=ADMIN) or [
        grants.users(session)[0].public_id
    ]
    for key in keys:
        grants.set_grant(session, user, key, True, actor=ADMIN)
    return user


def test_someone_not_listed_reaches_nothing(client: TestClient, as_jane: None) -> None:
    for path in (
        "/utilities/",
        "/utilities/email-check/",
        "/utilities/photo-poc/",
        "/utilities/diagnostics/telegram-egress",
        "/utilities/admin",
    ):
        assert client.get(path).status_code == 403, path
    assert client.get("/utilities/health").status_code == 200


def test_listed_with_no_tools_sees_the_empty_index(
    client: TestClient, session: Session, as_jane: None
) -> None:
    _grant(session)
    page = client.get("/utilities/")
    assert page.status_code == 200
    assert "No tools have been given to you yet." in page.text
    assert client.get("/utilities/email-check/").status_code == 403


def test_a_granted_tool_and_only_it(client: TestClient, session: Session, as_jane: None) -> None:
    _grant(session, "email_check")
    index = client.get("/utilities/").text
    assert "Email Address Checker" in index
    for name in (
        "Calibrator",
        "Photo proof of concept",
        "Mail proof of concept",
        "Interop proof of concept",
        "Telegram egress probe",
    ):
        assert name not in index, name  # a tool not granted is never named
    assert "data-admin-entry" not in index
    assert client.get("/utilities/email-check/").status_code == 200
    for path in (
        "/utilities/photo-poc/",
        "/utilities/mail-poc/",
        "/utilities/interop-poc/",
        "/utilities/diagnostics/telegram-egress",
        "/utilities/admin",
    ):
        assert client.get(path).status_code == 403, path


def test_a_deleted_user_is_refused_on_the_next_request(
    client: TestClient, session: Session, as_jane: None
) -> None:
    user = _grant(session, "email_check")
    assert client.get("/utilities/email-check/").status_code == 200
    grants.delete_user(session, user, actor=ADMIN)
    assert client.get("/utilities/email-check/").status_code == 403
    assert client.get("/utilities/").status_code == 403


def test_the_super_admin_needs_no_database(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken() -> Session:
        raise RuntimeError("the database is down")

    monkeypatch.setattr(db, "new_session", broken)
    assert client.get("/utilities/").status_code == 200
    assert client.get("/utilities/email-check/").status_code == 200


def _routers() -> dict[str, list[APIRoute]]:
    from utilityapps.calibrator.routes import router as calibrator
    from utilityapps.diagnostics.routes import router as diagnostics
    from utilityapps.email_check.routes import router as email_check
    from utilityapps.interop_poc.routes import router as interop_poc
    from utilityapps.mail_poc.routes import router as mail_poc
    from utilityapps.photo_poc.routes import router as photo_poc

    by_key = {
        "email_check": email_check,
        "calibrator": calibrator,
        "photo_poc": photo_poc,
        "telegram_egress": diagnostics,
        "mail_poc": mail_poc,
        "interop_poc": interop_poc,
    }
    return {k: [r for r in v.routes if isinstance(r, APIRoute)] for k, v in by_key.items()}


def test_the_routers_and_the_registry_agree() -> None:
    """Every built tool has a router here; a grantable one's routes all take
    its own gate, one never granted keeps the super-admin's; no gate names a
    key the registry lacks."""
    routers = _routers()
    assert set(GATES.values()) <= {t.key for t in TOOLS if t.grantable}
    assert {t.key for t in TOOLS if t.path} == set(routers)
    for tool in TOOLS:
        if tool.path is None:
            continue
        for route in routers[tool.key]:
            calls = [d.call for d in route.dependant.dependencies]
            if tool.grantable:
                assert any(GATES.get(c) == tool.key for c in calls), (tool.key, route.path)  # pyright: ignore[reportArgumentType]  -- dependency callables
            else:
                assert require_super_admin in calls, (tool.key, route.path)


def _photo(session: Session, public_id: str, email: str, oid: str | None) -> None:
    session.add(
        PhotoPocPhoto(
            public_id=public_id,
            uploaded_by=email,
            uploaded_by_oid=oid,
            content_type="image/jpeg",
            width=1,
            height=1,
            sha256="0" * 64,
            content=b"x",
        )
    )
    session.commit()


def test_a_granted_user_sees_and_deletes_only_their_own_photos(
    client: TestClient, session: Session, as_jane: None
) -> None:
    """Owned by object ID, never an address (`cordware/spec/identity.md`):
    another account under Jane's very address is still another's, and a
    photo from before U8 (no owner) is the super-admin's alone."""
    _grant(session, "photo_poc")
    mine, twin, older = "aaaaaaaaaa", "bbbbbbbbbb", "cccccccccc"
    _photo(session, mine, "jane.tan@example.edu", JANE_ID)
    _photo(session, twin, "jane.tan@example.edu", "dddddddd-0000-0000-0000-000000000004")
    _photo(session, older, "jane.tan@example.edu", None)
    page = client.get("/utilities/photo-poc/").text
    assert mine in page and twin not in page and older not in page
    assert client.get(f"/utilities/photo-poc/photos/{twin}.jpg").status_code == 404
    gone = client.delete(f"/utilities/photo-poc/photos/{twin}", headers={"X-Photo-Poc": "1"})
    assert gone.status_code == 404
    assert client.get(f"/utilities/photo-poc/photos/{mine}.jpg").status_code == 200


def test_the_super_admin_sees_every_photo(client: TestClient, session: Session) -> None:
    _photo(session, "aaaaaaaaaa", "jane.tan@example.edu", JANE_ID)
    _photo(session, "cccccccccc", "old@example.edu", None)
    page = client.get("/utilities/photo-poc/").text
    assert "aaaaaaaaaa" in page and "cccccccccc" in page


def test_the_calibrator_is_reached_only_by_its_grant(
    client: TestClient, session: Session, as_jane: None
) -> None:
    """Brief §10 "Access": every Calibrator route answers 403 to a listed
    user without the tick, and works for one with it."""
    h = {"X-Calibrator": "1"}
    body = {
        "marks": [[70], [60]],
        "weights": [1],
        "settings": {"mean": 75, "sd": 8, "lower": 50, "upper": 95, "cutoff": 50, "smoothing": 0.5},
        "tweaks": [],
    }
    user = _grant(session, "email_check")
    calls = (
        lambda: client.get("/utilities/calibrator/"),
        lambda: client.get("/utilities/calibrator/sample.csv"),
        lambda: client.post("/utilities/calibrator/calculate", json=body, headers=h),
    )
    assert [call().status_code for call in calls] == [403, 403, 403]
    grants.set_grant(session, user, "calibrator", True, actor=ADMIN)
    assert [call().status_code for call in calls] == [200, 200, 200]
