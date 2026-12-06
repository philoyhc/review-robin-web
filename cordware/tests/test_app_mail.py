"""The host's app-only mailer (`cordware/app_mail.py`, Utilities segment
U5 rung 2): the token by client secret or by managed identity, the
cache, the send as the notifications mailbox, the scope check's call,
what each failure becomes, and what a trace step may carry. No test
touches the network: every transport is injected."""

from __future__ import annotations

import base64
import json
import logging
from urllib.parse import parse_qs, urlsplit

import pytest

from cordware import app_mail
from cordware.app_mail import (
    AppMailConfig,
    AppMailer,
    AppMailError,
    AppMessage,
    FakeAppMailer,
    Step,
    TokenSource,
)
from cordware.graph import GRAPH_ROOT, Response
from cordware.settings import AppMailSettings, IdentitySettings

TENANT = "tenant-1"
CLIENT = "client-1"
MAILBOX = "notify@example.edu"
SECRET = "s3cret-value"
MI_TOKEN = "mi.assertion.token"


def jwt(claims: dict[str, object]) -> str:
    def part(value: dict[str, object]) -> str:
        return base64.urlsafe_b64encode(json.dumps(value).encode()).decode().rstrip("=")

    return f"{part({'alg': 'none'})}.{part(claims)}.sig"


APP_TOKEN = jwt({"appid": CLIENT, "tid": TENANT, "roles": ["Mail.Send"]})


def token_reply(value: str = APP_TOKEN, lifetime: int = 3599) -> Response:
    body = json.dumps({"access_token": value, "expires_in": lifetime}).encode()
    return Response(200, {"x-ms-request-id": "login-req-1"}, body)


class Script:
    """A transport answering from a list, recording each request."""

    def __init__(self, *replies: Response | Exception) -> None:
        self.replies = list(replies)
        self.calls: list[tuple[str, dict[str, str], bytes | None]] = []

    def post(self, url: str, headers, body: bytes, timeout: float) -> Response:
        self.calls.append((url, dict(headers), body))
        return self._next()

    def get(self, url: str, headers, timeout: float) -> Response:
        self.calls.append((url, dict(headers), None))
        return self._next()

    def _next(self) -> Response:
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


class Clock:
    def __init__(self) -> None:
        self.now = 1_000_000.0

    def __call__(self) -> float:
        return self.now


def secret_config() -> AppMailConfig:
    return AppMailConfig(TENANT, CLIENT, MAILBOX, client_secret=SECRET)


def mi_config() -> AppMailConfig:
    return AppMailConfig(
        TENANT,
        CLIENT,
        MAILBOX,
        mi_client_id="mi-client-1",
        identity_endpoint="http://127.0.0.1:41000/msi/token",
        identity_header="id-header",
    )


def source(config: AppMailConfig, script: Script, clock: Clock | None = None) -> TokenSource:
    return TokenSource(config, get=script.get, post=script.post, clock=clock or Clock())


MESSAGE = AppMessage(to=("a@example.edu", "b@example.edu"), subject="Hello", body="Line 1\nLine 2")


def test_a_secret_is_one_client_credentials_post() -> None:
    script = Script(token_reply())
    steps: list[Step] = []
    info = source(secret_config(), script).info(steps.append)
    ((url, headers, body),) = script.calls
    assert url == f"https://login.microsoftonline.com/{TENANT}/oauth2/v2.0/token"
    assert body is not None
    form = parse_qs(body.decode())
    assert form == {
        "client_id": [CLIENT],
        "scope": ["https://graph.microsoft.com/.default"],
        "grant_type": ["client_credentials"],
        "client_secret": [SECRET],
    }
    assert headers["client-request-id"]
    assert (info.credential, info.app_id, info.tenant_id, info.roles) == (
        "secret",
        CLIENT,
        TENANT,
        ("Mail.Send",),
    )
    (step,) = steps
    assert (step.event, step.outcome, step.status, step.request_id, step.credential) == (
        "token.exchange",
        "ok",
        200,
        "login-req-1",
        "secret",
    )


