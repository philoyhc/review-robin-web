import asyncio
import logging
import os
import pathlib
import threading
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager, suppress

from fastapi import Depends, FastAPI
from fastapi.staticfiles import StaticFiles
from starlette.requests import Request
from starlette.responses import RedirectResponse, Response
from starlette.types import Scope

from app.config import settings, validate_critical_settings
from app.db.models import User
from app.db.session import get_sessionmaker
from app.services.email_send import AppMailTransport
from app.services.scheduled_events import _clock
from app.web import urls
from app.web.deps import OperatorAllowlistDenied, get_or_create_user
from app.web.error_handlers import register_error_handlers
from app.web.oversized_ids import refuse_oversized_ids
from app.web.owner_report_sender import send_owner_reports
from app.web.routes_about import router as about_router
from app.web.routes_auth import router as auth_router
from app.web.routes_guide import router as guide_router
from app.web.routes_health import router as health_router
from app.web.routes_operator import router as operator_router
from app.web.routes_reviewer import router as reviewer_router
from app.web.routes_templates import router as templates_router
from cordware import app_mail


class _RevalidatingStaticFiles(StaticFiles):
    """`StaticFiles` plus `Cache-Control: no-cache` (Segment 19H Item 4).

    Starlette sends `etag` and `last-modified` but no `Cache-Control`, so
    freshness is left to the browser's heuristic: with no explicit
    lifetime a stored copy may be reused for a fraction of its age
    without asking the server, and a capture replaced under the same
    filename then keeps showing the old picture until that window
    lapses. Found on 2026-09-09, when two refreshed Guide screencaps
    stayed stale for a reader while the dark set — new URLs, never
    cached — appeared at once; `?v=2` on the same path returned the new
    bytes, which is the cache and nothing else.

    `no-cache` does not mean "do not store". It means store, and
    revalidate before use: the browser still sends `If-None-Match` and
    still gets a 304 with no body when nothing changed, so the saving
    that matters is kept and only the staleness goes. The alternative,
    fingerprinted filenames, is ruled out by `spec/architecture.md` —
    this directory is deliberately a directory of files, and nothing in
    it is compiled, fingerprinted, or versioned.

    Set after `super()` so it lands on both branches: `file_response`
    builds the 200 and then swaps in a `NotModifiedResponse` for a 304,
    and `cache-control` is one of the headers that response carries
    through.
    """

    def file_response(
        self,
        full_path: str | os.PathLike[str],
        stat_result: os.stat_result,
        scope: Scope,
        status_code: int = 200,
    ) -> Response:
        response = super().file_response(full_path, stat_result, scope, status_code)
        response.headers["cache-control"] = "no-cache"
        return response


_log = logging.getLogger(__name__)

#: How long shutdown waits for the clock's pass in flight (segment 14E).
_SHUTDOWN_WAIT = 30


def _scheduled_transport() -> AppMailTransport | None:
    """The clock's transport as the notifications mailbox, or ``None``
    when the host's app-only mail is not set up: the host logs that
    (``app_mail.failed``), and with sending on so does this."""
    try:
        return AppMailTransport(app_mail.app_mailer())
    except app_mail.AppMailError as exc:
        if settings.scheduled_send:
            _log.warning(
                "scheduled clock: no notifications mailbox (%s), so queued rows wait",
                exc.kind,
                extra={"event": "scheduled_clock.no_mailbox", "kind": exc.kind},
            )
        return None


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncGenerator[None]:
    """RRW's lifespan, entered by the Cordware host (which runs each
    mounted application's): starts the in-app clock (segment 14E) when
    `SCHEDULER_INTERVAL_SECONDS` is above 0, and stops it on shutdown,
    waiting for a pass in flight to finish the session in hand (up to
    `_SHUTDOWN_WAIT` seconds, then abandoning it)."""
    interval = settings.scheduler_interval_seconds
    if interval <= 0:
        yield
        return
    # The host's public origin and RRW's mount (14G Item 1): without it the
    # clock builds no invite link, and queues no invitation or reminder.
    base_url = getattr(_app.state, "public_base_url", None)
    build_invite_url = _clock.invite_url_builder(base_url, _app.url_path_for)
    if build_invite_url is None and settings.scheduled_send:
        _log.warning(
            "scheduled clock: no public origin, so no scheduled invitation or reminder is queued",
            extra={"event": "scheduled_clock.no_origin"},
        )
    # The notifications mailbox (14G Item 2): the host's app-only mailer,
    # or none when it is not configured, and the queued rows wait.
    transport = _scheduled_transport() if build_invite_url is not None else None
    stop = threading.Event()
    task = asyncio.create_task(
        _clock.run_forever(
            get_sessionmaker(),
            interval=interval,
            stop=stop,
            build_invite_url=build_invite_url,
            invite_links_base=base_url if build_invite_url is not None else None,
            transport=transport,
        )
    )
    _log.info(
        "scheduled clock started",
        extra={
            "event": "scheduled_clock.started",
            "interval_seconds": interval,
            "invite_links": build_invite_url is not None,
        },
    )
    try:
        yield
    finally:
        stop.set()
        try:
            await asyncio.wait_for(task, timeout=_SHUTDOWN_WAIT)
        except (TimeoutError, asyncio.CancelledError):
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task
        _log.info("scheduled clock stopped", extra={"event": "scheduled_clock.stopped"})


