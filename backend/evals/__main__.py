"""Measures how often the AI fills in the right thing.

From the backend folder:

uv run python -m evals                               the model from your settings
uv run python -m evals --model gemini-3.8-flash      another one
uv run python -m evals --quick                       one question per call, for a first impression
uv run python -m evals --summaries                   the summaries instead of the forms
uv run python -m evals --company internet            only the calls to one sample company

How: each call in calls.py goes through the same code as a real one. After every line of the
customer the AI is asked, and its answer goes through our checks into a form. So this measures what
the support person would see, not what the AI says. It uses the tests' database, so your own calls
stay as they are. Don't run it together with the tests.

The AI doesn't answer the same way every time. So one run is an impression, not a proof: before you
decide that a change helped, repeat it. Without --quick this takes about 130 questions and 13
minutes. A free account allows about 15 questions per minute, and also has a limit per day.
"""

import argparse
import asyncio
import logging
import time
from collections.abc import Awaitable, Callable
from datetime import date
from uuid import UUID

from call_copilot.calls.service import CallService
from call_copilot.calls.tables import Speaker
from call_copilot.calls.updates import LiveUpdates
from call_copilot.calls.view import Call
from call_copilot.company.profile import Profile
from call_copilot.company.store import Company
from call_copilot.config import Settings
from call_copilot.database import Database, migrate
from call_copilot.directory import Contact, Customer, CustomerMatch, Effect, NewRequest
from call_copilot.forms.gemini import GeminiReader
from call_copilot.forms.reader import AiError, FormReader, Reading
from call_copilot.forms.service import FormService
from call_copilot.forms.tables import DraftStatus
from call_copilot.people.tables import BEFORE_LOGIN, TEAM
from call_copilot.sandbox.companies import COMPANIES, standard_profile
from call_copilot.wrapup.service import SummaryService
from evals.calls import CASES, TODAY, Case
from evals.score import Result, compare, report
from evals.summaries import SummaryResult, compare_summary, report_summaries
from tests.conftest import TEST_DATABASE_URL, forget_calls, open_database

TRIES = 6


class ExamSettings(Settings):
    def today(self) -> date:
        return TODAY


class StandardCompany(Company):
    """One of the sample companies, the way it is before an admin changes anything."""

    def __init__(self, database: Database, key: str) -> None:
        super().__init__(database, TEAM, standard_profile)
        self._profile = COMPANIES[key].profile

    async def profile(self) -> Profile:
        return self._profile


class OneCustomer:
    """A company that only knows the customer of this exam call."""

    def __init__(self, customer: Customer | None) -> None:
        self._customer = customer

    async def find_by_phone(self, phone: str) -> list[CustomerMatch]:
        return [self._customer] if self._customer else []

    async def find_by_order_number(self, number: str) -> CustomerMatch | None:
        return None

    async def get(self, customer_id: int) -> Customer | None:
        return self._customer

    async def file_request(self, customer_id: int, request: NewRequest, submission: UUID) -> str:
        raise NotImplementedError("Nothing is approved during an exam.")

    async def log_contact(self, customer_id: int, contact: Contact, submission: UUID) -> None:
        raise NotImplementedError("Nothing is saved during an exam.")

    @property
    def effects(self) -> frozenset[Effect]:
        return frozenset()

    def forget(self, customer_id: int) -> None: ...

    async def change_order(
        self, customer_id: int, number: str, effect: Effect, new_facts: dict[str, str | None]
    ) -> str | None:
        raise NotImplementedError("Nothing is changed during an exam.")