def test_the_managed_identity_s_token_is_the_client_assertion() -> None:
    script = Script(
        Response(200, {}, json.dumps({"access_token": MI_TOKEN}).encode()), token_reply()
    )
    steps: list[Step] = []
    info = source(mi_config(), script).info(steps.append)
    (mi_url, mi_headers, _), (_, _, body) = script.calls
    parts = urlsplit(mi_url)
    assert parts.path == "/msi/token"
    assert parse_qs(parts.query) == {
        "api-version": ["2019-08-01"],
        "resource": ["api://AzureADTokenExchange"],
        "client_id": ["mi-client-1"],
    }
    assert mi_headers["X-IDENTITY-HEADER"] == "id-header"
    assert body is not None
    form = parse_qs(body.decode())
    assert form["client_assertion"] == [MI_TOKEN]
    assert form["client_assertion_type"] == [
        "urn:ietf:params:oauth:client-assertion-type:jwt-bearer"
    ]
    assert "client_secret" not in form
    assert info.credential == "managed_identity"
    assert [s.event for s in steps] == ["token.identity", "token.exchange"]


def test_a_secret_wins_when_both_are_set() -> None:
    config = AppMailConfig(TENANT, CLIENT, MAILBOX, client_secret=SECRET, mi_client_id="mi")
    script = Script(token_reply())
    assert source(config, script).info().credential == "secret"
    assert len(script.calls) == 1


def test_the_token_is_cached_until_five_minutes_before_it_expires() -> None:
    clock = Clock()
    script = Script(token_reply(lifetime=3600), token_reply(lifetime=3600))
    tokens = source(secret_config(), script, clock)
    tokens.info()
    clock.now += 3600 - 301
    steps: list[Step] = []
    assert tokens.info(steps.append).cached
    assert [s.event for s in steps] == ["token.cached"]
    assert len(script.calls) == 1
    clock.now += 2
    assert not tokens.info().cached
    assert len(script.calls) == 2


@pytest.mark.parametrize(
    ("config", "missing"),
    [
        (AppMailConfig("", CLIENT, MAILBOX, client_secret=SECRET), "GRAPH_APP_TENANT_ID"),
        (AppMailConfig(TENANT, "", MAILBOX, client_secret=SECRET), "GRAPH_APP_CLIENT_ID"),
        (AppMailConfig(TENANT, CLIENT, "", client_secret=SECRET), "NOTIFICATIONS_MAILBOX"),
        (
            AppMailConfig(TENANT, CLIENT, MAILBOX),
            "GRAPH_APP_CLIENT_SECRET or GRAPH_APP_MI_CLIENT_ID",
        ),
        (
            AppMailConfig(TENANT, CLIENT, MAILBOX, mi_client_id="mi"),
            "IDENTITY_ENDPOINT (the Web App's managed identity)",
        ),
    ],
)
def test_a_missing_setting_is_named(config: AppMailConfig, missing: str) -> None:
    script = Script()
    with pytest.raises(AppMailError) as caught:
        source(config, script).info()
    assert (caught.value.kind, caught.value.step, caught.value.missing) == (
        "not_configured",
        "config",
        missing,
    )
    assert script.calls == []


def test_a_refused_exchange_names_the_endpoint_s_error_and_never_the_secret(
    caplog: pytest.LogCaptureFixture,
) -> None:
    body = json.dumps(
        {"error": "invalid_client", "error_description": f"bad secret {SECRET}"}
    ).encode()
    script = Script(Response(401, {"x-ms-request-id": "login-req-9"}, body))
    steps: list[Step] = []
    with caplog.at_level(logging.WARNING), pytest.raises(AppMailError) as caught:
        source(secret_config(), script).info(steps.append)
    error = caught.value
    assert (error.kind, error.step, error.status, error.code, error.request_id) == (
        "unauthorized",
        "token",
        401,
        "invalid_client",
        "login-req-9",
    )
    assert (steps[0].outcome, steps[0].code) == ("failed", "invalid_client")
    assert SECRET not in caplog.text
    assert SECRET not in repr(steps) and SECRET not in str(error)


def test_a_failed_managed_identity_stops_before_the_exchange() -> None:
    script = Script(Response(400, {}, b'{"error":"invalid_request"}'))
    with pytest.raises(AppMailError) as caught:
        source(mi_config(), script).info()
    assert (caught.value.step, caught.value.kind, caught.value.code) == (
        "identity",
        "bad_response",
        "invalid_request",
    )
    assert len(script.calls) == 1


