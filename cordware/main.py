"""The assembled entry point: `cordware.main:app`.

`create_app()` builds the host once. It registers the host's own
`/health` first, then mounts each application named by `CORDWARE_APPS`
from `REGISTRY`. Unset mounts every registered application; empty mounts
none, which runs the host alone (v0.8 §3, "The independence
requirement").

An application is imported only through its registry entry's factory
path, at mount time, so this module names no application package.
"""

from __future__ import annotations

import importlib
import ipaddress
import logging
import re
from collections.abc import AsyncGenerator, Callable, Mapping, Sequence
from contextlib import AsyncExitStack, asynccontextmanager
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlsplit

from fastapi import FastAPI
from fastapi.exception_handlers import http_exception_handler
from pydantic_settings import BaseSettings, SettingsConfigDict
from starlette.exceptions import HTTPException
from starlette.middleware.gzip import GZipMiddleware
from starlette.requests import Request
from starlette.responses import PlainTextResponse, RedirectResponse, Response
from starlette.types import ASGIApp, Receive, Scope, Send

from cordware.identity import (
    FAKE_AS_COOKIE,
    SWITCH_PATH,
    Identity,
    alternates,
    is_local,
    missing_header_count,
    super_admin_configured,
    switch_allowed,
)
from cordware.logging import configure_logging
from cordware.settings import IdentitySettings, identity_settings
from cordware.web import app_icons
from cordware.web.landing import LandingLink, add_landing_page

log = logging.getLogger("cordware")


@dataclass(frozen=True)
class AppEntry:
    """One mountable application: where it mounts, how to build it, and
    the logger-name prefix it logs under.

    ``factory`` is a ``"module:attribute"`` path to a zero-argument
    callable returning a complete ASGI application. Records from
    ``logger`` and its children are stamped with the application's
    name. ``title`` is how the host's landing page names it; empty, the
    page uses the registry name. ``icon`` is the favicon the landing page
    draws before that name (`cordware/web/app_icons.py`); empty, none.
    ``blurb`` is the line of copy the landing page's card shows beneath it.
    Both are presentation, not identity, so two entries differing only in
    them are equal.

    ``shown_to`` is a ``"module:attribute"`` path to a callable taking the
    viewer's ``Identity`` (or None) and saying whether the landing page
    shows this application's card: an application whose pages answer only
    some people names its own gate, so a card never leads to a 404
    (author, 2026-12-07). Empty, the card shows to everyone. A string, as
    ``factory`` is, so the host imports no application."""

    path: str
    factory: str
    logger: str
    title: str = ""
    icon: str = field(default="", compare=False)
    blurb: str = field(default="", compare=False)
    shown_to: str = field(default="", compare=False)


# RRW mounts at `/reviewrobin` (segment 21D; v0.8 §3), Apply Desk at
# `/applydesk` (Apply Desk segment AD1), the two Residential applications
# at `/residentialops` and `/supportlogs` (Residential segment 1A),
# Utilities at `/utilities` (Utilities segment U1). Constants, not
# settings, so no configuration can move one by accident.
#
# The order is the landing page's (author, 2026-12-07): Review Robin,
# Apply Desk, Utilities, then the two Residential applications, so they
# share the cards' second row. The landing page follows this order
# whatever `CORDWARE_APPS` lists. A new application takes a place chosen
# for it here, not the end by default.
REGISTRY: Mapping[str, AppEntry] = {
    "reviewrobin": AppEntry(
        path="/reviewrobin",
        factory="app.main:create_app",
        logger="app",
        title="Review Robin",
        icon=app_icons.REVIEW_ROBIN,
        blurb="Peer and panel reviews: set up a session, invite reviewers, collect their"
        " ratings and share the results.",
    ),
    "applydesk": AppEntry(
        path="/applydesk",
        factory="applydesk.main:create_app",
        logger="applydesk",
        title="Apply Desk",
        icon=app_icons.APPLYDESK,
        blurb="Applications from invitation to decision: forms, dossiers, eligibility, and"
        " the hand-off to review.",
    ),
    "utilities": AppEntry(
        path="/utilities",
        factory="utilityapps.main:create_app",
        logger="utilityapps",
        title="Cordware Utilities",
        icon=app_icons.UTILITIES,
        blurb="Small tools for administrators and testers: address checks, mark"
        " calibration, and more.",
    ),
    "residentialops": AppEntry(
        path="/residentialops",
        factory="residentialapps.residentialops.main:create_app",
        logger="residentialapps.residentialops",
        title="Residential Operations",
        icon=app_icons.RESIDENTIAL_OPERATIONS,
        blurb="Day-to-day operations for the residential colleges and halls.",
        shown_to="residentialapps.web.pages:landing_shows_residentialops",
    ),
    "supportlogs": AppEntry(
        path="/supportlogs",
        factory="residentialapps.supportlogs.main:create_app",
        logger="residentialapps.supportlogs",
        title="Support Logs",
        icon=app_icons.SUPPORT_LOGS,
        blurb="A residential Unit's log of student support, kept by the team that holds it.",
        shown_to="residentialapps.web.pages:landing_shows_supportlogs",
    ),
}


