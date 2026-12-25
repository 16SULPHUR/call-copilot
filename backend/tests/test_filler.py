"""When the AI is asked, and what happens when it doesn't answer. The AI here is a stand-in."""

import asyncio
from collections.abc import Awaitable, Callable
from typing import Any

from fastapi.testclient import TestClient

from call_copilot.app import create_app
from call_copilot.calls.service import CallService
from call_copilot.calls.tables import Speaker
from call_copilot.calls.updates import LiveUpdates
from call_copilot.calls.view import Call
from call_copilot.config import Settings
from call_copilot.forms import filler as filler_module
from call_copilot.forms.checks import Change, Suggestion
from call_copilot.forms.filler import FormFiller
from call_copilot.forms.reader import AiError, Reading
from call_copilot.forms.service import FormService
from call_copilot.people.tables import TEAM
from call_copilot.sandbox.directory import SandboxDirectory
from call_copilot.wrapup.service import SummaryService
from tests.conftest import TESTER, forget_calls, open_database, the_company
from tests.test_calls import ring
from tests.test_forms import LATE, SUNITA

NOTHING = Suggestion(form=None, changes=[])


class PretendAi:
    """Answers what the test tells it to, but only when the test says so."""

    def __init__(self) -> None:
        self.questions: asyncio.Queue[Reading] = asyncio.Queue()
        self.answers: asyncio.Queue[Suggestion | AiError] = asyncio.Queue()
        self.summaries: asyncio.Queue[Reading] = asyncio.Queue()
        self.written: asyncio.Queue[list[Change] | AiError] = asyncio.Queue()

    async def read(self, reading: Reading) -> Suggestion:
        self.questions.put_nowait(reading)
        answer = await self.answers.get()
        if isinstance(answer, AiError):
            raise answer
        return answer

    async def sum_up(self, reading: Reading) -> list[Change]:
        self.summaries.put_nowait(reading)
        answer = await self.written.get()
        if isinstance(answer, AiError):
            raise answer
        return answer

    async def asked(self) -> list[str]:
        """Wait for the next question, and return the conversation in it."""
        return [line.text for line in (await self.questions.get()).transcript]

    async def close(self) -> None: ...


Scenario = Callable[[CallService, FormService, PretendAi, Call], Awaitable[None]]


def with_filler(settings: Settings, scenario: Scenario) -> None:
    """Runs the scenario in an answered call, while the form filler works in the background."""

    async def start() -> None:
        async with asyncio.timeout(20), open_database() as database:
            await forget_calls(database)
            updates, directory, ai = LiveUpdates(), SandboxDirectory(database, TEAM), PretendAi()
            calls = CallService(
                TESTER, database, directory, the_company(database), updates, settings
            )
            forms = FormService(database, calls, directory, the_company(database), settings)
            summaries = SummaryService(database, calls, directory, the_company(database), settings)
            call = await calls.answer((await calls.ring(SUNITA)).id)
            working = asyncio.create_task(
                FormFiller(
                    ai, calls, forms, summaries, updates, the_company(database), settings
                ).run()
            )
            try:
                await scenario(calls, forms, ai, call)
                assert not working.done()
            finally:
                working.cancel()

    asyncio.run(start())


def sentence() -> list[Change]:
    return [Change(field="summary", value="The mixer is late.")]


async def until(calls: CallService, test: Callable[[Call], bool]) -> Call:
    """Wait until the call looks as expected. If it never does, `with_filler` gives up."""
    while True:
        call = await calls.current()
        if call and test(call):
            return call
        await asyncio.sleep(0.01)


def test_several_new_lines_become_one_question(settings: Settings) -> None:
    async def scenario(calls: CallService, _: FormService, ai: PretendAi, call: Call) -> None:
        await calls.hear(call.id, Speaker.SUPPORT, "Namaste")
        await calls.hear(call.id, Speaker.CUSTOMER, "one")
        assert await ai.asked() == ["Namaste", "one"]  # not asked for the greeting alone
        # They go on talking while the AI is still thinking about the first line.
        await calls.hear(call.id, Speaker.CUSTOMER, "abhi tak nahi aaya")
        await calls.hear(call.id, Speaker.CUSTOMER, "three")
        ai.answers.put_nowait(LATE)
        assert await ai.asked() == ["Namaste", "one", "abhi tak nahi aaya", "three"]
        ai.answers.put_nowait(NOTHING)

        await until(calls, lambda c: c.draft is not None)
        await calls.hear(call.id, Speaker.SUPPORT, "Theek hai")
        await calls.hear(call.id, Speaker.CUSTOMER, "five")
        assert len(await ai.asked()) == 6
        assert ai.questions.empty()  # so nothing was asked for the support person's line

    with_filler(settings, scenario)


