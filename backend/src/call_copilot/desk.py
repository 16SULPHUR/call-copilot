"""Everything one person needs to take calls, and nobody else can reach.

Why: with a login, several people work at the same time. Each needs their own call, their own
sound, and an AI that listens to *their* conversation. Instead of teaching every class to tell
people apart, we build the whole set once per person. So a class like `CallService` stays as simple
as it was when there was only one user, and a mistake in it can't mix up two people.

How: a desk is set up when somebody opens the app, and cleared away when they have been gone for a
while. Nothing gets lost then, because everything that matters is in the database.
"""

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Protocol

from call_copilot.actions.service import ActionService
from call_copilot.calls.service import CallService
from call_copilot.calls.updates import LiveUpdates
from call_copilot.company.store import Company
from call_copilot.directory import CompanyDirectory
from call_copilot.forms.service import FormService
from call_copilot.people.sessions import Person
from call_copilot.sandbox.line import PhoneLine
from call_copilot.wrapup.service import SummaryService

log = logging.getLogger(__name__)

CLEAR_AFTER = 300  # seconds without an open screen
LOOK_EVERY = 30


class Job(Protocol):
    """Something that works in the background, beside the web server."""

    async def run(self) -> None: ...


@dataclass
class Desk:
    workspace_id: int
    updates: LiveUpdates
    calls: CallService
    forms: FormService
    summaries: SummaryService
    actions: ActionService
    phone_line: PhoneLine
    directory: CompanyDirectory
    company: Company  # its words, forms and rules
    can_talk: bool  # whether Gemini can play a customer, so that you can answer yourself
    jobs: Sequence[Job]  # the recorded callers, the live customer, and the AI that listens

    screens: int = 0  # how many are open right now
    # Set when the desk is taken away while screens are open. Then they have to connect again.
    cleared: asyncio.Event = field(default_factory=asyncio.Event)
    last_used: float = field(default_factory=time.monotonic)
    tasks: list[asyncio.Task[None]] = field(default_factory=list)

    @contextmanager
    def in_use(self) -> Iterator[None]:
        """While a screen is connected, the desk isn't cleared away."""
        self.screens += 1
        try:
            yield
        finally:
            self.screens -= 1
            self.last_used = time.monotonic()


class Desks:
    def __init__(
        self,
        find_directory: Callable[[Person], Awaitable[CompanyDirectory]],
        set_up: Callable[[Person, CompanyDirectory], Desk],
    ) -> None:
        self._find_directory = find_directory
        self._set_up = set_up
        self._desks: dict[int, Desk] = {}  # by the person's id

    async def of(self, person: Person) -> Desk:
        desk = self._desks.get(person.id)
        if desk is None:
            directory = await self._find_directory(person)
            # Their page asks for several things at once, so another request may have been quicker.
            desk = self._desks.get(person.id)
        if desk is None:
            desk = self._desks[person.id] = self._set_up(person, directory)
            desk.tasks = start(desk.jobs)
        desk.last_used = time.monotonic()
        return desk

    async def run(self) -> None:
        """A background job itself: clears the desks of people who are gone."""
        while True:
            await asyncio.sleep(LOOK_EVERY)
            for person_id, desk in list(self._desks.items()):
                if not desk.screens and time.monotonic() - desk.last_used > CLEAR_AFTER:
                    # Out of the list first. Whoever comes back while we wait gets a new desk.
                    del self._desks[person_id]
                    await stop(desk.tasks)

    async def clear(self, workspace_id: int) -> None:
        """Everybody in this company gets a new desk, because their systems were changed."""
        people = [who for who, desk in self._desks.items() if desk.workspace_id == workspace_id]
        desks = [self._desks.pop(person_id) for person_id in people]
        for desk in desks:
            desk.cleared.set()
        await stop([task for desk in desks for task in desk.tasks])

    async def close(self) -> None:
        tasks = [task for desk in self._desks.values() for task in desk.tasks]
        self._desks.clear()
        await stop(tasks)


def start(jobs: Sequence[Job]) -> list[asyncio.Task[None]]:
    tasks = [asyncio.create_task(job.run(), name=type(job).__name__) for job in jobs]
    for task in tasks:
        task.add_done_callback(_report_crash)
    return tasks


async def stop(tasks: Sequence[asyncio.Task[None]]) -> None:
    for task in tasks:
        task.cancel()
    # Wait until they have really stopped. Being cancelled is what we asked for, not a problem.
    await asyncio.gather(*tasks, return_exceptions=True)


def _report_crash(task: asyncio.Task[None]) -> None:
    """A background job that fails would otherwise disappear without a word."""
    if not task.cancelled() and (error := task.exception()):
        # Only the kind of error. Its message could contain what a customer said.
        log.critical("%s has stopped working: %s", task.get_name(), type(error).__name__)
