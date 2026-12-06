"""Sending mail as the notifications mailbox with no one signed in
(`cordware/spec/identity.md`, "Sending as the notifications mailbox";
Utilities segment U5, rung 2).

`graph.GraphMailer` sends as the signed-in user with their delegated
token, so nothing goes out unless someone is signed in. This module gets
an **app-only** token for the host's app registration, which holds
application `Mail.Send` limited to one mailbox, and sends as that
mailbox: `POST /v1.0/users/<mailbox>/sendMail`.

The host owns the token, as it owns the delegated one: an application
hands over a flat `AppMessage` and gets back an `AppReceipt` or an
`AppMailError`, never the token.

**Two credentials**, either enough (author, 2026-12-04):

- a client secret, `GRAPH_APP_CLIENT_SECRET` (a Key Vault reference on
  the App Service), used whenever it is set;
- otherwise the registration's federated identity credential, which
  trusts the Web App's user-assigned managed identity: the managed
  identity's token for `api://AzureADTokenExchange` is the client
  assertion.

**Every step can be traced.** Each call takes an optional `trace`
callback and hands it one `Step` per request made (or cache hit): what
happened, the HTTP status, the service's error code and the request IDs
IT needs to look a request up. A `Step` never carries a token, a secret,
a message body or an address. Utilities writes them to its diagnostics
log; the host keeps none.

**Never retried.** A `5xx` or a network failure may come after Graph
accepted the message, so a retry could send it twice; a `429` is
reported as throttled. The caller records the failure.
"""

from __future__ import annotations

import base64
import binascii
import http.client
import json
import logging
import os
import re
import threading
import time
import uuid
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any, Protocol, cast
from urllib.parse import quote, urlencode

from cordware.graph import (
    GRAPH_ROOT,
    PostTransport,
    Transport,
    urllib_post,
    urllib_transport,
)
from cordware.identity import fake_auth, is_local
from cordware.settings import AppMailSettings, IdentitySettings, app_mail_settings

log = logging.getLogger(__name__)

LOGIN_ROOT = "https://login.microsoftonline.com"
GRAPH_SCOPE = "https://graph.microsoft.com/.default"
#: The audience a managed identity's token must carry to stand in for
#: an app registration's credential (a federated identity credential).
EXCHANGE_AUDIENCE = "api://AzureADTokenExchange"
#: App Service's managed-identity endpoint API version.
IDENTITY_API_VERSION = "2019-08-01"
ASSERTION_TYPE = "urn:ietf:params:oauth:client-assertion-type:jwt-bearer"
#: A cached token is renewed this many seconds before it expires.
RENEW_MARGIN = 300.0
#: At most this many addressees in one message (segment U5).
MAX_TO = 10

_CODE = re.compile(r"[A-Za-z][A-Za-z0-9_.]{0,79}")
_ADDRESS = re.compile(r"[^@\s,;<>\"]+@[^@\s,;<>\"]+\.[^@\s,;<>\"]+")


def looks_like_address(value: str) -> bool:
    """A plain ``name@domain.tld``: no display name, no list."""
    return bool(_ADDRESS.fullmatch(value))


@dataclass(frozen=True)
class AppMessage:
    """One plain-text message from the notifications mailbox: up to ten
    addressees in *To*, and optionally *Cc*, *Bcc* and a *Reply-To*, as
    the delegated `graph.MailMessage` carries them (segment 14G Item 2:
    a scheduled invitation replies to its operator, and keeps the
    session's Cc and Bcc)."""

    to: tuple[str, ...]
    subject: str
    body: str
    cc: tuple[str, ...] = ()
    bcc: tuple[str, ...] = ()
    reply_to: str | None = None

    def __post_init__(self) -> None:
        if not self.to:
            raise ValueError("a message needs an addressee")
        if len(self.to) > MAX_TO:
            raise ValueError(f"at most {MAX_TO} addressees")


