"""Puts the backend together.

`create_app` builds each piece and connects them. Pieces are handed what they need instead of
finding it themselves, so a test can build the same app around a test database.

Some pieces exist once, such as the database and the connection to the AI. Others exist once per
person who is signed in. Those are together on a "desk", see desk.py.
"""

import logging
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from call_copilot.actions.service import ActionService
from call_copilot.api import actions as actions_api
from call_copilot.api import calls as calls_api
from call_copilot.api import company as company_api
from call_copilot.api import forms as forms_api
from call_copilot.api import info, pages, sandbox, session, summary, team
from call_copilot.api.security import OriginGuard
from call_copilot.api.signed_in import NotAllowedError
from call_copilot.calls.history import History
from call_copilot.calls.service import CallService
from call_copilot.calls.updates import LiveUpdates
from call_copilot.company.store import Companies
from call_copilot.config import Settings
from call_copilot.database import DATABASE_DOWN, Database
from call_copilot.desk import Desk, Desks, Job, start, stop
from call_copilot.directory import CompanyDirectory, CompanyDownError, HelpDesk
from call_copilot.errors import BadValueError, ConflictError, NotFoundError
from call_copilot.forms.filler import FormFiller
from call_copilot.forms.gemini import GeminiReader
from call_copilot.forms.reader import FormReader
from call_copilot.forms.service import FormService
from call_copilot.forms.shared import SharedAi
from call_copilot.hubspot import client as hubspot
from call_copilot.hubspot.client import HubSpotClient
from call_copilot.hubspot.helpdesk import HubSpotHelpDesk
from call_copilot.people.sessions import NotSignedInError, Person, Sessions
from call_copilot.people.tables import TEAM
from call_copilot.people.team import Team
from call_copilot.people.throttle import TooOftenError
from call_copilot.sandbox.companies import COMPANIES, standard_profile
from call_copilot.sandbox.directory import SandboxDirectory
from call_copilot.sandbox.helpdesk import SandboxHelpDesk
from call_copilot.sandbox.line import PhoneLine
from call_copilot.sandbox.live_customer import Dial, LiveCustomer, gemini
from call_copilot.sandbox.player import CallPlayer
from call_copilot.sandbox.visitors import Visitors
from call_copilot.shopify import client as shopify
from call_copilot.shopify.client import ShopifyClient
from call_copilot.shopify.directory import ShopifyDirectory
from call_copilot.wrapup.service import SummaryService

log = logging.getLogger(__name__)


NO_KEY = "The AI is off, because there is no Gemini key. The README explains how to add one."