class CordwareSettings(BaseSettings):
    """The host's own settings, read from the repository-root `.env`; a
    shell value overrides the file (v0.8 §3)."""

    cordware_apps: str | None = None
    cordware_public_origin: str | None = None
    log_level: str = "INFO"

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


def parse_apps(raw: str | None, registry: Mapping[str, AppEntry]) -> tuple[str, ...]:
    """The application names a `CORDWARE_APPS` value selects.

    ``None`` (unset) selects every registered application; an empty or
    blank value selects none. Names are comma-separated, trimmed and
    matched exactly. An unknown or repeated name is refused, naming it."""
    if raw is None:
        return tuple(registry)
    names = [name.strip() for name in raw.split(",") if name.strip()]
    unknown = [name for name in names if name not in registry]
    if unknown:
        raise ValueError(
            f"CORDWARE_APPS names unknown application(s) {', '.join(unknown)}; "
            f"registered: {', '.join(registry)}"
        )
    repeated = sorted({name for name in names if names.count(name) > 1})
    if repeated:
        raise ValueError(f"CORDWARE_APPS repeats {', '.join(repeated)}")
    return tuple(names)


@dataclass(frozen=True)
class PublicOrigin:
    """The address users reach the host at: `scheme://netloc`."""

    scheme: str
    host: str
    port: int
    netloc: str


_DEFAULT_PORTS = {"http": 80, "https": 443}
_DNS_NAME = re.compile(r"[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)*")


def _valid_host(host: str) -> bool:
    """An ASCII DNS name or an IP literal: nothing a `Host` header can't carry."""
    try:
        ipaddress.ip_address(host)
    except ValueError:
        return _DNS_NAME.fullmatch(host) is not None
    return True


def parse_public_origin(raw: str | None, *, local: bool) -> PublicOrigin | None:
    """The origin a `CORDWARE_PUBLIC_ORIGIN` value names (segment 21E).

    Unset or blank is ``None``. Otherwise the value must be
    ``http(s)://host[:port]``, with nothing after the host but an
    optional ``/``; ``http`` only at `APP_ENV=local`. Anything else
    raises `ValueError` naming the setting."""
    if raw is None or not raw.strip():
        return None
    value = raw.strip()

    def refuse(reason: str) -> ValueError:
        return ValueError(f"CORDWARE_PUBLIC_ORIGIN={value!r}: {reason}")

    parts = urlsplit(value)
    scheme = parts.scheme.lower()
    if scheme not in _DEFAULT_PORTS:
        raise refuse("must start with https:// (or http:// at APP_ENV=local)")
    if scheme == "http" and not local:
        raise refuse("http is allowed only at APP_ENV=local")
    if parts.username is not None or parts.password is not None:
        raise refuse("must not carry user info")
    if parts.path not in ("", "/") or parts.query or parts.fragment or value.endswith(("?", "#")):
        raise refuse("must be an origin alone, with no path, query or fragment")
    try:
        port = parts.port
    except ValueError:
        raise refuse("has an invalid port") from None
    host = parts.hostname
    if not host:
        raise refuse("has no host")
    if not _valid_host(host):
        raise refuse("host must be an ASCII DNS name or an IP address")
    if port is not None and not 1 <= port <= 65535:
        raise refuse("has an invalid port")
    port = port or _DEFAULT_PORTS[scheme]
    # Rebuilt rather than copied, so a default port is dropped and the
    # header carries only what was checked.
    netloc = f"[{host}]" if ":" in host else host
    if port != _DEFAULT_PORTS[scheme]:
        netloc += f":{port}"
    return PublicOrigin(scheme=scheme, host=host, port=port, netloc=netloc)