def test_an_unreachable_token_endpoint_is_network() -> None:
    script = Script(OSError("reset"))
    steps: list[Step] = []
    with pytest.raises(AppMailError) as caught:
        source(secret_config(), script).info(steps.append)
    assert (caught.value.kind, caught.value.step) == ("network", "token")
    assert (steps[0].event, steps[0].outcome, steps[0].code) == (
        "token.exchange",
        "failed",
        "network",
    )


def mailer(script: Script) -> AppMailer:
    return AppMailer(source(secret_config(), script), MAILBOX, transport=script.post, clock=Clock())


def test_a_send_posts_as_the_mailbox_with_every_addressee_in_to() -> None:
    script = Script(token_reply(), Response(202, {"request-id": "graph-req-1"}, b""))
    steps: list[Step] = []
    receipt = mailer(script).send_mail(MESSAGE, steps.append)
    url, headers, body = script.calls[1]
    assert url == f"{GRAPH_ROOT}/users/{MAILBOX}/sendMail"
    assert headers["Authorization"] == f"Bearer {APP_TOKEN}"
    assert headers["client-request-id"] == receipt.client_request_id
    assert body is not None
    assert json.loads(body) == {
        "message": {
            "subject": "Hello",
            "body": {"contentType": "Text", "content": "Line 1\nLine 2"},
            "toRecipients": [
                {"emailAddress": {"address": "a@example.edu"}},
                {"emailAddress": {"address": "b@example.edu"}},
            ],
        },
        "saveToSentItems": False,
    }
    assert (receipt.status, receipt.request_id) == (202, "graph-req-1")
    send = steps[-1]
    assert (send.event, send.outcome, send.status, send.request_id, send.recipients) == (
        "mail.send",
        "ok",
        202,
        "graph-req-1",
        2,
    )


@pytest.mark.parametrize(
    ("status", "kind"),
    [
        (401, "unauthorized"),
        (403, "forbidden"),
        (429, "throttled"),
        (503, "server"),
        (400, "bad_response"),
    ],
)
def test_a_failed_send_is_raised_once_never_retried(status: int, kind: str) -> None:
    body = json.dumps({"error": {"code": "ErrorAccessDenied", "message": "a@example.edu"}}).encode()
    script = Script(token_reply(), Response(status, {"request-id": "graph-req-2"}, body))
    steps: list[Step] = []
    with pytest.raises(AppMailError) as caught:
        mailer(script).send_mail(MESSAGE, steps.append)
    assert (caught.value.kind, caught.value.step, caught.value.code, caught.value.request_id) == (
        kind,
        "send",
        "ErrorAccessDenied",
        "graph-req-2",
    )
    assert len(script.calls) == 2
    assert (steps[-1].outcome, steps[-1].code) == ("failed", "ErrorAccessDenied")


def test_a_network_failure_on_send_is_not_retried() -> None:
    script = Script(token_reply(), OSError("reset"))
    with pytest.raises(AppMailError) as caught:
        mailer(script).send_mail(MESSAGE)
    assert (caught.value.kind, caught.value.step) == ("network", "send")
    assert len(script.calls) == 2


def test_the_scope_check_posts_as_the_other_mailbox() -> None:
    script = Script(token_reply(), Response(403, {}, b'{"error":{"code":"ErrorAccessDenied"}}'))
    steps: list[Step] = []
    with pytest.raises(AppMailError) as caught:
        mailer(script).try_as("someone.else@example.edu", MESSAGE, steps.append)
    assert script.calls[1][0] == f"{GRAPH_ROOT}/users/someone.else@example.edu/sendMail"
    assert caught.value.kind == "forbidden"
    assert steps[-1].event == "mail.try_as"


def test_a_step_never_carries_a_token_an_address_or_a_body() -> None:
    script = Script(token_reply(), Response(202, {"request-id": "r"}, b""))
    steps: list[Step] = []
    mailer(script).send_mail(MESSAGE, steps.append)
    text = repr(steps)
    for secret in (APP_TOKEN, SECRET, "a@example.edu", MAILBOX, "Line 1", "Hello"):
        assert secret not in text


