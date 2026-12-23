"""Puts the backend together.

`create_app` builds each piece once and connects them. Pieces are handed what they need instead of
finding it themselves, so a test can build the same app around a test database.
"""

import asyncio
import logging
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from call_copilot.api import calls, info, sandbox
from call_copilot.api.security import OriginGuard
from call_copilot.calls.service import CallService, ConflictError, NotFoundError
from call_copilot.calls.updates import LiveUpdates
from call_copilot.config import Settings
from call_copilot.database import DATABASE_DOWN, Database
from call_copilot.sandbox.directory import SandboxDirectory
from call_copilot.sandbox.player import CallPlayer

log = logging.getLogger(__name__)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()
    database = Database(settings.database_url)
    updates = LiveUpdates()
    # The one place that decides whose customers we use. A real CRM would be plugged in here.
    call_service = CallService(database, SandboxDirectory(database), updates, settings)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        if settings.is_sandbox:
            async with running(CallPlayer(call_service, updates, settings)):
                yield  # the app runs here; what follows happens at shutdown
        else:
            yield
        await database.close()

    app = FastAPI(title="Call Copilot", lifespan=lifespan)
    # `app.state` is where the web addresses in api/ find the shared pieces.
    app.state.settings = settings
    app.state.database = database
    app.state.updates = updates
    app.state.calls = call_service

    # Each new layer wraps the ones before it, so the guard is outermost and runs first.
    # CORS is the browser's permission slip: it lets our frontend, at another address, read replies.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origins,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
    )
    app.add_middleware(OriginGuard, allowed_origins=settings.allowed_origins)

    # Turn errors into web replies in one place, so the functions in api/ don't have to. Only the
    # live connection looks after itself, because it can't be given a web reply. See `live` in
    # api/calls.py.
    app.add_exception_handler(NotFoundError, _explain(404))
    app.add_exception_handler(ConflictError, _explain(409))
    for error_type in DATABASE_DOWN:
        app.add_exception_handler(error_type, _database_down)

    app.include_router(info.router)
    app.include_router(calls.router)
    if settings.is_sandbox:
        app.include_router(sandbox.router)
    return app


@asynccontextmanager
async def running(player: CallPlayer) -> AsyncIterator[None]:
    """Let the player work in the background until this block ends, then stop it properly."""
    task = asyncio.create_task(player.run())
    try:
        yield
    finally:
        task.cancel()
        with suppress(asyncio.CancelledError):  # cancelling is what we asked for, not a problem
            await task


def _explain(status_code: int) -> Callable[[Request, Exception], Awaitable[JSONResponse]]:
    """Makes a function that replies with the error's own message and this status code."""

    async def reply(_: Request, error: Exception) -> JSONResponse:
        return JSONResponse({"detail": str(error)}, status_code=status_code)

    return reply


async def _database_down(_: Request, error: Exception) -> JSONResponse:
    """Tell the support person something useful, and keep the technical detail in the log."""
    log.error("database unavailable: %s", type(error).__name__)
    return JSONResponse(
        {"detail": "The database isn't responding. Check that PostgreSQL is running."},
        status_code=503,
    )
