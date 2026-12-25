"""The open demo: everybody gets a company of their own, and nobody can use up the AI."""

import asyncio
from datetime import UTC, date, datetime, timedelta
from itertools import pairwise
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, update

from call_copilot.app import create_app
from call_copilot.calls.tables import CallRow
from call_copilot.config import Settings
from call_copilot.database import Database
from call_copilot.forms.checks import Change, Suggestion
from call_copilot.forms.reader import AiError, FormReader, Reading
from call_copilot.forms.shared import SharedAi
from call_copilot.people.sessions import Person, Sessions
from call_copilot.people.tables import DemoDayRow, PersonRow, Role, WorkspaceRow
from call_copilot.sandbox.companies.appliances.profile import PROFILE
from call_copilot.sandbox.tables import CustomerRow, OrderRow
from call_copilot.sandbox.visitors import Visitors
from tests.conftest import open_database
from tests.test_calls import ring
from tests.test_people import browser, in_database

SUNITA = "+919000000001"


@pytest.fixture
def visitor(client: TestClient) -> TestClient:
    return start_demo(client)


def start_demo(client: TestClient) -> TestClient:
    theirs = browser(client)
    assert (
        theirs.post("/api/session/demo", json={"company": "appliances"}).json()["role"] == "visitor"
    )
    return theirs


def test_a_visitor_finds_a_company_at_work(visitor: TestClient) -> None:
    calls = visitor.get("/api/history").json()["calls"]
    assert len(calls) == 10
    assert {call["handled_by"] for call in calls} == {"Priya Nair", "Arjun Das"}
    assert sum(call["seconds"] is None for call in calls) == 2  # missed ones
    for call in calls:
        opened = visitor.get(f"/api/history/{call['id']}").json()["call"]
        if call["seconds"] is None:
            continue
        lines = {line["number"]: line["text"] for line in opened["transcript"]}
        forms = [opened["draft"]["fields"]] if opened["draft"] else []
        for field in [f for fields in [*forms, opened["summary"]["fields"]] for f in fields]:
            if field["quote"]:  # each quote can really be found in the line it points at
                assert field["quote"] in lines[field["line"]]
        assert opened["customer"]["name"] == call["customer_name"]


def test_the_references_in_past_calls_exist(visitor: TestClient) -> None:
    for call in visitor.get("/api/history").json()["calls"]:
        if call["reference"]:
            opened = visitor.get(f"/api/history/{call['id']}").json()["call"]
            references = [request["reference"] for request in opened["customer"]["requests"]]
            assert call["reference"] in references


def test_visitors_never_meet(client: TestClient, visitor: TestClient) -> None:
    other = start_demo(client)
    ring(visitor, SUNITA)
    mine = {c["id"]: c["name"] for c in visitor.get("/api/customers").json()}
    theirs = {c["id"]: c["name"] for c in other.get("/api/customers").json()}
    assert set(mine.values()) == set(theirs.values())
    assert not set(mine) & set(theirs)
    # Neither by guessing a number, nor in what belongs to the team.
    their_customer = next(iter(theirs))
    their_call = other.get("/api/history").json()["calls"][0]["id"]
    for one in (visitor, client):
        assert one.get(f"/api/customers/{their_customer}").status_code == 404
        assert one.get(f"/api/history/{their_call}").status_code == 404
    assert visitor.get("/api/customers/1").status_code == 404
    assert client.get("/api/history").json()["calls"] == []

    todos = other.get("/api/overview").json()["todos"]
    promise = next(todo["contact_id"] for todo in todos if todo["contact_id"])
    done = {"done": True}
    assert visitor.post(f"/api/promises/{promise}/done", json=done).status_code == 404
    # The reference exists in every copy, so only the visitor's own one may close.
    assert visitor.post("/api/requests/RQ2012/done", json=done).status_code == 200
    still_open = [todo["reference"] for todo in other.get("/api/overview").json()["todos"]]
    assert "RQ2012" in still_open


def test_a_visitor_cannot_do_what_the_team_can(visitor: TestClient) -> None:
    assert visitor.get("/api/team").status_code == 403
    body = {"current": "", "new": "three random words"}
    assert visitor.post("/api/session/password", json=body).status_code == 409


def test_a_visitor_only_gets_recorded_calls(settings: Settings, cookies: dict[str, str]) -> None:
    def dial(role: str, voice: str) -> Any:
        raise AssertionError("nobody should be dialled")

    with TestClient(create_app(settings, dial=dial), cookies=cookies) as team:
        assert team.get("/api/sandbox/callers").json()["can_talk"]
        visitor = start_demo(team)
        assert not visitor.get("/api/sandbox/callers").json()["can_talk"]
        live = {"phone": SUNITA, "live": True}
        assert visitor.post("/api/sandbox/calls", json=live).status_code == 409


def test_nobody_starts_demos_all_day(settings: Settings, cookies: dict[str, str]) -> None:
    few = settings.model_copy(update={"demo_per_hour": 2})
    with TestClient(create_app(few)) as client:
        assert [
            client.post("/api/session/demo", json={"company": "appliances"}).status_code
            for _ in range(3)
        ] == [200, 200, 429]
    full = settings.model_copy(update={"demo_visitors": 1})  # and one is here already
    with TestClient(create_app(full)) as client:
        assert client.post("/api/session/demo", json={"company": "appliances"}).status_code == 409