class Examiner:
    def __init__(self, reader: FormReader, settings: Settings, quick: bool) -> None:
        self._reader = reader
        self._settings = settings
        self._quick = quick
        self.seconds: list[float] = []  # how long each answer took

    async def take(self, database: Database, case: Case) -> Result:
        """Play one call, and compare the form at the end with the right one."""
        await forget_calls(database)
        directory, company = OneCustomer(case.customer), StandardCompany(database, case.company)
        calls = CallService(
            BEFORE_LOGIN, database, directory, company, LiveUpdates(), self._settings
        )
        profile = await company.profile()
        forms = FormService(database, calls, directory, company, self._settings)
        call = await calls.answer((await calls.ring("9000000000")).id)
        last = max(n for n, line in enumerate(case.said) if line.speaker is Speaker.CUSTOMER)
        for number, line in enumerate(case.said):
            call = await calls.hear(call.id, line.speaker, line.text)
            if line.speaker is Speaker.CUSTOMER and (not self._quick or number == last):
                await self._ask(forms, call, profile)
        final = await calls.end(call.id)
        assert final.draft is None or final.draft.status is DraftStatus.OPEN  # noqa: S101
        return compare(case, final.draft, final.policies)

    async def take_summary(self, database: Database, case: Case) -> SummaryResult:
        """Play the call to its end, let the AI sum it up, and compare."""
        await forget_calls(database)
        directory, company = OneCustomer(case.customer), StandardCompany(database, case.company)
        calls = CallService(
            BEFORE_LOGIN, database, directory, company, LiveUpdates(), self._settings
        )
        profile = await company.profile()
        summaries = SummaryService(database, calls, directory, company, self._settings)
        call = await calls.answer((await calls.ring("9000000000")).id)
        for line in case.said:
            await calls.hear(call.id, line.speaker, line.text)
        call = await calls.end(call.id)
        await summaries.write(call.id, await self._patiently(self._reader.sum_up, call, profile))
        final = await calls.current()
        return compare_summary(case.name, final.summary if final else None)

    async def _ask(self, forms: FormService, call: Call, profile: Profile) -> None:
        await forms.suggest(call.id, await self._patiently(self._reader.read, call, profile))

    async def _patiently[Reply](
        self, ask: Callable[[Reading], Awaitable[Reply]], call: Call, profile: Profile
    ) -> Reply:
        """Ask the AI, and ask again if it is too busy to answer."""
        reading = Reading(TODAY, call.customer, call.transcript, call.draft, profile)
        for attempt in range(TRIES):
            started = time.perf_counter()
            try:
                reply = await ask(reading)
            except AiError as error:
                # A long wait means the limit for today is used up.
                if attempt == TRIES - 1 or error.wait_seconds > 120:
                    raise
                # Google is often busy for a while, so wait longer each time: 5 seconds, 10, 20 ...
                wait = max(error.wait_seconds, 5 * 2**attempt)
                print(f"    {error.cause}, trying again in {wait:.0f} seconds")
                await asyncio.sleep(wait)
                continue
            self.seconds.append(time.perf_counter() - started)
            await asyncio.sleep(self._settings.ai_pause)
            return reply
        raise AssertionError("The loop above always ends in a reply or an error.")


async def exam(
    reader: FormReader, settings: Settings, cases: list[Case], quick: bool
) -> list[Result]:
    examiner = Examiner(reader, settings, quick)
    return await _all(examiner, examiner.take, reader, cases)


async def summary_exam(
    reader: FormReader, settings: Settings, cases: list[Case]
) -> list[SummaryResult]:
    examiner = Examiner(reader, settings, quick=True)
    return await _all(examiner, examiner.take_summary, reader, cases)


async def _all[R: (Result, SummaryResult)](
    examiner: Examiner,
    take: Callable[[Database, Case], Awaitable[R]],
    reader: FormReader,
    cases: list[Case],
) -> list[R]:
    results: list[R] = []
    async with open_database() as database:
        try:
            for case in cases:
                results.append(await take(database, case))
                print(f"  {case.name}: {len(results[-1].mistakes) or 'no'} mistakes")
        except AiError as error:
            print(f"Stopped after {len(results)} of {len(cases)} calls: {error.cause}. {error}")
        finally:
            await forget_calls(database)
            await reader.close()
    if examiner.seconds:
        average = sum(examiner.seconds) / len(examiner.seconds)
        print(f"\n{len(examiner.seconds)} questions, {average:.1f} seconds each on average")
    return results


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m evals")
    parser.add_argument("--model", help="the model to test, instead of the one in your settings")
    parser.add_argument("--quick", action="store_true", help="ask only once, after the last line")
    parser.add_argument("--summaries", action="store_true", help="test the call summaries")
    parser.add_argument("--only", default="", help="only calls with this text in their name")
    parser.add_argument("--company", choices=COMPANIES, help="only calls to this sample company")
    chosen = parser.parse_args()

    settings = ExamSettings()
    if not settings.gemini_api_key:
        raise SystemExit("There is no Gemini key yet. The README explains how to add one.")
    model = chosen.model or settings.ai_model
    cases = [
        case
        for case in CASES
        if chosen.only.lower() in case.name.lower() and chosen.company in (None, case.company)
    ]
    migrate(TEST_DATABASE_URL)
    # Also show what our own checks drop. That's how we found out that the AI had named the right
    # product, but without its order number, and that we were throwing the answer away.
    logging.basicConfig(format="    %(message)s")
    for name in ("forms", "wrapup"):
        logging.getLogger(f"call_copilot.{name}.service").setLevel(logging.INFO)
    print(f"{model}, {len(cases)} calls")
    reader = GeminiReader(settings.gemini_api_key.get_secret_value(), model)
    if chosen.summaries:
        print(report_summaries(asyncio.run(summary_exam(reader, settings, cases))))
    else:
        print(report(asyncio.run(exam(reader, settings, cases, chosen.quick))))


if __name__ == "__main__":
    main()