@dataclass(frozen=True)
class Step:
    """One request made (or a cached token used), for a diagnostics log.

    ``event`` is one of `EVENTS`; ``outcome`` is ``ok`` or ``failed``.
    ``code`` is the service's own error identifier (Graph's
    ``error.code``, the token endpoint's ``error``), never its message.
    """

    EVENTS = ("token.identity", "token.exchange", "token.cached", "mail.send", "mail.try_as")

    event: str
    outcome: str
    status: int | None = None
    code: str | None = None
    request_id: str | None = None
    client_request_id: str | None = None
    duration_ms: int | None = None
    #: Which credential: ``secret`` or ``managed_identity`` (token steps).
    credential: str | None = None
    #: How many addressees (send steps): a count, never an address.
    recipients: int | None = None


Trace = Callable[[Step], None]


def _ignore(_step: Step) -> None:
    return None


class AppMailError(Exception):
    """A token or a send that did not finish. ``kind`` is one of `KINDS`;
    the message carries no address, token or secret.

    ``not_configured`` names the missing setting in ``missing``.
    ``step`` is where it failed: ``config``, ``identity`` (the managed
    identity's token), ``token`` (the token endpoint) or ``send``."""

    KINDS = (
        "not_configured",
        "unauthorized",
        "forbidden",
        "throttled",
        "server",
        "network",
        "bad_response",
    )

    def __init__(
        self,
        kind: str,
        *,
        step: str,
        status: int | None = None,
        code: str | None = None,
        request_id: str | None = None,
        missing: str | None = None,
    ) -> None:
        assert kind in self.KINDS, kind
        detail = f"{kind} at {step}" + (f" ({status})" if status is not None else "")
        super().__init__(detail)
        self.kind = kind
        self.step = step
        self.status = status
        self.code = code
        self.request_id = request_id
        self.missing = missing

    @property
    def reason(self) -> str:
        """The kind, step, status, code or missing setting, for an admin."""
        extra = self.code or (f"set {self.missing}" if self.missing else "")
        return f"{self}{f' {extra}' if extra else ''}"


@dataclass(frozen=True)
class AppReceipt:
    """Graph's `202 Accepted`: queued for delivery, not delivered."""

    status: int
    request_id: str | None
    client_request_id: str
    duration_ms: int


@dataclass(frozen=True)
class TokenInfo:
    """What a token says about itself, read from its claims: never the
    token. ``roles`` holds ``Mail.Send`` for a grant made in Entra, and is
    empty for one IT limited in Exchange (RBAC for Applications), which
    is how Cordware's was made (Utilities U5 rung 8)."""

    credential: str
    app_id: str | None
    tenant_id: str | None
    roles: tuple[str, ...]
    expires_at: float
    cached: bool = False


@dataclass
class _Token:
    value: str
    info: TokenInfo


@dataclass(frozen=True)
class AppMailConfig:
    """The settings an app-only send needs, resolved once."""

    tenant_id: str
    client_id: str
    mailbox: str
    client_secret: str = field(default="", repr=False)
    mi_client_id: str = ""
    identity_endpoint: str = ""
    identity_header: str = field(default="", repr=False)

    @property
    def credential(self) -> str:
        return "secret" if self.client_secret else "managed_identity"

    def missing(self) -> str | None:
        """The first setting this configuration lacks, or none."""
        for name, value in (
            ("GRAPH_APP_TENANT_ID", self.tenant_id),
            ("GRAPH_APP_CLIENT_ID", self.client_id),
            ("NOTIFICATIONS_MAILBOX", self.mailbox),
        ):
            if not value:
                return name
        if self.client_secret:
            return None
        if not self.mi_client_id:
            return "GRAPH_APP_CLIENT_SECRET or GRAPH_APP_MI_CLIENT_ID"
        if not self.identity_endpoint or not self.identity_header:
            return "IDENTITY_ENDPOINT (the Web App's managed identity)"
        return None


