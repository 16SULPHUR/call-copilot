"""Puts the backend together. A good file to read first.

`create_app` builds each piece once and connects them. Pieces are handed what they need instead of
finding it themselves, so a test can build the same app around a test database.
"""

import logging
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import InterfaceError, OperationalError

from call_copilot.api import calls, info, sandbox
from call_copilot.api.security import OriginGuard
from call_copilot.calls.service import CallService, ConflictError, NotFoundError
from call_copilot.config import Settings
from call_copilot.database import Database
from call_copilot.sandbox.directory import SandboxDirectory

log = logging.getLogger(__name__)

# What "the database can't be used" looks like. It depends on where the connection failed.
DATABASE_DOWN = (OSError, OperationalError, InterfaceError)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()
    database = Database(settings.database_url)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        yield  # the app runs here; what follows happens at shutdown
        await database.close()

    app = FastAPI(title="Call Copilot", lifespan=lifespan)
    # `app.state` is where the web addresses in api/ find the shared pieces.
    app.state.settings = settings
    app.state.database = database
    # The one place that decides whose customers we use. A real CRM would be plugged in here.
    app.state.calls = CallService(database, SandboxDirectory(database), settings)

    # Each new layer wraps the ones before it, so the guard is outermost and runs first.
    # CORS is the browser's permission slip: it lets our frontend, at another address, read replies.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origins,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
    )
    app.add_middleware(OriginGuard, allowed_origins=settings.allowed_origins)

    # Turn our own errors into web replies in one place, so no other file has to think about it.
    app.add_exception_handler(NotFoundError, _explain(404))
    app.add_exception_handler(ConflictError, _explain(409))
    for error_type in DATABASE_DOWN:
        app.add_exception_handler(error_type, _database_down)

    app.include_router(info.router)
    app.include_router(calls.router)
    if settings.is_sandbox:
        app.include_router(sandbox.router)
    return app


def _explain(status_code: int) -> Callable[[Request, Exception], Awaitable[JSONResponse]]:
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