def public_base_url(origin: PublicOrigin | None, mount_path: str) -> str | None:
    """The absolute URL a mounted application is served from, such as
    ``https://cordware.nus.edu.sg/reviewrobin``, with no trailing slash;
    ``None`` when no public origin is set."""
    if origin is None:
        return None
    return f"{origin.scheme}://{origin.netloc}{mount_path.rstrip('/')}"


#: Bodies smaller than this go out as they are: compressing them saves
#: less than the header costs.
GZIP_MINIMUM_SIZE = 1000
#: zlib's default level: most of level 9's saving at a fraction of its CPU.
GZIP_LEVEL = 6


class PublicOriginMiddleware:
    """Rewrites each HTTP request's scheme, server and `Host` header to
    the public origin, so every URL built from the request names it
    (segment 21E). No forwarded header is read; every other header, path
    and `root_path` pass through as sent."""

    def __init__(self, app: ASGIApp, origin: PublicOrigin) -> None:
        self.app = app
        self.origin = origin
        self.host_header = (b"host", origin.netloc.encode("latin-1"))

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http":
            scope = {
                **scope,
                "scheme": self.origin.scheme,
                "server": (self.origin.host, self.origin.port),
                "headers": [
                    *(item for item in scope["headers"] if item[0] != b"host"),
                    self.host_header,
                ],
            }
        await self.app(scope, receive, send)


def _load_factory(path: str) -> Callable[[], ASGIApp]:
    module_name, _, attribute = path.partition(":")
    return getattr(importlib.import_module(module_name), attribute)


def _load_check(path: str) -> Callable[[Identity | None], bool]:
    """A registry entry's landing-page check, by its ``"module:attribute"``
    path (imported as its factory is, so the host imports no application)."""
    module, _, attribute = path.partition(":")
    return getattr(importlib.import_module(module), attribute)


def _log_startup_failure(name: str) -> None:
    log.exception(
        "mounted application failed to start",
        extra={"event": "host.app_startup_failed", "app": name},
    )


def _build(name: str, entry: AppEntry) -> ASGIApp:
    try:
        return _load_factory(entry.factory)()
    except Exception:
        _log_startup_failure(name)
        raise


#: A path segment that looks like a credential: a long run of URL-safe
#: token characters (an invite token is 43). Masked before a path is
#: logged, since a path outside every mount is most likely an
#: application URL that lost its prefix, and those carry tokens.
_OPAQUE_SEGMENT = re.compile(r"^[A-Za-z0-9_-]{20,}$")


def _loggable_path(path: str) -> str:
    """``path`` with every opaque segment masked, for a log line."""
    return "/".join(
        "<redacted>" if _OPAQUE_SEGMENT.match(segment) else segment for segment in path.split("/")
    )


def _under(path: str, prefixes: Sequence[str]) -> bool:
    """Whether ``path`` is a mounted application's: its mount path or
    below it."""
    return any(path == prefix or path.startswith(prefix.rstrip("/") + "/") for prefix in prefixes)


def _host_path(request: Request) -> str:
    """The request's path below the host's own root path, the coordinate
    the mount paths are in. A mount rewrites ``root_path`` in place; the
    host's original survives as ``app_root_path`` (Codex on #3690)."""
    base = request.scope.get("app_root_path", request.scope.get("root_path", "")) or ""
    path = request.url.path
    return path[len(base) :] or "/" if base and path.startswith(base) else path