def config_from(
    settings: AppMailSettings | None = None, environ: Mapping[str, str] | None = None
) -> AppMailConfig:
    """The configuration from the settings, and the managed-identity
    endpoint App Service puts in the environment."""
    s = settings or app_mail_settings
    env = os.environ if environ is None else environ
    return AppMailConfig(
        tenant_id=s.graph_app_tenant_id.strip(),
        client_id=s.graph_app_client_id.strip(),
        mailbox=s.notifications_mailbox.strip(),
        client_secret=s.graph_app_client_secret.get_secret_value().strip(),
        mi_client_id=s.graph_app_mi_client_id.strip(),
        identity_endpoint=env.get("IDENTITY_ENDPOINT", ""),
        identity_header=env.get("IDENTITY_HEADER", ""),
    )


def _header(headers: Mapping[str, str], name: str) -> str | None:
    for key, value in headers.items():
        if key.lower() == name:
            return value
    return None


def _code(body: bytes, *path: str) -> str | None:
    try:
        value: Any = json.loads(body)
        for key in path:
            value = value[key]
    except (ValueError, KeyError, TypeError):
        return None
    return value if isinstance(value, str) and _CODE.fullmatch(value) else None


def _kind(status: int) -> str:
    if status == 401:
        return "unauthorized"
    if status == 403:
        return "forbidden"
    if status == 429:
        return "throttled"
    if status >= 500:
        return "server"
    return "bad_response"


def _ms(start: float, clock: Callable[[], float]) -> int:
    return max(0, round((clock() - start) * 1000))


def claims_of(token: str) -> dict[str, Any]:
    """A JWT's payload, unverified: read for display, never trusted."""
    try:
        payload = token.split(".")[1]
        padded = payload + "=" * (-len(payload) % 4)
        claims: Any = json.loads(base64.urlsafe_b64decode(padded))
    except (IndexError, ValueError, binascii.Error):
        return {}
    return cast("dict[str, Any]", claims) if isinstance(claims, dict) else {}


def _logged(error: AppMailError) -> AppMailError:
    log.warning(
        "app mail failed: %s",
        error.reason,
        extra={
            "event": "app_mail.failed",
            "kind": error.kind,
            "step": error.step,
            "status": error.status,
            "code": error.code,
            "request_id": error.request_id,
        },
    )
    return error