def create_app(
    settings: Settings | None = None,
    reader: FormReader | None = None,
    dial: Dial | None = None,
    shop: ShopifyClient | None = None,
    hub: HubSpotClient | None = None,
) -> FastAPI:
    """`reader` fills in forms and `dial` calls a live customer. Both are AI. `shop` is Shopify,
    and `hub` is HubSpot.

    Tests pass stand-ins; normally the settings decide.
    """
    settings = settings or Settings()
    database = Database(settings.database_url)
    key = settings.gemini_api_key.get_secret_value() if settings.gemini_api_key else None

    # ---------- What everybody shares ----------
    # The one place that decides which systems the first team works with. Another shop or help
    # desk would go here. Any help desk works together with any shop.
    shop, hub = shop or shopify.connect(settings), hub or hubspot.connect(settings)
    help_desk: HelpDesk = SandboxHelpDesk(database, TEAM)
    if hub:
        help_desk = HubSpotHelpDesk(hub, settings)
    first_team: CompanyDirectory = SandboxDirectory(database, TEAM, help_desk)
    if shop:
        first_team = ShopifyDirectory(shop, help_desk, settings)
    if reader is None and key:
        reader = GeminiReader(key, settings.ai_model)
    ai = SharedAi(reader, database, settings) if reader else None
    if dial is None and key:
        dial = gemini(key, settings.live_model)
    sessions = Sessions(database)
    companies = Companies(database, standard_profile)

    # ---------- What each person gets for themselves ----------
    def set_up(person: Person) -> Desk:
        updates, phone_line = LiveUpdates(), PhoneLine()
        company, sample = companies.of(person.workspace_id), COMPANIES[person.company]
        # The keys in our settings are for the first team's store and help desk. Everybody else,
        # such as a visitor of the demo, only sees their own copy of a made-up company.
        is_first = person.workspace_id == TEAM
        theirs = first_team if is_first else SandboxDirectory(database, person.workspace_id)
        problem = None if ai else NO_KEY
        calls = CallService(person.id, database, theirs, company, updates, settings, problem)
        forms = FormService(database, calls, theirs, company, settings)
        summaries = SummaryService(database, calls, theirs, company, settings)
        actions = ActionService(database, calls, theirs, company, settings)
        jobs: list[Job] = []
        # A live conversation costs much more of the free AI account than a recorded one.
        can_talk = settings.is_sandbox and dial is not None and not person.is_visitor
        if settings.is_sandbox:
            jobs.append(CallPlayer(sample, calls, updates, phone_line, settings))
        if dial and can_talk:
            jobs.append(LiveCustomer(dial, sample, calls, updates, phone_line, settings))
        if ai:
            listener = ai.for_person(person)
            jobs.append(FormFiller(listener, calls, forms, summaries, updates, company, settings))
        return Desk(
            updates,
            calls,
            forms,
            summaries,
            actions,
            phone_line,
            theirs,
            company,
            can_talk,
            jobs,
        )

    desks = Desks(set_up)
    visitors = Visitors(database, sessions, settings) if settings.has_demo else None

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        cleaners = start([desks, visitors] if visitors else [desks])
        yield  # the app runs here; what follows happens at shutdown
        await stop(cleaners)
        await desks.close()
        if reader:
            await reader.close()
        if shop:
            await shop.close()
        if hub:
            await hub.close()
        await database.close()

    app = FastAPI(title="Call Copilot", lifespan=lifespan)
    # `app.state` is where the web addresses in api/ find the shared pieces.
    app.state.settings = settings
    app.state.database = database
    app.state.sessions = sessions
    app.state.team = Team(database, sessions)
    app.state.desks = desks
    app.state.visitors = visitors
    app.state.history = History(database, settings)

    # Each new layer wraps the ones before it, so the guard is outermost and runs first.
    # CORS is the browser's permission slip: it lets our frontend, at another address, read replies.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origins,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
        allow_credentials=True,  # lets the browser send the cookie, which says who is signed in
    )
    app.add_middleware(OriginGuard, allowed_origins=settings.allowed_origins)

    # Turn errors into web replies in one place, so the functions in api/ don't have to. Only the
    # live connection looks after itself, because it can't be given a web reply. See `desk_for` in
    # api/signed_in.py.
    app.add_exception_handler(NotSignedInError, _not_signed_in)
    app.add_exception_handler(NotAllowedError, _explain(403))
    app.add_exception_handler(NotFoundError, _explain(404))
    app.add_exception_handler(ConflictError, _explain(409))
    app.add_exception_handler(BadValueError, _explain(422))
    app.add_exception_handler(TooOftenError, _explain(429))
    app.add_exception_handler(CompanyDownError, _explain(503))
    for error_type in DATABASE_DOWN:
        app.add_exception_handler(error_type, _database_down)

    app.include_router(info.router)
    app.include_router(session.router)
    app.include_router(team.router)
    app.include_router(company_api.router)
    app.include_router(pages.router)
    app.include_router(calls_api.router)
    app.include_router(forms_api.router)
    app.include_router(summary.router)
    app.include_router(actions_api.router)
    if settings.is_sandbox:
        app.include_router(sandbox.router)
    return app


def _explain(status_code: int) -> Callable[[Request, Exception], Awaitable[JSONResponse]]:
    """Makes a function that replies with the error's own message and this status code."""

    async def reply(_: Request, error: Exception) -> JSONResponse:
        return JSONResponse({"detail": str(error)}, status_code=status_code)

    return reply


async def _not_signed_in(_: Request, error: Exception) -> JSONResponse:
    return JSONResponse({"detail": "You are signed out. Sign in again."}, status_code=401)


async def _database_down(_: Request, error: Exception) -> JSONResponse:
    """Tell the support person something useful, and keep the technical detail in the log."""
    log.error("database unavailable: %s", type(error).__name__)
    return JSONResponse(
        {"detail": "The database isn't responding. Check that PostgreSQL is running."},
        status_code=503,
    )
