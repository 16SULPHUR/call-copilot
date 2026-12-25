"""One AI account, shared by everybody who is on the phone.

Each person has their own `FormFiller`, and none knows about the others. This is the place where
their questions meet. It sees to three things:

1. Questions go out one after another, with a pause, so we stay within the limit per minute.
2. Visitors of the demo can't use up the limit per day, which the team needs as well.
3. Visitors mostly ring the same sample callers. The same question on the same day has the same
   answer, so it is asked once and then remembered.

How: `SharedAi.for_person` returns something that looks like any other `FormReader`. So the form
filler works with it as if it had the AI to itself. This is called a wrapper, or decorator.
"""

import asyncio
import time
from collections.abc import Awaitable, Callable
from typing import Any, cast

from sqlalchemy import update
from sqlalchemy.dialects.postgresql import insert

from call_copilot.config import Settings
from call_copilot.database import Database
from call_copilot.forms.checks import Change, Suggestion
from call_copilot.forms.reader import AiError, FormReader, Reading, instructions, question
from call_copilot.people.sessions import Person
from call_copilot.people.tables import DemoDayRow, WorkspaceRow
from call_copilot.wrapup import writer

REMEMBER_AT_MOST = 500  # answers
USED_UP = (
    "The demo's free AI questions are used up for now. You can still fill in everything by hand, "
    "exactly as you could correct the AI."
)


class SharedAi:
    def __init__(self, reader: FormReader, database: Database, settings: Settings) -> None:
        self.reader = reader
        self._database = database
        self._settings = settings
        self._turn = asyncio.Lock()
        self._free_at = 0.0  # when the next question may go out
        self._remembered: dict[str, Any] = {}

    def for_person(self, person: Person) -> FormReader:
        return VisitorsReader(self, person.workspace_id) if person.is_visitor else TeamReader(self)

    async def wait_for_turn(self) -> None:
        # The lock makes people queue up here. Only the waiting is one at a time, not the answers.
        async with self._turn:
            await asyncio.sleep(max(0.0, self._free_at - time.monotonic()))
            self._free_at = time.monotonic() + self._settings.ai_pause

    async def remembered[Answer](
        self, key: str, workspace_id: int, ask: Callable[[], Awaitable[Answer]]
    ) -> Answer:
        if key in self._remembered:
            return cast(Answer, self._remembered[key])
        await self._pay(workspace_id)
        await self.wait_for_turn()
        answer = await ask()
        self._remembered[key] = answer
        if len(self._remembered) > REMEMBER_AT_MOST:
            del self._remembered[next(iter(self._remembered))]  # the oldest
        return answer

    async def _pay(self, workspace_id: int) -> None:
        """Count one question. Raises `AiError` when this visitor or this day has none left.

        Counted in the database, so a restart doesn't hand out a second helping. Each change says
        "add one, but only below the limit". So two visitors can't both take the last question.
        """
        settings, today = self._settings, self._settings.today()
        mine = (
            update(WorkspaceRow)
            .where(WorkspaceRow.id == workspace_id)
            .where(WorkspaceRow.ai_questions < settings.demo_ai_per_visitor)
            .values(ai_questions=WorkspaceRow.ai_questions + 1)
            .returning(WorkspaceRow.id)
        )
        everyones = (
            insert(DemoDayRow)
            .values(day=today, ai_questions=1)
            .on_conflict_do_update(
                index_elements=[DemoDayRow.day],
                set_={"ai_questions": DemoDayRow.ai_questions + 1},
                where=DemoDayRow.ai_questions < settings.demo_ai_per_day,
            )
            .returning(DemoDayRow.day)
        )
        async with self._database.begin() as session:
            for change in (mine, everyones):
                if await session.scalar(change) is None:
                    raise AiError(USED_UP, "the demo's limit is reached")


class TeamReader:
    """Has every method of `FormReader`. It only waits for its turn."""

    def __init__(self, ai: SharedAi) -> None:
        self._ai = ai

    async def read(self, reading: Reading) -> Suggestion:
        await self._ai.wait_for_turn()
        return await self._ai.reader.read(reading)

    async def sum_up(self, reading: Reading) -> list[Change]:
        await self._ai.wait_for_turn()
        return await self._ai.reader.sum_up(reading)

    async def close(self) -> None:
        """Nothing to do here. The others still need the connection. app.py closes it."""


class VisitorsReader(TeamReader):
    """The same for somebody who tries the demo, with a limit and a memory."""

    def __init__(self, ai: SharedAi, workspace_id: int) -> None:
        super().__init__(ai)
        self._workspace_id = workspace_id

    async def read(self, reading: Reading) -> Suggestion:
        # The key is the whole text that the AI would get, so only an identical question matches.
        return await self._ai.remembered(
            f"form: {instructions(reading.profile)}{question(reading)}",
            self._workspace_id,
            lambda: self._ai.reader.read(reading),
        )

    async def sum_up(self, reading: Reading) -> list[Change]:
        return await self._ai.remembered(
            f"summary: {writer.instructions(reading.profile)}{writer.question(reading)}",
            self._workspace_id,
            lambda: self._ai.reader.sum_up(reading),
        )