class TokenSource:
    """An app-only Graph token for the registration, cached in memory
    until `RENEW_MARGIN` seconds before it expires."""

    def __init__(
        self,
        config: AppMailConfig,
        *,
        get: Transport = urllib_transport,
        post: PostTransport = urllib_post,
        clock: Callable[[], float] = time.time,
        timeout: float = 10.0,
    ) -> None:
        self._config = config
        self._get = get
        self._post = post
        self._clock = clock
        self._timeout = timeout
        self._lock = threading.Lock()
        self._token: _Token | None = None

    def token(self, trace: Trace = _ignore) -> _Token:
        missing = self._config.missing()
        if missing:
            raise _logged(AppMailError("not_configured", step="config", missing=missing))
        with self._lock:
            held = self._token
            if held is not None and held.info.expires_at - RENEW_MARGIN > self._clock():
                trace(Step("token.cached", "ok", credential=held.info.credential))
                return _Token(held.value, _cached(held.info))
            self._token = self._fetch(trace)
            return self._token

    def info(self, trace: Trace = _ignore) -> TokenInfo:
        """The token's claims, for a token check: never the token."""
        return self.token(trace).info

    def _fetch(self, trace: Trace) -> _Token:
        config = self._config
        form: dict[str, str] = {
            "client_id": config.client_id,
            "scope": GRAPH_SCOPE,
            "grant_type": "client_credentials",
        }
        if config.client_secret:
            form["client_secret"] = config.client_secret
        else:
            form["client_assertion_type"] = ASSERTION_TYPE
            form["client_assertion"] = self._assertion(trace)
        url = f"{LOGIN_ROOT}/{quote(config.tenant_id, safe='')}/oauth2/v2.0/token"
        request_id = str(uuid.uuid4())
        headers = {
            "Content-Type": "application/x-www-form-urlencoded",
            "Accept": "application/json",
            "client-request-id": request_id,
        }
        start = self._clock()
        try:
            reply = self._post(url, headers, urlencode(form).encode(), self._timeout)
        except (OSError, http.client.HTTPException):
            trace(
                Step(
                    "token.exchange",
                    "failed",
                    code="network",
                    client_request_id=request_id,
                    duration_ms=_ms(start, self._clock),
                    credential=config.credential,
                )
            )
            raise _logged(AppMailError("network", step="token")) from None
        server_id = _header(reply.headers, "x-ms-request-id")
        step = Step(
            "token.exchange",
            "ok",
            status=reply.status,
            request_id=server_id,
            client_request_id=request_id,
            duration_ms=_ms(start, self._clock),
            credential=config.credential,
        )
        if not 200 <= reply.status < 300:
            code = _code(reply.body, "error")
            trace(_failed(step, code))
            raise _logged(
                AppMailError(
                    _kind(reply.status),
                    step="token",
                    status=reply.status,
                    code=code,
                    request_id=server_id,
                )
            )
        try:
            answer = json.loads(reply.body)
            value = answer["access_token"]
            lifetime = float(answer.get("expires_in", 3600))
        except (ValueError, KeyError, TypeError):
            trace(_failed(step, "bad_body"))
            raise _logged(AppMailError("bad_response", step="token", status=reply.status)) from None
        if not isinstance(value, str) or not value:
            trace(_failed(step, "bad_body"))
            raise _logged(AppMailError("bad_response", step="token", status=reply.status))
        trace(step)
        claims = claims_of(value)
        roles = claims.get("roles")
        info = TokenInfo(
            credential=config.credential,
            app_id=_str(claims.get("appid") or claims.get("azp")),
            tenant_id=_str(claims.get("tid")),
            roles=_strings(roles),
            expires_at=self._clock() + lifetime,
        )
        return _Token(value, info)

    def _assertion(self, trace: Trace) -> str:
        """The managed identity's token for `EXCHANGE_AUDIENCE`."""
        config = self._config
        query = urlencode(
            {
                "api-version": IDENTITY_API_VERSION,
                "resource": EXCHANGE_AUDIENCE,
                "client_id": config.mi_client_id,
            }
        )
        start = self._clock()
        try:
            reply = self._get(
                f"{config.identity_endpoint}?{query}",
                {"X-IDENTITY-HEADER": config.identity_header, "Accept": "application/json"},
                self._timeout,
            )
        except (OSError, http.client.HTTPException):
            trace(
                Step(
                    "token.identity",
                    "failed",
                    code="network",
                    duration_ms=_ms(start, self._clock),
                    credential="managed_identity",
                )
            )
            raise _logged(AppMailError("network", step="identity")) from None
        step = Step(
            "token.identity",
            "ok",
            status=reply.status,
            request_id=_header(reply.headers, "x-ms-request-id"),
            duration_ms=_ms(start, self._clock),
            credential="managed_identity",
        )
        if not 200 <= reply.status < 300:
            code = _code(reply.body, "error") or _code(reply.body, "error", "code")
            trace(_failed(step, code))
            raise _logged(
                AppMailError(_kind(reply.status), step="identity", status=reply.status, code=code)
            )
        try:
            value = json.loads(reply.body)["access_token"]
        except (ValueError, KeyError, TypeError):
            value = None
        if not isinstance(value, str) or not value:
            trace(_failed(step, "bad_body"))
            raise _logged(AppMailError("bad_response", step="identity", status=reply.status))
        trace(step)
        return value