def create_app() -> FastAPI:
    # The root logger is the host's (`cordware.logging`): RRW logs under
    # its named `app.*` loggers only.
    validate_critical_settings(settings)
    # The no-super-admin warning is the host's (segment 21C C3,
    # `cordware.main.warn_if_no_super_admin`).
    # App-wide, so it runs before any route's own dependencies reach the
    # database with an id SQLite cannot bind (findings O6).
    app = FastAPI(
        title="Review Robin Web",
        # Owner reports (14C Item 4) go out after the route answers, so
        # every action reaches them wherever it is posted from.
        dependencies=[Depends(refuse_oversized_ids), Depends(send_owner_reports)],
        lifespan=lifespan,
    )
    # The app's first and only static mount. Everything visual has so far
    # been inline CSS in `base.html` with no image anywhere in the repo,
    # which is why no mount existed; the Guide's screencaps are the first
    # asset that cannot be inlined at a sane size. Kept narrow on purpose:
    # `app/web/static/` ships inside the deploy artefact (which carries
    # `app/` wholesale), and a mount that serves one directory of PNGs is
    # a smaller commitment than a general asset pipeline.
    app.mount(
        "/static",
        _RevalidatingStaticFiles(directory=pathlib.Path(__file__).parent / "web" / "static"),
        name="static",
    )
    app.include_router(health_router)
    app.include_router(about_router)
    app.include_router(guide_router)
    app.include_router(templates_router)
    app.include_router(auth_router)
    app.include_router(operator_router)
    app.include_router(reviewer_router)

    register_error_handlers(app)

    @app.exception_handler(OperatorAllowlistDenied)
    async def _operator_allowlist_denied(
        request: Request, exc: OperatorAllowlistDenied
    ) -> RedirectResponse:
        # A non-operator/non-sys-admin who wanders to an operator page is
        # bounced to their own home (18R Item 6). ``/me`` renders an empty
        # dashboard for a user with no participant roles; the "how do I get
        # access" messaging lives on ``/about`` (which retired
        # ``/request-access``). ``/me`` says in one line why they landed
        # there (participant audit M11).
        return urls.redirect(request, url="/me?notice=organizers", status_code=303)

    @app.get("/", include_in_schema=False)
    def root(request: Request, user: User = Depends(get_or_create_user)) -> RedirectResponse:
        # Role-aware landing (18R Item 6). Operators + sys-admins land on
        # the session lobby; everyone else (participants, or a signed-in
        # user with no roles yet) lands on the ``/me`` dashboard, which
        # renders its own empty state. 302 (temporary), never 301 — the
        # target follows the user's role, which can change (promotion,
        # allowlist edit). Liveness / metadata now lives only at
        # ``/health``; ``/`` no longer serves a JSON body.
        if user.is_operator or user.is_sys_admin:
            return urls.redirect(request, url="/operator/sessions", status_code=302)
        return urls.redirect(request, url="/me", status_code=302)

    @app.get("/operator", include_in_schema=False)
    @app.get("/operator/", include_in_schema=False)
    def operator_root(
        request: Request, user: User = Depends(get_or_create_user)
    ) -> RedirectResponse:
        # Bare ``/operator`` has no page of its own: it lands by role, as
        # ``/`` does (segment 20N) — the Operator Lobby for an operator or
        # sys-admin, the User Lobby for anyone else. The lobby keeps its
        # own ``require_operator`` gate as the line that decides access.
        return root(request, user)

    return app