def add_host_error_logging(host: FastAPI, mount_paths: Sequence[str]) -> None:
    """Log what no mounted application can see (v0.8 §3, "Host
    logging", events 4 and 5).

    - ``host.unrouted`` (warning): a request no route of the host and no
      mounted application took, answered 404. A mounted application
      answers its own 404s, so only a path outside every mount reaches
      this handler. The path is logged with any token-like segment
      masked, never the query string.
    - ``host.error`` (error, with the traceback): an exception outside
      every mounted application, the host's ``/health`` and landing page
      included, answered 500. A mounted application's own error reaches
      the host too, after that application has answered it; it is that
      application's to log, so the host leaves every path under a mount
      alone (an error in the host's own middleware on such a path
      included: uvicorn's traceback is its record)."""

    async def unrouted(request: Request, exc: Exception) -> Response:
        assert isinstance(exc, HTTPException)
        if exc.status_code == 404 and not _under(_host_path(request), mount_paths):
            log.warning(
                "no application handled the request",
                extra={
                    "event": "host.unrouted",
                    "method": request.method,
                    "path": _loggable_path(request.url.path),
                },
            )
        return await http_exception_handler(request, exc)

    async def error(request: Request, exc: Exception) -> Response:
        if not _under(_host_path(request), mount_paths):
            log.error(
                "error outside any application",
                exc_info=exc,
                extra={
                    "event": "host.error",
                    "method": request.method,
                    "path": _loggable_path(request.url.path),
                },
            )
        return PlainTextResponse("Internal Server Error", status_code=500)

    host.add_exception_handler(HTTPException, unrouted)
    host.add_exception_handler(Exception, error)


class FakeAuthRefused(RuntimeError):
    """Fake auth is on outside `APP_ENV=local`: the host will not start."""


def _safe_return(target: str) -> str:
    """``target`` if it is a path on this host, else the host's root: never
    another origin (`//evil`, `/\\evil`, a scheme)."""
    if target.startswith("/") and not target.startswith("//") and "\\" not in target:
        return target
    return "/"


def add_identity_switch(host: FastAPI) -> None:
    """Register `SWITCH_PATH`: on a local run with other fake accounts
    (`switch_allowed`), ``to=`` an account's address (or ``alt``, the
    first) sets `FAKE_AS_COOKIE` to it and ``to=main`` clears it, then
    back to ``return_to``; an address no account has is ``main``. Anywhere
    else, a 404 (segments AD2X, 21G)."""

    @host.get(SWITCH_PATH, include_in_schema=False, name="cordware_switch_identity")
    def switch_identity(to: str = "alt", return_to: str = "/") -> Response:
        if not switch_allowed():
            raise HTTPException(status_code=404)
        response = RedirectResponse(_safe_return(return_to), status_code=303)
        found = alternates(identity_settings)
        asked = to.strip().casefold()
        if asked == "alt":
            chosen = found[0]
        else:
            chosen = next((a for a in found if (a.email or "").casefold() == asked), None)
        if chosen is not None:
            response.set_cookie(
                FAKE_AS_COOKIE,
                (chosen.email or "").casefold(),
                path="/",
                httponly=True,
                samesite="lax",
            )
        else:
            response.delete_cookie(FAKE_AS_COOKIE, path="/")
        return response


def check_fake_auth(settings: IdentitySettings) -> None:
    """The host's guard (v0.8 §3): fake auth only at `APP_ENV=local`.

    Refused, the host is not built, so the process fails before any
    application is mounted. Allowed, it warns on every start."""
    if not settings.allow_fake_auth:
        return
    if settings.app_env != "local":
        log.error(
            "fake auth refused outside APP_ENV=local",
            extra={"event": "identity.fake_auth_refused", "app_env": settings.app_env},
        )
        raise FakeAuthRefused(
            f"ALLOW_FAKE_AUTH is on with APP_ENV={settings.app_env!r}; "
            "fake auth is allowed only at APP_ENV=local"
        )
    log.warning(
        "fake auth is on: every request without Easy Auth headers is the fake user",
        extra={"event": "identity.fake_auth_enabled"},
    )


def warn_if_no_super_admin(settings: IdentitySettings) -> None:
    """In a deployed environment, an empty super-admin list is worth a
    loud line: each application then applies its own fallback (RRW's is
    "any admin manages admins")."""
    if is_local(settings) or super_admin_configured(settings):
        return
    log.warning(
        "no super-admin configured (SUPER_ADMIN_EMAILS empty); set it to "
        "enable the protected platform tier",
        extra={"event": "super_admin.unconfigured"},
    )