def _cached(info: TokenInfo) -> TokenInfo:
    return TokenInfo(
        info.credential, info.app_id, info.tenant_id, info.roles, info.expires_at, cached=True
    )


def _failed(step: Step, code: str | None) -> Step:
    return Step(
        step.event,
        "failed",
        step.status,
        code,
        step.request_id,
        step.client_request_id,
        step.duration_ms,
        step.credential,
        step.recipients,
    )


def _strings(value: object) -> tuple[str, ...]:
    if not isinstance(value, list):
        return ()
    return tuple(item for item in cast("list[object]", value) if isinstance(item, str))


def _str(value: object) -> str | None:
    return value if isinstance(value, str) else None


def send_mail_payload(message: AppMessage) -> dict[str, Any]:
    """The `sendMail` body: plain text, not saved to Sent Items; *Cc*,
    *Bcc* and *Reply-To* only when the message has them."""
    mail: dict[str, Any] = {
        "subject": message.subject,
        "body": {"contentType": "Text", "content": message.body},
        "toRecipients": [{"emailAddress": {"address": a}} for a in message.to],
    }
    if message.cc:
        mail["ccRecipients"] = [{"emailAddress": {"address": a}} for a in message.cc]
    if message.bcc:
        mail["bccRecipients"] = [{"emailAddress": {"address": a}} for a in message.bcc]
    if message.reply_to:
        mail["replyTo"] = [{"emailAddress": {"address": message.reply_to}}]
    return {"message": mail, "saveToSentItems": False}


class AppSender(Protocol):
    """What an application holds: send, the scope check, the token
    check. `AppMailer` deployed, `FakeAppMailer` under fake auth."""

    @property
    def mailbox(self) -> str: ...

    def send_mail(self, message: AppMessage, trace: Trace = ...) -> AppReceipt: ...

    def try_as(self, mailbox: str, message: AppMessage, trace: Trace = ...) -> AppReceipt: ...

    def token_info(self, trace: Trace = ...) -> TokenInfo: ...


class AppMailer:
    """`POST /v1.0/users/<mailbox>/sendMail` with an app-only token."""

    def __init__(
        self,
        source: TokenSource,
        mailbox: str,
        *,
        transport: PostTransport = urllib_post,
        clock: Callable[[], float] = time.time,
        timeout: float = 20.0,
    ) -> None:
        self._source = source
        self._mailbox = mailbox
        self._transport = transport
        self._clock = clock
        self._timeout = timeout

    @property
    def mailbox(self) -> str:
        return self._mailbox

    def send_mail(self, message: AppMessage, trace: Trace = _ignore) -> AppReceipt:
        """Send ``message`` as the notifications mailbox."""
        return self._send(self._mailbox, message, "mail.send", trace)

    def try_as(self, mailbox: str, message: AppMessage, trace: Trace = _ignore) -> AppReceipt:
        """The scope check's one call: send ``message`` as ``mailbox``,
        which the grant should refuse (`403`). Only the scope check
        calls this."""
        return self._send(mailbox, message, "mail.try_as", trace)

    def token_info(self, trace: Trace = _ignore) -> TokenInfo:
        return self._source.info(trace)

    def _send(self, mailbox: str, message: AppMessage, event: str, trace: Trace) -> AppReceipt:
        token = self._source.token(trace)
        request_id = str(uuid.uuid4())
        headers = {
            "Authorization": f"Bearer {token.value}",
            "Content-Type": "application/json",
            "Accept": "application/json",
            "client-request-id": request_id,
            "return-client-request-id": "true",
        }
        url = f"{GRAPH_ROOT}/users/{quote(mailbox, safe='@')}/sendMail"
        body = json.dumps(send_mail_payload(message)).encode()
        start = self._clock()
        try:
            reply = self._transport(url, headers, body, self._timeout)
        except (OSError, http.client.HTTPException):
            trace(
                Step(
                    event,
                    "failed",
                    code="network",
                    client_request_id=request_id,
                    duration_ms=_ms(start, self._clock),
                    recipients=len(message.to),
                )
            )
            raise _logged(AppMailError("network", step="send")) from None
        server_id = _header(reply.headers, "request-id")
        step = Step(
            event,
            "ok",
            status=reply.status,
            request_id=server_id,
            client_request_id=request_id,
            duration_ms=_ms(start, self._clock),
            recipients=len(message.to),
        )
        if not 200 <= reply.status < 300:
            code = _code(reply.body, "error", "code")
            trace(_failed(step, code))
            raise _logged(
                AppMailError(
                    _kind(reply.status),
                    step="send",
                    status=reply.status,
                    code=code,
                    request_id=server_id,
                )
            )
        trace(step)
        return AppReceipt(reply.status, server_id, request_id, step.duration_ms or 0)


