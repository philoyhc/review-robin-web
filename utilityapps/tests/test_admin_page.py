"""The Admin page (segment U8 rungs 3 and 4): super-admin only, reached
from the account menu, the Users table's columns the grantable tools;
adding people the directory finds, ticking tools, deleting."""

from __future__ import annotations

import re

import pytest
from fastapi.testclient import TestClient

from cordware.settings import identity_settings
from utilityapps.tests._host import host_with


@pytest.fixture
def client(utility_db: None) -> TestClient:
    return TestClient(host_with(("utilities",))[0])


def test_the_super_admin_gets_the_page_uncached(client: TestClient) -> None:
    page = client.get("/utilities/admin")
    assert page.status_code == 200
    assert page.headers["cache-control"] == "no-store"
    assert "<h1>Admin</h1>" in page.text
    assert '<h2 id="add-h">Add user</h2>' in page.text
    assert '<h2 id="users-h">Users</h2>' in page.text
    assert "No users have been added." in page.text


def test_the_columns_are_the_grantable_tools(client: TestClient) -> None:
    """All but the Interop and Mail proofs of concept (the author's Q1)."""
    head = client.get("/utilities/admin").text.split("<thead>")[1].split("</thead>")[0]
    assert re.findall(r'<th scope="col" class="c">([^<]+)</th>', head) == [
        "Email Address Checker",
        "Calibrator",
        "Photo proof of concept",
        "Telegram egress probe",
    ]


