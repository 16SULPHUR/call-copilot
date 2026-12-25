"""Puts the backend together.

`create_app` builds each piece once and connects them. Pieces are handed what they need instead of
finding it themselves, so a test can build the same app around a test database.
"""

import asyncio
import logging
from collections.abc import AsyncIterator, Awaitable, Callable, Sequence
from contextlib import asynccontextmanager
from typing import Protocol

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from call_copilot.api import calls, forms, info, sandbox, summary
from call_copilot.api.security import OriginGuard
from call_copilot.calls.service import CallService, ConflictError, NotFoundError
from call_copilot.calls.updates import LiveUpdates
from call_copilot.config import Settings
from call_copilot.database import DATABASE_DOWN, Database
from call_copilot.directory import CompanyDownError, CustomerDirectory
from call_copilot.forms.checks import BadValueError
from call_copilot.forms.filler import FormFiller
from call_copilot.forms.gemini import GeminiReader
from call_copilot.forms.reader import FormReader
from call_copilot.forms.service import FormService
from call_copilot.sandbox.directory import SandboxDirectory
from call_copilot.sandbox.helpdesk import HelpDesk
from call_copilot.sandbox.line import PhoneLine
from call_copilot.sandbox.live_customer import Dial, LiveCustomer, gemini
from call_copilot.sandbox.player import CallPlayer
from call_copilot.shopify.client import ShopifyClient, connect
from call_copilot.shopify.directory import ShopifyDirectory
from call_copilot.wrapup.service import SummaryService

log = logging.getLogger(__name__)


NO_KEY = "The AI is off, because there is no Gemini key. The README explains how to add one."


class Job(Protocol):
    """Something that works in the background, beside the web server."""

    async def run(self) -> None: ...


def create_app(
    settings: Settings | None = None,
    reader: FormReader | None = None,
    dial: Dial | None = None,
    shop: ShopifyClient | None = None,
) -> FastAPI:
    """`reader` fills in forms and `dial` calls a live customer. Both are AI. `shop` is Shopify.

    Tests pass stand-ins; normally the settings decide.
    """
    settings = settings or Settings()
    database = Database(settings.database_url)
    updates = LiveUpdates()
    # The one place that decides whose customers we use. Another company's system would go here.
    shop = shop or connect(settings)
    directory: CustomerDirectory = SandboxDirectory(database)
    if shop:
        directory = ShopifyDirectory(shop, HelpDesk(database), settings)
    if reader is None and settings.gemini_api_key:
        reader = GeminiReader(settings.gemini_api_key.get_secret_value(), settings.ai_model)
    ai_problem = None if reader else NO_KEY
    call_service = CallService(database, directory, updates, settings, ai_problem)
    form_service = FormService(database, call_service, directory, settings)
    summary_service = SummaryService(database, call_service, directory, settings)

    phone_line = PhoneLine()
    jobs: list[Job] = []
    if settings.is_sandbox:
        jobs.append(CallPlayer(call_service, updates, phone_line, settings))
        if dial is None and settings.gemini_api_key:
            dial = gemini(settings.gemini_api_key.get_secret_value(), settings.live_model)
        if dial:
            jobs.append(LiveCustomer(dial, call_service, updates, phone_line, settings))
    if reader:
        jobs.append(
            FormFiller(reader, call_service, form_service, summary_service, updates, settings)
        )

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        async with running(jobs):
            yield  # the app runs here; what follows happens at shutdown
        if reader:
            await reader.close()
        if shop:
            await shop.close()
        await database.close()

    app = FastAPI(title="Call Copilot", lifespan=lifespan)
    # `app.state` is where the web addresses in api/ find the shared pieces.
    app.state.settings = settings
    app.state.database = database
    app.state.updates = updates
    app.state.calls = call_service
    app.state.forms = form_service
    app.state.summaries = summary_service
    app.state.phone_line = phone_line
    app.state.can_talk = settings.is_sandbox and dial is not None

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
    app.add_exception_handler(BadValueError, _explain(422))
    app.add_exception_handler(CompanyDownError, _explain(503))
    for error_type in DATABASE_DOWN:
        app.add_exception_handler(error_type, _database_down)

    app.include_router(info.router)
    app.include_router(calls.router)
    app.include_router(forms.router)
    app.include_router(summary.router)
    if settings.is_sandbox:
        app.include_router(sandbox.router)
    return app


@asynccontextmanager
async def running(jobs: Sequence[Job]) -> AsyncIterator[None]:
    """Let the jobs work in the background until this block ends, then stop them properly."""
    tasks = [asyncio.create_task(job.run(), name=type(job).__name__) for job in jobs]
    for task in tasks:
        task.add_done_callback(_report_crash)
    try:
        yield
    finally:
        for task in tasks:
            task.cancel()
        # Wait until they have really stopped. Being cancelled is what we asked for, not a problem.
        await asyncio.gather(*tasks, return_exceptions=True)


def _report_crash(task: asyncio.Task[None]) -> None:
    """A background job that fails would otherwise disappear without a word."""
    if not task.cancelled() and (error := task.exception()):
        # Only the kind of error. Its message could contain what a customer said.
        log.critical("%s has stopped working: %s", task.get_name(), type(error).__name__)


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