def test_a_message_has_one_to_ten_addressees() -> None:
    with pytest.raises(ValueError):
        AppMessage(to=(), subject="s", body="b")
    with pytest.raises(ValueError):
        AppMessage(to=tuple(f"p{i}@example.edu" for i in range(11)), subject="s", body="b")
    assert (
        len(AppMessage(to=tuple(f"p{i}@example.edu" for i in range(10)), subject="s", body="b").to)
        == 10
    )


@pytest.mark.parametrize(
    ("value", "ok"),
    [
        ("a@example.edu", True),
        ("first.last@dept.nus.edu.sg", True),
        ("no-at.example.edu", False),
        ("a@b", False),
        ("Name <a@example.edu>", False),
        ("a@example.edu, b@example.edu", False),
    ],
)
def test_an_address_is_plain(value: str, ok: bool) -> None:
    assert app_mail.looks_like_address(value) is ok


def local_fake() -> IdentitySettings:
    return IdentitySettings(app_env="local", allow_fake_auth=True, _env_file=None)  # pyright: ignore[reportCallIssue]  -- pydantic-settings init kwarg


def deployed() -> IdentitySettings:
    return IdentitySettings(app_env="production", allow_fake_auth=False, _env_file=None)  # pyright: ignore[reportCallIssue]  -- pydantic-settings init kwarg


def mail_settings(**values: str) -> AppMailSettings:
    return AppMailSettings(_env_file=None, **values)  # pyright: ignore[reportCallIssue]  -- pydantic-settings init kwarg


def test_fake_auth_gets_the_fake_mailer_which_sends_nothing() -> None:
    sender = app_mail.app_mailer(local_fake(), mail_settings())
    assert isinstance(sender, FakeAppMailer)
    steps: list[Step] = []
    sender.send_mail(MESSAGE, steps.append)
    assert sender.sent == [MESSAGE]
    with pytest.raises(AppMailError) as caught:
        sender.try_as("x@example.edu", MESSAGE, steps.append)
    assert (caught.value.kind, caught.value.code) == ("forbidden", "ErrorAccessDenied")
    assert sender.token_info().roles == ("Mail.Send",)


def test_deployed_without_settings_is_not_configured() -> None:
    with pytest.raises(AppMailError) as caught:
        app_mail.app_mailer(deployed(), mail_settings(), environ={})
    assert caught.value.kind == "not_configured"


def test_deployed_with_settings_gets_the_real_mailer_sharing_one_source() -> None:
    values = {
        "graph_app_tenant_id": TENANT,
        "graph_app_client_id": CLIENT,
        "notifications_mailbox": MAILBOX,
        "graph_app_client_secret": SECRET,
    }
    first = app_mail.app_mailer(deployed(), mail_settings(**values), environ={})
    second = app_mail.app_mailer(deployed(), mail_settings(**values), environ={})
    assert isinstance(first, AppMailer) and isinstance(second, AppMailer)
    assert first.mailbox == MAILBOX
    assert first._source is second._source  # pyright: ignore[reportPrivateUsage]  -- one cached token per configuration
    assert SECRET not in repr(app_mail.config_from(mail_settings(**values), {}))


def test_the_payload_carries_cc_bcc_and_reply_to_only_when_given() -> None:
    """14G Item 2 rung 1: a scheduled invitation replies to its operator
    and keeps the session's Cc and Bcc."""
    from cordware.app_mail import send_mail_payload

    bare = send_mail_payload(MESSAGE)["message"]
    assert "ccRecipients" not in bare and "bccRecipients" not in bare and "replyTo" not in bare
    full = send_mail_payload(
        AppMessage(
            to=("a@example.edu",),
            subject="s",
            body="b",
            cc=("c@example.edu",),
            bcc=("d@example.edu", "e@example.edu"),
            reply_to="operator@example.edu",
        )
    )
    mail = full["message"]
    assert mail["ccRecipients"] == [{"emailAddress": {"address": "c@example.edu"}}]
    assert [r["emailAddress"]["address"] for r in mail["bccRecipients"]] == [
        "d@example.edu",
        "e@example.edu",
    ]
    assert mail["replyTo"] == [{"emailAddress": {"address": "operator@example.edu"}}]
    assert full["saveToSentItems"] is False
