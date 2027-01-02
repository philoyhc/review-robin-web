"""The ApplyDesk factory, `applydesk.main:create_app`, named by Cordware's
registry entry `applydesk` (segment AD1)."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exception_handlers import http_exception_handler
from fastapi.responses import Response
from starlette.exceptions import HTTPException

from applydesk import mail_clock
from applydesk.routes_account import router as account_router
from applydesk.routes_admin import router as admin_router
from applydesk.routes_health import router as health_router
from applydesk.routes_home import router as home_router
from applydesk.routes_me import router as me_router
from applydesk.routes_operator import router as operator_router

log = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
    """Starts the mail clock where ``APPLYDESK_MAIL_CLOCK_SECONDS`` is set
    (segment AD7B), and stops it."""
    every = mail_clock.interval()
    if every <= 0:
        yield
        return
    stop = asyncio.Event()
    task = asyncio.create_task(mail_clock.run_forever(app, every, stop))
    log.info("mail clock started", extra={"event": "applydesk.mail_clock_started"})
    try:
        yield
    finally:
        stop.set()
        await task


async def _not_found(request: Request, exc: Exception) -> Response:
    """A page a browser asked for and may not have, as a page in Apply
    Desk's chrome (author, 2026-12-11), as is a form it sent to an exercise
    since archived or closed (`gate.require_exercise_operator`'s 409), from a
    page left open; anything else, a script's fetch or an image, and every
    other error keep FastAPI's own answer."""
    assert isinstance(exc, HTTPException)
    reads = request.method == "GET"
    if "text/html" not in request.headers.get("accept", "") or (reads, exc.status_code) not in (
        (True, 404),
        (False, 409),
    ):
        return await http_exception_handler(request, exc)
    from applydesk.web import OPERATOR_LOBBY, USER_LOBBY, app_path, render

    if not reads:
        return render(
            request,
            "applydesk/read_only.html",
            area=OPERATOR_LOBBY,
            status_code=409,
            why=exc.detail,
            exercise_id=request.path_params.get("exercise_id", ""),
        )
    operator = app_path(request).startswith(("/operator", "/admin"))
    return render(
        request,
        "applydesk/not_found.html",
        area=OPERATOR_LOBBY if operator else USER_LOBBY,
        status_code=404,
        home="/operator/exercises" if operator else "/me",
    )


def create_app() -> FastAPI:
    # No schema pages, as Residential's and Utilities': not an API, and they
    # would list its routes to anyone signed out.
    app = FastAPI(
        title="Apply Desk", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan
    )
    app.include_router(health_router)
    app.include_router(home_router)
    app.include_router(operator_router)
    app.include_router(me_router)
    app.include_router(admin_router)
    app.include_router(account_router)
    app.add_exception_handler(HTTPException, _not_found)
    return app
