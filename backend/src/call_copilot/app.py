"""Puts the backend together. A good file to read first.

`create_app` builds each piece once and connects them. Pieces are handed what they need instead of
finding it themselves, so a test can build the same app around a test database.
"""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import asyncpg
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import InterfaceError, OperationalError

from call_copilot.api import info
from call_copilot.api.security import OriginGuard
from call_copilot.config import Settings
from call_copilot.database import Database

log = logging.getLogger(__name__)

# What "the database can't be reached" looks like, depending on where the connection failed.
DATABASE_DOWN = (OSError, OperationalError, InterfaceError, asyncpg.PostgresError)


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

    # Each new layer wraps the ones before it, so the guard is outermost and runs first.
    # CORS is the browser's permission slip: it lets our frontend, at another address, read replies.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origins,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
    )
    app.add_middleware(OriginGuard, allowed_origins=settings.allowed_origins)

    for error_type in DATABASE_DOWN:
        app.add_exception_handler(error_type, _database_down)

    app.include_router(info.router)
    return app


async def _database_down(_: Request, error: Exception) -> JSONResponse:
    """Tell the support person something useful, and keep the technical detail in the log."""
    log.error("database unavailable: %s", type(error).__name__)
    return JSONResponse(
        {"detail": "The database isn't responding. Check that PostgreSQL is running."},
        status_code=503,
    )