def test_the_last_words_before_hanging_up_still_count(settings: Settings) -> None:
    async def scenario(calls: CallService, _: FormService, ai: PretendAi, call: Call) -> None:
        await calls.hear(call.id, Speaker.CUSTOMER, "Hello")
        await ai.asked()
        await calls.hear(call.id, Speaker.CUSTOMER, "abhi tak nahi aaya")
        await calls.end(call.id)
        ai.answers.put_nowait(NOTHING)
        assert len(await ai.asked()) == 2
        ai.answers.put_nowait(LATE)
        ended = await until(calls, lambda c: c.draft is not None)
        assert ended.ended_at is not None

    with_filler(settings, scenario)


def test_a_form_picked_by_hand_is_filled_from_everything_said_before(settings: Settings) -> None:
    async def scenario(calls: CallService, forms: FormService, ai: PretendAi, call: Call) -> None:
        await calls.hear(call.id, Speaker.CUSTOMER, "kal call karna")
        await ai.asked()
        ai.answers.put_nowait(NOTHING)
        await forms.choose(call.id, "callback")
        question = await ai.questions.get()
        assert question.draft is not None
        assert question.draft.kind == "callback"
        reason = Change(field="reason", quote="call karna", value="Wants a call")
        ai.answers.put_nowait(Suggestion(form="callback", changes=[reason]))
        await until(calls, lambda c: bool(c.draft and c.draft.fields[0].value == "Wants a call"))

        await forms.discard(call.id)
        await calls.hear(call.id, Speaker.CUSTOMER, "aur ek baat")
        await asyncio.sleep(0.2)
        assert ai.questions.empty()  # the person doesn't want a form, so the AI isn't asked

    with_filler(settings, scenario)


def test_the_screen_hears_when_the_ai_is_gone_and_when_it_is_back(
    settings: Settings, monkeypatch: Any
) -> None:
    waited = []

    async def no_wait(seconds: float) -> None:
        waited.append(seconds)
        await sleep(0)

    sleep = asyncio.sleep
    monkeypatch.setattr(filler_module.asyncio, "sleep", no_wait)

    async def scenario(calls: CallService, _: FormService, ai: PretendAi, call: Call) -> None:
        await calls.hear(call.id, Speaker.CUSTOMER, "abhi tak nahi aaya")
        await ai.asked()
        await calls.hear(call.id, Speaker.CUSTOMER, "two")
        ai.answers.put_nowait(AiError("Not answering", "Timeout"))
        # It tries again by itself, with everything that was said by then.
        assert await ai.asked() == ["abhi tak nahi aaya", "two"]
        assert (
            await until(calls, lambda c: c.ai_problem is not None)
        ).ai_problem == "Not answering"
        ai.answers.put_nowait(AiError("Limit", "429", wait_seconds=21))
        await ai.asked()
        ai.answers.put_nowait(AiError("Limit", "429", wait_seconds=86_400))
        await ai.asked()
        ai.answers.put_nowait(LATE)
        back = await until(calls, lambda c: c.draft is not None)
        assert back.ai_problem is None
        # 5 seconds by itself, then what Google asked for, but never a whole day.
        assert [s for s in waited if s >= 5] == [5, 21, 300]

    with_filler(settings, scenario)


def test_it_stops_asking_when_the_call_is_over_and_the_ai_stays_away(
    settings: Settings, monkeypatch: Any
) -> None:
    sleep = asyncio.sleep
    monkeypatch.setattr(filler_module.asyncio, "sleep", lambda _: sleep(0))

    async def scenario(calls: CallService, forms: FormService, ai: PretendAi, call: Call) -> None:
        await forms.choose(call.id, "callback")
        await calls.hear(call.id, Speaker.CUSTOMER, "Hello")
        await calls.end(call.id)
        for _ in range(filler_module.TRIES_AFTER_THE_CALL):
            await ai.asked()
            ai.answers.put_nowait(AiError("Not answering", "Timeout"))
        await sleep(0.2)
        assert ai.questions.empty()

    with_filler(settings, scenario)


