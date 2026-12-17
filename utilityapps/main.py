"""The Utilities factory, `utilityapps.main:create_app`, named by Cordware's
registry entry `utilities` (segment U1, rung 1)."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.exception_handlers import http_exception_handler
from starlette.exceptions import HTTPException
from starlette.requests import Request
from starlette.responses import Response

from utilityapps.admin.routes import router as admin_router
from utilityapps.calibrator.routes import router as calibrator_router
from utilityapps.db import UtilityAppsSettings
from utilityapps.diagnostics.routes import router as diagnostics_router
from utilityapps.email_check.routes import router as email_check_router
from utilityapps.interop_poc.routes import router as interop_poc_router
from utilityapps.mail_poc import clock as mail_clock
from utilityapps.mail_poc.routes import router as mail_poc_router
from utilityapps.photo_poc.routes import router as photo_poc_router
from utilityapps.routes_about import router as about_router
from utilityapps.routes_health import router as health_router
from utilityapps.routes_home import router as home_router
from utilityapps.web import templates


async def _http_error(request: Request, exc: Exception) -> Response:
    # Starlette types every handler as taking ``Exception``; this one is
    # registered for ``HTTPException`` alone.
    assert isinstance(exc, HTTPException)
    # A `403` is a page, not FastAPI's JSON (spec §3: a normal 403, not an
    # invitation to ask for access); anything else keeps the default.
    if exc.status_code == 403:
        return templates.TemplateResponse(request, "utilities/forbidden.html", status_code=403)
    return await http_exception_handler(request, exc)


log = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncGenerator[None]:
    """Starts the mail proof of concept's clock when
    `UTILITYAPPS_MAIL_CLOCK_SECONDS` is set (segment U5), and stops it."""
    interval = UtilityAppsSettings().mail_clock_seconds
    if interval <= 0:
        yield
        return
    stop = asyncio.Event()
    task = asyncio.create_task(mail_clock.run_forever(interval, stop))
    log.info(
        "mail clock started",
        extra={"event": "mail_poc.clock_started", "interval_seconds": interval},
    )
    try:
        yield
    finally:
        stop.set()
        await task
        log.info("mail clock stopped", extra={"event": "mail_poc.clock_stopped"})


def create_app() -> FastAPI:
    # No schema pages, as Residential's: not an API, and they would list
    # its routes to anyone signed out.
    app = FastAPI(
        title="Cordware Utilities",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        lifespan=lifespan,
    )
    app.add_exception_handler(HTTPException, _http_error)
    app.include_router(health_router)
    app.include_router(home_router)
    app.include_router(about_router)
    app.include_router(email_check_router)
    app.include_router(diagnostics_router)
    app.include_router(interop_poc_router)
    app.include_router(photo_poc_router)
    app.include_router(mail_poc_router)
    app.include_router(admin_router)
    app.include_router(calibrator_router)
    return app
