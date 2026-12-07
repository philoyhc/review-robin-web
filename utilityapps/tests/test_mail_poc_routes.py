"""The scheduled mail proof of concept's page and *Compose* (segment U5,
rungs 3 and 4), behind the super-admin gate. The rules themselves are
`test_mail_poc_service.py`'s."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from cordware.settings import identity_settings
from utilityapps.mail_poc import service
from utilityapps.mail_poc.routes import WRITE_HEADER
from utilityapps.tests._host import host_with

PAGE = "/utilities/mail-poc/"
SENDS = "/utilities/mail-poc/sends"
WRITE = {WRITE_HEADER: "1"}


@pytest.fixture
def client(utility_db: None) -> TestClient:
    return TestClient(host_with(("utilities",))[0])


def ahead(minutes: int) -> str:
    at = datetime.now(UTC) + timedelta(minutes=minutes)
    return at.astimezone(service.LOCAL).strftime("%Y-%m-%dT%H:%M")


def message(**overrides: object) -> dict[str, object]:
    body: dict[str, object] = {
        "to": ["ada@example.edu"],
        "subject": "Hello",
        "body": "Body",
        "times": [ahead(10), "", ahead(20), "", ""],
    }
    body.update(overrides)
    return body


def test_the_page_shows_its_five_cards(client: TestClient) -> None:
    page = client.get(PAGE)
    assert page.status_code == 200
    assert page.headers["cache-control"] == "no-store"
    assert "<h1>Mail proof of concept</h1>" in page.text
    assert "<title>Mail proof of concept" in page.text
    assert page.text.count("function add(value") == 1
    for heading in ("Token check", "Compose", "Scheduled sends", "Scope check", "Diagnostics log"):
        assert f">{heading}</h2>" in page.text
    for n in range(1, 6):
        assert f'id="mail-at-{n}" data-mail-at' in page.text
    assert 'id="mail-at-6"' not in page.text
    # Each send time is its own row: the label and its box, together.
    assert page.text.count('<div class="time-row">') == 5
    assert "Up to 10 addressees" in page.text
    assert "Nothing queued yet." in page.text
    # The clock is off unless set: the page says so.
    assert 'id="mail-clock-off"' in page.text
    assert "No events yet." in page.text
    assert 'href="/utilities/mail-poc/diagnostics.csv"' in page.text


def test_a_schedule_queues_and_lists_each_time(client: TestClient) -> None:
    reply = client.post(SENDS, json=message(), headers=WRITE)
    assert reply.status_code == 200, reply.text
    assert reply.json()["queued"] == 2 and reply.json()["said"] == "Queued 2 sends."
    page = client.get(PAGE).text
    assert page.count(f'data-batch="{reply.json()["batch"]}"') == 2
    assert page.count("<td>Waiting</td>") == 2 and "ada@example.edu" in page


def test_send_now_queues_one_row(client: TestClient) -> None:
    reply = client.post(SENDS, json=message(now=True, times=None), headers=WRITE)
    assert reply.status_code == 200, reply.text
    assert reply.json()["queued"] == 1
    assert reply.json()["said"].startswith("Queued to send now")


def test_a_refusal_queues_nothing(client: TestClient) -> None:
    reply = client.post(SENDS, json=message(times=["", "", ""]), headers=WRITE)
    assert reply.status_code == 422
    assert reply.json()["error"] == "Fill in at least one send time."
    assert "Nothing queued yet." in client.get(PAGE).text


@pytest.mark.parametrize(
    "body",
    [b"not json", b"[1, 2]", b'{"to": "ada@example.edu", "subject": "s", "body": "b"}'],
)
def test_a_malformed_post_is_refused(client: TestClient, body: bytes) -> None:
    reply = client.post(SENDS, content=body, headers={**WRITE, "Content-Type": "application/json"})
    assert reply.status_code == 400


def test_a_write_without_the_page_s_header_is_refused(client: TestClient) -> None:
    assert client.post(SENDS, json=message()).status_code == 403


def test_someone_not_super_admin_gets_a_403(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(identity_settings, "fake_auth_super_admin", False)
    page = client.get(PAGE)
    assert page.status_code == 403 and "<h1>Not available</h1>" in page.text
    assert client.post(SENDS, json=message(), headers=WRITE).status_code == 403


def test_the_page_is_on_the_index(client: TestClient) -> None:
    # Every tool is on the index since segment U7 (author, 2026-12-07).
    assert 'href="/utilities/mail-poc/"' in client.get("/utilities/").text


PEOPLE = "/utilities/mail-poc/people"


def test_the_people_search_answers_from_the_directory(client: TestClient) -> None:
    found = client.get(PEOPLE, params={"q": "ja"}).json()["people"]
    assert found == [{"name": "Jane Tan", "address": "jane.tan@example.edu"}]
    # An account with no mail is offered at its sign-in name.
    assert client.get(PEOPLE, params={"q": "lab"}).json()["people"] == [
        {"name": "Lab Account", "address": "lab01@example.edu"}
    ]


def test_a_search_shorter_than_two_characters_asks_nothing(client: TestClient) -> None:
    assert client.get(PEOPLE, params={"q": " j "}).json() == {"people": []}


def test_a_refused_search_says_so(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    from cordware import graph

    class Expired:
        def search_users(self, prefix: str) -> list[graph.DirectoryUser]:
            raise graph.GraphError("unauthorized", 401)

    monkeypatch.setattr("utilityapps.mail_poc.routes.directory_for", lambda request: Expired())
    reply = client.get(PEOPLE, params={"q": "ja"})
    assert reply.status_code == 502
    assert reply.json()["kind"] == "unauthorized"


def test_the_search_is_super_admin_only(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(identity_settings, "fake_auth_super_admin", False)
    assert client.get(PEOPLE, params={"q": "ja"}).status_code == 403


TOKEN = "/utilities/mail-poc/token-check"
SCOPE = "/utilities/mail-poc/scope-check"
CSV = "/utilities/mail-poc/diagnostics.csv"


def test_the_token_check_shows_claims_never_the_token(client: TestClient) -> None:
    reply = client.post(TOKEN, headers=WRITE)
    data = reply.json()
    assert (data["ok"], data["credential"], data["roles"], data["mail_send"]) == (
        True,
        "fake",
        ["Mail.Send"],
        True,
    )
    assert "token" not in {k for k in data if k not in ("ok",)}
    page = client.get(PAGE).text
    assert "<td>check.token</td>" in page


def test_the_token_check_names_a_missing_setting(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    from cordware import app_mail

    def unconfigured() -> app_mail.AppSender:
        raise app_mail.AppMailError(
            "not_configured", step="config", missing="NOTIFICATIONS_MAILBOX"
        )

    monkeypatch.setattr("utilityapps.mail_poc.routes.app_mailer", unconfigured)
    data = client.post(TOKEN, headers=WRITE).json()
    assert (data["ok"], data["kind"], data["missing"]) == (
        False,
        "not_configured",
        "NOTIFICATIONS_MAILBOX",
    )


def test_the_scope_check_refused_is_the_pass(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    from cordware import app_mail

    made: list[app_mail.FakeAppMailer] = []

    def mailer() -> app_mail.FakeAppMailer:
        made.append(app_mail.FakeAppMailer())
        return made[-1]

    monkeypatch.setattr("utilityapps.mail_poc.routes.app_mailer", mailer)
    data = client.post(SCOPE, headers=WRITE).json()
    assert (data["verdict"], data["code"]) == ("refused", "ErrorAccessDenied")
    # The control went first, from the notifications mailbox, to the admin.
    ((control,),) = [m.sent for m in made]
    assert (control.to, control.subject) == (("admin@example.edu",), service.CONTROL_SUBJECT)


def test_the_scope_check_sent_is_the_failure(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    from cordware import app_mail

    tried: list[str] = []

    class Unscoped(app_mail.FakeAppMailer):
        def try_as(
            self,
            mailbox: str,
            message: app_mail.AppMessage,
            trace: app_mail.Trace = lambda step: None,
        ) -> app_mail.AppReceipt:
            tried.append(mailbox)
            return app_mail.AppReceipt(202, "graph-req-7", "client-7", 5)

    monkeypatch.setattr("utilityapps.mail_poc.routes.app_mailer", Unscoped)
    data = client.post(SCOPE, headers=WRITE).json()
    assert data == {"verdict": "not_scoped", "request_id": "graph-req-7"}
    assert tried == ["admin@example.edu"]  # the signed-in super-admin's own mailbox


@pytest.mark.parametrize("step", ["identity", "token"])
def test_a_403_before_graph_is_not_the_pass(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, step: str
) -> None:
    from cordware import app_mail

    class NoToken(app_mail.FakeAppMailer):
        def send_mail(
            self, message: app_mail.AppMessage, trace: app_mail.Trace = lambda step: None
        ) -> app_mail.AppReceipt:
            raise app_mail.AppMailError("forbidden", step=step, status=403)

    monkeypatch.setattr("utilityapps.mail_poc.routes.app_mailer", NoToken)
    assert client.post(SCOPE, headers=WRITE).json()["verdict"] == "error"


def test_the_scope_check_stops_when_the_control_does_not_go(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Codex on #4375: a refusal proves the scope only if a send as the
    notifications mailbox goes at the same check; a grant missing or
    revoked refuses the control too, and the try is never made."""
    from cordware import app_mail

    tried: list[str] = []

    class Revoked(app_mail.FakeAppMailer):
        def send_mail(
            self, message: app_mail.AppMessage, trace: app_mail.Trace = lambda step: None
        ) -> app_mail.AppReceipt:
            raise app_mail.AppMailError(
                "forbidden", step="send", status=403, code="ErrorAccessDenied", request_id="r-9"
            )

        def try_as(
            self,
            mailbox: str,
            message: app_mail.AppMessage,
            trace: app_mail.Trace = lambda step: None,
        ) -> app_mail.AppReceipt:
            tried.append(mailbox)
            return super().try_as(mailbox, message, trace)

    monkeypatch.setattr("utilityapps.mail_poc.routes.app_mailer", Revoked)
    data = client.post(SCOPE, headers=WRITE).json()
    assert (data["verdict"], data["code"], data["request_id"]) == (
        "no_grant",
        "ErrorAccessDenied",
        "r-9",
    )
    assert tried == []