def test_without_a_key_the_screen_says_so_and_forms_work_by_hand(client: TestClient) -> None:
    call = ring(client, SUNITA)
    assert "no Gemini key" in call["ai_problem"]
    client.post(f"/api/calls/{call['id']}/answer")
    opened = client.post(f"/api/calls/{call['id']}/form", json={"kind": "complaint"})
    assert opened.json()["draft"]["status"] == "open"


def test_the_whole_backend_with_an_ai(client: TestClient, settings: Settings) -> None:
    """`client` only makes sure that there are no old calls, and that we are signed in."""

    class Eager(PretendAi):
        async def read(self, reading: Reading) -> Suggestion:
            return LATE

    fast = settings.model_copy(update={"play_speed": 1_000_000})
    with TestClient(create_app(fast, Eager()), cookies=client.cookies) as backend:
        with backend.websocket_connect("/api/calls/live") as screen:
            screen.receive_json()
            call = ring(backend, SUNITA)
            assert call["ai_problem"] is None
            backend.post(f"/api/calls/{call['id']}/answer")
            topic = None
            while topic != "late_delivery":  # it needs the third line of the conversation
                draft = screen.receive_json()["draft"]
                topic = draft and draft["fields"][0]["value"]
        assert draft["fields"][0]["quote"] == "abhi tak nahi aaya"


def test_after_the_form_the_summary_is_written_once(settings: Settings) -> None:
    async def scenario(calls: CallService, _: FormService, ai: PretendAi, call: Call) -> None:
        await calls.hear(call.id, Speaker.CUSTOMER, "abhi tak nahi aaya")
        await ai.asked()
        ended = await calls.end(call.id)
        assert ended.summary
        assert not ended.summary.written
        assert ai.summaries.empty()  # the form's last words come first
        ai.answers.put_nowait(LATE)
        reading = await ai.summaries.get()
        assert [line.text for line in reading.transcript] == ["abhi tak nahi aaya"]
        ai.written.put_nowait(sentence())
        done = await until(calls, lambda c: bool(c.summary and c.summary.written))
        assert done.summary
        assert done.summary.fields[0].value == "The mixer is late."
        await asyncio.sleep(0.2)
        assert ai.summaries.empty()

    with_filler(settings, scenario)


def test_a_summary_finished_by_hand_no_longer_needs_the_ai(settings: Settings) -> None:
    async def scenario(calls: CallService, _: FormService, ai: PretendAi, call: Call) -> None:
        await calls.hear(call.id, Speaker.CUSTOMER, "Hello")
        await ai.asked()
        ai.answers.put_nowait(NOTHING)
        await calls.end(call.id)
        await ai.summaries.get()
        async with open_database() as database:
            directory = SandboxDirectory(database, TEAM)
            await SummaryService(database, calls, directory, the_company(database), settings).skip(
                call.id
            )
        ai.written.put_nowait(sentence())  # too late, and that is no problem
        newer = await calls.answer((await calls.ring(SUNITA)).id)
        await calls.hear(newer.id, Speaker.CUSTOMER, "Hello again")
        assert await ai.asked() == ["Hello again"]

    with_filler(settings, scenario)


def test_the_summary_has_three_tries_of_its_own(settings: Settings, monkeypatch: Any) -> None:
    sleep = asyncio.sleep
    monkeypatch.setattr(filler_module.asyncio, "sleep", lambda _: sleep(0))

    async def scenario(calls: CallService, _: FormService, ai: PretendAi, call: Call) -> None:
        await calls.hear(call.id, Speaker.CUSTOMER, "Hello")
        await calls.end(call.id)
        for _ in range(filler_module.TRIES_AFTER_THE_CALL):
            await ai.asked()
            ai.answers.put_nowait(AiError("Not answering", "Timeout"))
        for _ in range(filler_module.TRIES_AFTER_THE_CALL):
            await ai.summaries.get()
            ai.written.put_nowait(AiError("Not answering", "Timeout"))
        await sleep(0.2)
        assert ai.summaries.empty()
        current = await calls.current()
        assert current
        assert current.ai_problem == "Not answering"

    with_filler(settings, scenario)