class FakeAppMailer:
    """Fake auth's app-only mailer (a local run only): nothing leaves the
    machine. Sends are kept on `sent`; the scope check is refused as the
    real grant should refuse it, and the token check returns fixed
    claims."""

    FAKE_APP_ID = "00000000-0000-4000-8000-00000000a11c"

    def __init__(self, mailbox: str = "notifications@example.edu") -> None:
        self._mailbox = mailbox
        self.sent: list[AppMessage] = []

    @property
    def mailbox(self) -> str:
        return self._mailbox

    def send_mail(self, message: AppMessage, trace: Trace = _ignore) -> AppReceipt:
        request_id = str(uuid.uuid4())
        trace(Step("token.cached", "ok", credential="fake"))
        self.sent.append(message)
        trace(
            Step(
                "mail.send",
                "ok",
                status=202,
                request_id="fake-" + request_id[:8],
                client_request_id=request_id,
                duration_ms=0,
                recipients=len(message.to),
            )
        )
        log.info(
            "fake app send (nothing sent) to %d recipient(s)",
            len(message.to),
            extra={"event": "app_mail.fake_send", "recipients": len(message.to)},
        )
        return AppReceipt(202, "fake-" + request_id[:8], request_id, 0)

    def try_as(self, mailbox: str, message: AppMessage, trace: Trace = _ignore) -> AppReceipt:
        request_id = str(uuid.uuid4())
        trace(
            Step(
                "mail.try_as",
                "failed",
                status=403,
                code="ErrorAccessDenied",
                request_id="fake-" + request_id[:8],
                client_request_id=request_id,
                duration_ms=0,
                recipients=len(message.to),
            )
        )
        raise AppMailError(
            "forbidden",
            step="send",
            status=403,
            code="ErrorAccessDenied",
            request_id="fake-" + request_id[:8],
        )

    def token_info(self, trace: Trace = _ignore) -> TokenInfo:
        trace(Step("token.exchange", "ok", status=200, credential="fake", duration_ms=0))
        return TokenInfo(
            "fake", self.FAKE_APP_ID, "local-tenant", ("Mail.Send",), time.time() + 3600
        )


_SOURCES: dict[AppMailConfig, TokenSource] = {}
_SOURCES_LOCK = threading.Lock()


def app_mailer(
    settings: IdentitySettings | None = None,
    mail_settings: AppMailSettings | None = None,
    environ: Mapping[str, str] | None = None,
) -> AppSender:
    """The app-only mailer: `FakeAppMailer` on a local run with fake auth
    on, else `AppMailer`, sharing one cached token per configuration.
    A missing setting raises `AppMailError("not_configured")` naming it."""
    if is_local(settings) and fake_auth(settings).enabled:
        return FakeAppMailer()
    config = config_from(mail_settings, environ)
    missing = config.missing()
    if missing:
        raise _logged(AppMailError("not_configured", step="config", missing=missing))
    with _SOURCES_LOCK:
        source = _SOURCES.get(config)
        if source is None:
            source = _SOURCES[config] = TokenSource(config)
    return AppMailer(source, config.mailbox)