class _ExchangeGranted:
    """A host mailer whose token carries no Mail.Send role, as a grant
    IT limited in Exchange leaves it (U5 rung 8)."""

    @staticmethod
    def make() -> type:
        from cordware import app_mail

        class ExchangeGranted(app_mail.FakeAppMailer):
            def token_info(self, trace: app_mail.Trace = lambda step: None) -> app_mail.TokenInfo:
                return app_mail.TokenInfo("fake", "app", "tenant", (), 0.0)

        return ExchangeGranted


def test_a_token_with_no_role_still_runs_the_scope_check(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """U5 rung 8: IT limited the grant in Exchange, so the token carries
    no Mail.Send role, yet the mailbox sends; the control going is the
    proof, and the refusal that follows is the pass."""
    monkeypatch.setattr("utilityapps.mail_poc.routes.app_mailer", _ExchangeGranted.make())
    data = client.post(SCOPE, headers=WRITE).json()
    assert (data["verdict"], data["code"]) == ("refused", "ErrorAccessDenied")


def test_a_token_with_no_role_is_logged_ok_and_noted(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """U5 rung 8: a grant limited in Exchange puts no role in the token,
    so the check is ok, the missing role noted."""
    from sqlalchemy import select

    from utilityapps import db
    from utilityapps.models import DiagnosticEvent

    monkeypatch.setattr("utilityapps.mail_poc.routes.app_mailer", _ExchangeGranted.make())
    data = client.post(TOKEN, headers=WRITE).json()
    assert (data["ok"], data["mail_send"], data["roles"]) == (True, False, [])
    session = db.new_session()
    try:
        (event,) = session.scalars(
            select(DiagnosticEvent).where(DiagnosticEvent.event == "check.token")
        )
        assert (event.outcome, event.code) == ("ok", "no_mail_send_role")
    finally:
        session.close()


def test_the_scope_check_as_the_mailbox_itself_is_logged(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    from cordware import app_mail

    monkeypatch.setattr(
        "utilityapps.mail_poc.routes.app_mailer",
        lambda: app_mail.FakeAppMailer("ADMIN@example.edu"),
    )
    assert client.post(SCOPE, headers=WRITE).json() == {"verdict": "same_mailbox"}
    assert "<td>check.scope</td>" in client.get(PAGE).text


def test_the_checks_take_the_page_s_header(client: TestClient) -> None:
    assert client.post(TOKEN).status_code == 403
    assert client.post(SCOPE).status_code == 403


def test_the_log_filters_by_event_and_downloads_without_addresses(client: TestClient) -> None:
    client.post(SENDS, json=message(), headers=WRITE)
    client.post(TOKEN, headers=WRITE)
    page = client.get(PAGE, params={"event": "check.token"}).text
    assert "<td>check.token</td>" in page and "<td>send.queued</td>" not in page
    assert '<option value="check.token" selected>' in page
    reply = client.get(CSV)
    assert reply.status_code == 200
    assert reply.headers["content-type"].startswith("text/csv")
    assert "attachment" in reply.headers["content-disposition"]
    lines = reply.text.strip().splitlines()
    assert lines[0].startswith("at_utc,event,outcome,status,code,request_id")
    assert any(",send.queued,ok," in line for line in lines)
    assert "ada@example.edu" not in reply.text and "Hello" not in reply.text


def test_an_unknown_event_filter_shows_everything(client: TestClient) -> None:
    client.post(TOKEN, headers=WRITE)
    assert "<td>check.token</td>" in client.get(PAGE, params={"event": "nope"}).text