def test_someone_else_gets_a_403(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(identity_settings, "fake_auth_super_admin", False)
    page = client.get("/utilities/admin")
    assert page.status_code == 403
    assert "data-admin-entry" not in page.text


def test_nobody_signed_in_gets_a_401(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(identity_settings, "allow_fake_auth", False)
    assert client.get("/utilities/admin").status_code == 401


def test_the_account_menu_leads_to_admin_except_on_it(client: TestClient) -> None:
    """`cordware/spec/header_chrome.md` §4: an entry is omitted on its own
    page (author, 2026-12-07: Admin in the account menu, as elsewhere)."""
    entry = '<a href="/utilities/admin" data-admin-entry>Admin</a>'
    assert entry in client.get("/utilities/").text
    assert entry in client.get("/utilities/email-check/").text
    assert "data-admin-entry" not in client.get("/utilities/admin").text


H = {"X-Utilities-Admin": "1"}


def _add(client: TestClient, *people: dict[str, str]):
    return client.post("/utilities/admin/users", json={"people": list(people)}, headers=H)


def test_the_search_gives_ids_names_and_addresses(client: TestClient) -> None:
    reply = client.get("/utilities/admin/people", params={"q": "jane"})
    assert reply.headers["cache-control"] == "no-store"
    assert reply.json()["people"] == [
        {
            "id": "11111111-1111-4111-8111-111111111111",
            "name": "Jane Tan",
            "address": "jane.tan@example.edu",
        }
    ]
    assert client.get("/utilities/admin/people", params={"q": "j"}).json() == {"people": []}


def test_a_directory_failure_is_said_plainly(client: TestClient) -> None:
    reply = client.get("/utilities/admin/people", params={"q": "outage@example.edu"})
    assert reply.status_code == 502
    assert reply.json()["error"] == "The directory could not be reached; try again."


def test_adding_resolves_each_address_and_refuses_the_unknown(client: TestClient) -> None:
    reply = _add(
        client,
        {"address": "JANE.TAN@example.edu"},
        {"address": "nobody@example.edu"},
        {"address": "lab01@example.edu"},
    )
    data = reply.json()
    assert reply.status_code == 200
    assert data["added"] == 2
    assert data["refused"] == [
        {"address": "nobody@example.edu", "reason": "not found in the directory"}
    ]
    assert data["count"] == 2
    assert "Jane Tan" in data["rows_html"] and "Lab Account" in data["rows_html"]
    again = _add(client, {"address": "jane.tan@example.edu"}).json()
    assert again["added"] == 0 and again["count"] == 2


def test_an_address_two_accounts_share_needs_a_pick(client: TestClient) -> None:
    """office@example.edu is one account's mail and another's sign-in name
    (the fake directory models this): typed, it is refused; picked from
    the search, the picked account is bound."""
    typed = _add(client, {"address": "office@example.edu"}).json()
    assert typed["added"] == 0
    assert "more than one account" in typed["refused"][0]["reason"]
    picked = _add(
        client, {"address": "office@example.edu", "id": "55555555-5555-4555-8555-555555555555"}
    ).json()
    assert picked["added"] == 1
    assert "Office Desk" in picked["rows_html"] and "Wei Ling Lim" not in picked["rows_html"]


def test_an_id_the_directory_did_not_give_binds_its_own_account(client: TestClient) -> None:
    """The page's ID only chooses among the address's own matches: an
    unknown one binds the account the directory gives for the address."""
    data = _add(
        client, {"address": "jane.tan@example.edu", "id": "99999999-9999-4999-8999-999999999999"}
    ).json()
    assert data["added"] == 1
    assert 'data-user="' in data["rows_html"]
    from utilityapps import db
    from utilityapps.models import UtilityUser

    with db._sessions()() as session:  # pyright: ignore[reportPrivateUsage]  -- test read
        assert session.query(UtilityUser).one().object_id == "11111111-1111-4111-8111-111111111111"


def test_no_directory_token_is_said_plainly_on_add(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """With no delegated token, directory_for itself raises (Codex on
    #4420): the add answers 502 with the plain message, not a 500."""
    from cordware.graph import GraphError
    from utilityapps.admin import routes

    def no_token(request: object) -> object:
        raise GraphError("no_token")

    monkeypatch.setattr(routes, "directory_for", no_token)
    reply = _add(client, {"address": "jane.tan@example.edu"})
    assert reply.status_code == 502
    assert reply.json() == {
        "error": "Your sign-in's directory access has expired.",
        "kind": "no_token",
    }


def test_a_directory_failure_adds_nobody(client: TestClient) -> None:
    reply = _add(client, {"address": "jane.tan@example.edu"}, {"address": "throttled@example.edu"})
    assert reply.status_code == 502
    assert client.get("/utilities/admin").text.count("data-user=") == 0


@pytest.mark.parametrize(
    "body",
    [{}, {"people": "x"}, {"people": [1]}, {"people": [{"address": 3}]}, {"people": []}],
)
def test_a_malformed_add_is_refused(client: TestClient, body: object) -> None:
    assert client.post("/utilities/admin/users", json=body, headers=H).status_code == 400


def test_more_than_fifty_at_once_is_refused(client: TestClient) -> None:
    people = [{"address": f"p{i}@example.edu"} for i in range(51)]
    reply = client.post("/utilities/admin/users", json={"people": people}, headers=H)
    assert reply.status_code == 400
    assert reply.json()["error"] == "At most 50 people at once."


def _public_id(client: TestClient) -> str:
    match = re.search(r'data-user="([^"]+)"', client.get("/utilities/admin").text)
    assert match
    return match.group(1)


def test_ticking_and_clearing_save_at_once(client: TestClient) -> None:
    _add(client, {"address": "jane.tan@example.edu"})
    user = _public_id(client)
    url = f"/utilities/admin/users/{user}/grants/email_check"
    assert client.post(url, headers=H).json() == {"granted": True}
    assert client.post(url, headers=H).status_code == 200  # idempotent
    assert re.search(r'data-grant="email_check"[^>]*checked', client.get("/utilities/admin").text)
    assert client.delete(url, headers=H).json() == {"granted": False}
    assert not re.search(
        r'data-grant="email_check"[^>]*checked', client.get("/utilities/admin").text
    )


def test_a_tool_that_cannot_be_granted_is_refused(client: TestClient) -> None:
    _add(client, {"address": "jane.tan@example.edu"})
    url = f"/utilities/admin/users/{_public_id(client)}/grants/mail_poc"
    assert client.post(url, headers=H).status_code == 400


def test_a_grant_for_a_deleted_user_says_reload(client: TestClient) -> None:
    reply = client.post("/utilities/admin/users/gone/grants/email_check", headers=H)
    assert reply.status_code == 404
    assert "reload" in reply.json()["error"]


def test_delete_removes_the_row_and_is_idempotent(client: TestClient) -> None:
    _add(client, {"address": "jane.tan@example.edu"}, {"address": "arun.kumar@example.edu"})
    user = _public_id(client)
    assert client.delete(f"/utilities/admin/users/{user}", headers=H).json() == {"count": 1}
    assert client.delete(f"/utilities/admin/users/{user}", headers=H).json() == {"count": 1}


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("post", "/utilities/admin/users"),
        ("post", "/utilities/admin/users/x/grants/email_check"),
        ("delete", "/utilities/admin/users/x/grants/email_check"),
        ("delete", "/utilities/admin/users/x"),
    ],
)
def test_every_write_needs_the_page_s_header(client: TestClient, method: str, path: str) -> None:
    kwargs: dict[str, object] = (
        {"json": {"people": [{"address": "a@example.edu"}]}} if method == "post" else {}
    )
    reply = getattr(client, method)(path, **kwargs)
    assert reply.status_code == 403


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("get", "/utilities/admin/people?q=jane"),
        ("post", "/utilities/admin/users"),
        ("delete", "/utilities/admin/users/x"),
    ],
)
def test_the_admin_routes_answer_the_super_admin_alone(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, method: str, path: str
) -> None:
    monkeypatch.setattr(identity_settings, "fake_auth_super_admin", False)
    assert getattr(client, method)(path, headers=H).status_code == 403


def test_a_super_admin_is_never_listed(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    """The author's Q7: super-admins hold every tool by the host's list,
    so adding one is refused and none shows in the table."""
    monkeypatch.setattr(identity_settings, "super_admin_emails", ["arun.kumar@example.edu"])
    data = _add(client, {"address": "arun.kumar@example.edu"}).json()
    assert data["added"] == 0
    assert data["refused"] == [
        {"address": "arun.kumar@example.edu", "reason": "a super-admin already has every tool"}
    ]
    assert data["count"] == 0


def test_the_cards_take_the_full_width(client: TestClient) -> None:
    """The author, 2026-12-07: the Admin page's cards run the width of the
    page under the bar, uncapped."""
    text = client.get("/utilities/admin").text
    assert '<main class="wide">' in text
    assert ".admin-card {" not in text
