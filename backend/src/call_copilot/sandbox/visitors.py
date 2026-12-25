"""Lets anybody try the copilot without an account.

Each visitor gets a whole company of their own: customers, open requests, and a week of past calls.
Making a copy for everyone sounds wasteful, but it is only about a hundred small rows. In return,
visitors can't see or disturb each other, and "4 days late" is always counted from today.
"""

import asyncio
import logging
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import delete, func, select

from call_copilot.config import Settings
from call_copilot.database import DATABASE_DOWN, Database
from call_copilot.errors import ConflictError, NotFoundError
from call_copilot.people.sessions import Sessions
from call_copilot.people.tables import PersonRow, Role, SessionRow, WorkspaceRow
from call_copilot.people.throttle import Throttle
from call_copilot.sandbox.companies import COMPANIES
from call_copilot.sandbox.demo_data import add_people
from call_copilot.sandbox.past_calls import add_past_calls

log = logging.getLogger(__name__)

STAY = timedelta(hours=24)
CLEAN_EVERY = 600  # seconds


class Visitors:
    def __init__(self, database: Database, sessions: Sessions, settings: Settings) -> None:
        self._database = database
        self._sessions = sessions
        self._settings = settings
        self._per_address = Throttle(
            settings.demo_per_hour, 60, "You have started many demos. Try again in an hour."
        )

    async def welcome(self, address: str, company: str) -> str:
        """Set up a new demo of this sample company. Returns the secret for the cookie."""
        sample = COMPANIES.get(company)
        if sample is None:
            raise NotFoundError("There is no such sample company.")
        self._per_address.check(address)
        self._per_address.count(address)
        now, today = datetime.now(UTC), self._settings.today()
        async with self._database.begin() as session:
            demos = select(func.count()).where(WorkspaceRow.expires_at > now)
            if (await session.scalar(demos) or 0) >= self._settings.demo_visitors:
                raise ConflictError("Many people are trying the demo right now. Try again later.")
            workspace = WorkspaceRow(company=sample.key, created_at=now, expires_at=now + STAY)
            session.add(workspace)
            await session.flush()  # sends it to the database, which gives it an id
            visitor = PersonRow(
                workspace_id=workspace.id, name="You", role=Role.VISITOR, created_at=now
            )
            session.add(visitor)
            people = sample.people(today)
            await add_people(session, workspace.id, people)
            zone = ZoneInfo(self._settings.timezone)
            customers = [person.customer for person in people]
            await add_past_calls(session, workspace.id, sample.past_calls, customers, today, zone)
        log.info("a visitor started demo %s", workspace.id)
        return await self._sessions.open(visitor.id, STAY)

    async def run(self) -> None:
        """A background job: throws away what has expired. Everything in a demo goes with it.

        An hour late, because somebody's screen may still be open for a moment.
        """
        while True:
            try:
                async with self._database.begin() as session:
                    long_gone = func.now() - timedelta(hours=1)
                    for table in (WorkspaceRow, SessionRow):
                        await session.execute(delete(table).where(table.expires_at < long_gone))
            except DATABASE_DOWN as error:
                log.error("can't clean up old demos: %s", type(error).__name__)
            await asyncio.sleep(CLEAN_EVERY)
