"""Keeps the form up to date while people talk.

How: it listens to live updates, exactly like an open screen does. When the customer has said
something new, it asks the AI and hands the answer to forms/service.py.

Why not simply ask in `hear`, when a line is saved: the AI needs a few seconds. The transcript must
not wait for it, and it must not fail when the AI does.
"""

import asyncio
import logging

from call_copilot.calls.service import Call, CallService, ConflictError
from call_copilot.calls.tables import CallStatus, Speaker
from call_copilot.calls.updates import LiveUpdates
from call_copilot.config import Settings
from call_copilot.database import DATABASE_DOWN
from call_copilot.forms.reader import AiError, FormReader, Reading
from call_copilot.forms.service import FormService
from call_copilot.forms.tables import DraftStatus, Source

log = logging.getLogger(__name__)

RETRY_SECONDS = 2  # when the database is down
LONGEST_WAIT = 300  # when the AI is down or limited
TRIES_AFTER_THE_CALL = 3


class FormFiller:
    def __init__(
        self,
        reader: FormReader,
        calls: CallService,
        forms: FormService,
        updates: LiveUpdates,
        settings: Settings,
    ) -> None:
        self._reader = reader
        self._calls = calls
        self._forms = forms
        self._updates = updates
        self._settings = settings
        # What the AI has read already. Only kept in memory: after a restart it reads the call once
        # more, which costs one question and changes nothing that is already right.
        self._has_read: object = None
        self._failures = 0

    async def run(self) -> None:
        """Runs beside the web server for as long as the backend does (started in app.py)."""
        while True:
            try:
                await self._listen()
            except DATABASE_DOWN as error:
                log.error("form filling is waiting for the database: %s", type(error).__name__)
                await asyncio.sleep(RETRY_SECONDS)

    async def _listen(self) -> None:
        with self._updates.subscribe() as news:
            call = await self._calls.current()
            while True:
                if call is None or _to_read(call) in (None, self._has_read):
                    call = await news.get()  # nothing new for the AI, so wait until there is
                    continue
                pause = await self._read(call)
                await asyncio.sleep(pause)
                # People kept talking in the meantime. Several new lines become one question.
                if not news.empty():
                    call = news.get_nowait()

    async def _read(self, call: Call) -> float:
        """Ask the AI once. Returns how many seconds to leave it alone afterwards."""
        try:
            suggestion = await self._reader.read(
                Reading(self._settings.today(), call.customer, call.transcript, call.draft)
            )
        except AiError as error:
            self._failures += 1
            log.warning("call %s: the AI didn't answer: %s", call.id, error.cause)
            await self._calls.report_ai(str(error))
            if call.status is CallStatus.ENDED and self._failures >= TRIES_AFTER_THE_CALL:
                self._has_read = _to_read(call)  # give up, or this would go on all night
            # 5, 10, 20… seconds. Asking a struggling service again and again makes it worse.
            return min(max(error.wait_seconds, 5 * 2 ** (self._failures - 1)), LONGEST_WAIT)

        self._failures = 0
        await self._calls.report_ai(None)
        try:
            await self._forms.suggest(call.id, suggestion)
        except ConflictError:
            pass  # another call has come in, so nobody needs this answer any more
        self._has_read = _to_read(call)
        return self._settings.ai_pause


def _to_read(call: Call) -> object:
    """Everything that makes it worth asking the AI again. None if there is nothing to ask.

    Only the customer's lines count. They decide what the form says, and this halves the number of
    questions, which matters with a free account.
    """
    spoken = [line.number for line in call.transcript if line.speaker is Speaker.CUSTOMER]
    draft = call.draft
    if not spoken or (draft and draft.status is not DraftStatus.OPEN):
        return None  # after approving or discarding, a new form is up to the person
    # When a person picks a form, the AI fills in that one, from everything that was said before.
    picked = (draft.id, draft.kind) if draft and draft.chosen_by is Source.PERSON else None
    return call.id, spoken[-1], call.customer and call.customer.id, picked