def create_app(
    apps: Sequence[str] | None = None,
    *,
    registry: Mapping[str, AppEntry] = REGISTRY,
) -> FastAPI:
    """Build the host and mount ``apps`` (default: from `CORDWARE_APPS`).

    The host configures the root logger first, so what a factory logs
    while it builds is already structured. A mounted application's
    factory raising, its startup validation included, is logged and
    propagates: the host does not start (v0.8 §3), as it does not when
    the fake-auth guard refuses (`check_fake_auth`)."""
    settings = CordwareSettings()
    configure_logging(settings.log_level, {entry.logger: name for name, entry in registry.items()})
    check_fake_auth(identity_settings)
    warn_if_no_super_admin(identity_settings)
    origin = parse_public_origin(settings.cordware_public_origin, local=is_local(identity_settings))
    names = parse_apps(settings.cordware_apps if apps is None else ",".join(apps), registry)
    mounted = [(registry[name], _build(name, registry[name])) for name in names]

    @asynccontextmanager
    async def lifespan(_host: FastAPI) -> AsyncGenerator[dict[str, Any]]:
        # Starlette runs no lifespan for a mounted application, so the
        # host enters each one in mount order and exits them in reverse.
        # State a lifespan yields is merged and yielded on, which is how
        # it reaches `request.state` inside the mounted application.
        state: dict[str, Any] = {}
        async with AsyncExitStack() as stack:
            for name, (_, sub_app) in zip(names, mounted, strict=True):
                router = getattr(sub_app, "router", None)
                if router is None:
                    continue
                try:
                    yielded: Mapping[str, Any] | None = await stack.enter_async_context(
                        router.lifespan_context(sub_app)
                    )
                except Exception:
                    _log_startup_failure(name)
                    raise
                for key, value in (yielded or {}).items():
                    if key in state:
                        raise RuntimeError(
                            f"lifespan state key {key!r} from {name!r} is already set"
                        )
                    state[key] = value
            log.info("host started", extra={"event": "host.started", "mounted": list(names)})
            try:
                yield state
            finally:
                log.info(
                    "host stopping",
                    extra={
                        "event": "host.stopping",
                        "missing_identity_headers": missing_header_count(),
                    },
                )

    # No docs or schema routes of the host's own: registered ahead of the
    # mount, they would shadow those of an application mounted at `/`.
    host = FastAPI(
        title="Cordware",
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )

    # Registered before any mount, so it answers ahead of an application
    # mounted at `/`. Easy Auth excludes this path from sign-in.
    # Named apart from RRW's own `health` route: inside a mounted app,
    # `url_for` resolves through the host's router first.
    @host.get("/health", include_in_schema=False, name="cordware_health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    # A local run's *Switch to …* (segment AD2X), ahead of the mounts.
    add_identity_switch(host)

    # Also ahead of the mounts; it stands aside for an application at `/`.
    # The cards follow the registry's order, not `CORDWARE_APPS`'s.
    by_name = dict(zip(names, (entry for entry, _ in mounted), strict=True))
    add_landing_page(
        host,
        [
            LandingLink(
                title=entry.title or name,
                path=entry.path,
                icon=entry.icon,
                blurb=entry.blurb,
                shown_to=_load_check(entry.shown_to) if entry.shown_to else None,
            )
            for name, entry in ((n, by_name[n]) for n in registry if n in by_name)
        ],
    )

    for entry, sub_app in mounted:
        host.mount(entry.path, sub_app)
        # A link built with no request (a clock's) has no origin to read:
        # each mounted application is told where it is served from, when
        # the origin is set (14G Item 1).
        state = getattr(sub_app, "state", None)
        if state is not None:
            state.public_base_url = public_base_url(origin, entry.path)
    add_host_error_logging(host, [entry.path for entry, _ in mounted])
    # Compression for every response the host serves: nothing in front of
    # it compresses (`docs/performance.md` Finding 5: the lobby measured
    # 338 kB uncompressed on 2026-11-01, 89 kB after). Starlette skips a
    # small body, a client that does not accept gzip, an already-encoded
    # response and already-compressed types (`application/zip`).
    host.add_middleware(GZipMiddleware, minimum_size=GZIP_MINIMUM_SIZE, compresslevel=GZIP_LEVEL)
    # Outermost, and only when set: unset, the host is as it was.
    if origin is not None:
        host.add_middleware(PublicOriginMiddleware, origin=origin)
    return host


app = create_app()