def test_the_demo_can_be_switched_off(settings: Settings) -> None:
    for changes in ({"open_demo": False}, {"environment": "production"}):
        with TestClient(create_app(settings.model_copy(update=changes))) as client:
            assert not client.get("/api/info").json()["demo"]
            assert (
                client.post("/api/session/demo", json={"company": "appliances"}).status_code == 404
            )


def test_old_demos_disappear_with_everything_in_them(
    settings: Settings, visitor: TestClient
) -> None:
    visitor.post("/api/session/end")  # whoever leaves can't come back, so it expires right away
    assert visitor.get("/api/session").json() is None

    async def clean(database: Database) -> list[int]:
        async with database.begin() as session:
            ago = datetime.now(UTC) - timedelta(hours=2)
            await session.execute(
                update(WorkspaceRow)
                .where(WorkspaceRow.expires_at.is_not(None))
                .values(expires_at=ago)
            )
        job = asyncio.create_task(Visitors(database, Sessions(database), settings).run())
        async with asyncio.timeout(10):
            while await count(database, WorkspaceRow) > 1:  # noqa: ASYNC110
                await asyncio.sleep(0.05)
        job.cancel()
        return [await count(database, table) for table in (CallRow, OrderRow)]

    orders_of_the_team = in_database(
        lambda database: count_where(database, OrderRow, CustomerRow.workspace_id == 1)
    )
    assert in_database(clean) == [0, orders_of_the_team]


async def count(database: Database, table: Any) -> int:
    async with database.session() as session:
        return await session.scalar(select(func.count()).select_from(table)) or 0


async def count_where(database: Database, table: Any, rule: Any) -> int:
    async with database.session() as session:
        query = select(func.count()).select_from(table).join(CustomerRow).where(rule)
        return await session.scalar(query) or 0


# ---------- The shared AI ----------


class CountingAi:
    """Stands in for Gemini, and counts how often it is asked."""

    def __init__(self) -> None:
        self.asked = 0
        self.asked_at: list[float] = []

    async def read(self, reading: Reading) -> Suggestion:
        self.asked += 1
        self.asked_at.append(asyncio.get_running_loop().time())
        return Suggestion(form=None, changes=[])

    async def sum_up(self, reading: Reading) -> list[Change]:
        self.asked += 1
        return []

    async def close(self) -> None: ...


def reading(day: int) -> Reading:
    """A different day makes a different question."""
    return Reading(date(2026, 1, day), None, [], None, PROFILE)


def with_visitors(
    settings: Settings, number: int, scenario: Any, ai: FormReader, **changes: Any
) -> None:
    """Runs `scenario` with the shared AI and as many visitors as asked for."""

    async def run() -> None:
        async with open_database() as database:
            now = datetime.now(UTC)
            people = []
            async with database.begin() as session:
                await session.execute(DemoDayRow.__table__.delete())  # type: ignore[attr-defined]
                for _ in range(number):
                    workspace = WorkspaceRow(created_at=now, expires_at=now + timedelta(hours=1))
                    session.add(workspace)
                    await session.flush()
                    person = PersonRow(
                        workspace_id=workspace.id, name="You", role=Role.VISITOR, created_at=now
                    )
                    session.add(person)
                    await session.flush()
                    people.append(Person.model_validate(person))
            shared = SharedAi(ai, database, settings.model_copy(update=changes))
            await scenario([shared.for_person(person) for person in people])

    asyncio.run(run())


def test_the_same_question_is_asked_only_once(settings: Settings) -> None:
    ai = CountingAi()

    async def scenario(readers: list[FormReader]) -> None:
        for reader in readers:
            await reader.read(reading(1))
            await reader.sum_up(reading(1))
        assert ai.asked == 2
        await readers[0].read(reading(2))
        assert ai.asked == 3

    with_visitors(settings, 3, scenario, ai)


def test_each_visitor_has_a_limit(settings: Settings) -> None:
    ai = CountingAi()

    async def scenario(readers: list[FormReader]) -> None:
        for day in (1, 2):
            await readers[0].read(reading(day))
        with pytest.raises(AiError, match="by hand"):
            await readers[0].read(reading(3))
        await readers[0].read(reading(1))  # already known, so it costs nothing
        await readers[1].read(reading(3))  # and somebody else still has all of theirs
        assert ai.asked == 3

    with_visitors(settings, 2, scenario, ai, demo_ai_per_visitor=2)


def test_all_visitors_together_have_a_limit_per_day(settings: Settings) -> None:
    ai = CountingAi()

    async def scenario(readers: list[FormReader]) -> None:
        questions = [reader.read(reading(day)) for day, reader in enumerate(readers, start=1)]
        results = await asyncio.gather(*questions, return_exceptions=True)
        assert sum(isinstance(result, AiError) for result in results) == 2
        assert ai.asked == 3

    with_visitors(settings, 5, scenario, ai, demo_ai_per_day=3)


def test_questions_go_out_one_after_another(settings: Settings) -> None:
    ai = CountingAi()

    async def scenario(readers: list[FormReader]) -> None:
        await asyncio.gather(*(reader.read(reading(n)) for n, reader in enumerate(readers, 1)))
        gaps = [later - earlier for earlier, later in pairwise(ai.asked_at)]
        assert min(gaps) > 0.08

    with_visitors(settings, 3, scenario, ai, ai_pause=0.1)
