"""Connecting a store or a help desk on the Connections page."""

import asyncio
import json
from collections.abc import Iterator
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import httpx2
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr, ValidationError
from sqlalchemy import delete, select, text
from starlette.websockets import WebSocketDisconnect

from call_copilot import __main__ as commands
from call_copilot.api.signed_in import TRY_LATER
from call_copilot.app import create_app
from call_copilot.config import Settings
from call_copilot.connections.choices import connections
from call_copilot.connections.manager import UNREADABLE, forget, unreadable
from call_copilot.connections.previews import Checks
from call_copilot.connections.previews import previews as make_previews
from call_copilot.connections.safe import Safe, UnreadableError, new_secret_key
from call_copilot.connections.tables import ConnectionRow, Kind
from call_copilot.directory import CompanyDownError
from call_copilot.people.sessions import Person
from call_copilot.people.tables import TEAM, Role
from call_copilot.sandbox import demo_data
from call_copilot.sandbox.companies import standard_profile
from call_copilot.sandbox.directory import SandboxDirectory
from tests.conftest import open_database
from tests.pretend_hub import KEY, PretendHub
from tests.pretend_shop import PretendShop
from tests.test_people import browser, colleague

HUB = {"key": KEY}
SHOP = {"store": "pretend.myshopify.com", "client_id": "our-id", "client_secret": "our-secret"}
LIVE = "/api/calls/live"


class Internet:
    """Everything our server can reach in these tests. Anything else fails the test."""

    def __init__(self) -> None:
        self.hub, self.shop = PretendHub(), PretendShop()

    def answer(self, request: httpx2.Request) -> httpx2.Response:
        match request.url.host:
            case "api.hubapi.com":
                return self.hub.answer(request)
            case "pretend.myshopify.com":
                return self.shop.answer(request)
        raise AssertionError(f"Nobody should have asked {request.url.host}")


@pytest.fixture
def internet() -> Internet:
    return Internet()


async def forget_all() -> None:
    async with open_database() as database, database.begin() as session:
        await session.execute(delete(ConnectionRow))


@pytest.fixture
def ready(settings: Settings) -> Iterator[Settings]:
    """Settings with a secret key, and nothing connected before or after the test."""
    asyncio.run(forget_all())
    yield settings.model_copy(update={"secret_key": SecretStr(new_secret_key())})
    asyncio.run(forget_all())


@pytest.fixture
def client(ready: Settings, cookies: dict[str, str], internet: Internet) -> Iterator[TestClient]:
    network = httpx2.MockTransport(internet.answer)
    with TestClient(create_app(ready, internet=network), cookies=cookies) as client:
        yield client


def connect(client: TestClient, service: str, values: dict[str, str]) -> httpx2.Response:
    return client.post(f"/api/connections/{service}", json={"values": values})  # type: ignore[return-value]


def now(client: TestClient) -> dict[str, Any]:
    page = client.get("/api/connections").json()
    return {choice["kind"]: choice["now"] for choice in page["choices"]}


# ---------- The safe ----------


def test_only_the_same_key_and_label_open_it() -> None:
    safe = Safe(new_secret_key())
    locked = safe.lock({"key": "very-private"}, "1 hubspot")
    assert b"private" not in locked
    assert safe.unlock(locked, "1 hubspot") == {"key": "very-private"}
    assert safe.lock({"key": "very-private"}, "1 hubspot") != locked
    changed = locked[:-1] + bytes([locked[-1] ^ 1])
    for other, content, whose in (
        (Safe(new_secret_key()), locked, "1 hubspot"),
        (safe, locked, "2 hubspot"),
        (safe, changed, "1 hubspot"),
        (safe, b"", "1 hubspot"),
    ):
        with pytest.raises(UnreadableError):
            other.unlock(content, whose)


def test_a_secret_key_made_by_hand_is_refused() -> None:
    for wrong in ("password", "ä" * 32, "c2hvcnQ="):
        with pytest.raises(ValidationError, match="not by hand") as problem:
            Settings(_env_file=None, secret_key=wrong)  # type: ignore[call-arg, arg-type]
        assert wrong not in str(problem.value)
    empty = Settings(_env_file=None, secret_key="")  # type: ignore[call-arg, arg-type]
    assert empty.secret_key is None


def test_the_command_adds_a_key_once_and_never_shows_it(
    settings: Settings, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    file = tmp_path / ".env"
    file.write_text("COPILOT_PORT=8000", encoding="utf-8")  # no line break at the end
    commands.secret_key(settings, file)
    first, second = file.read_text(encoding="utf-8").splitlines()
    assert first == "COPILOT_PORT=8000"
    made = second.removeprefix("COPILOT_SECRET_KEY=")
    assert made not in capsys.readouterr().out
    theirs = Settings(_env_file=file)  # type: ignore[call-arg]
    assert theirs.secret_key and theirs.secret_key.get_secret_value() == made
    commands.secret_key(theirs, file)
    assert len(file.read_text(encoding="utf-8").splitlines()) == 2


# ---------- Connecting ----------


def test_connecting_a_help_desk(client: TestClient, internet: Internet, ready: Settings) -> None:
    assert now(client) == {"store": None, "help_desk": None}
    reply = connect(client, "hubspot", {"key": f" {KEY}\n"})  # the way people copy things
    assert reply.status_code == 200, reply.text
    its = now(client)["help_desk"]
    assert (its["name"], its["account"], its["by"]) == ("HubSpot", "Account 4711", "Tess Ter")
    assert KEY not in client.get("/api/connections").text
    assert "copilot_kind" in internet.hub.fields["tickets"]  # it is prepared as well
    assert client.get("/api/company").json()["help_desk"] == "HubSpot"

    # A form goes there now.
    call = client.post("/api/sandbox/calls", json={"phone": "9000000001"}).json()
    address = f"/api/calls/{call['id']}"
    client.post(f"{address}/answer")
    client.post(f"{address}/form", json={"kind": "callback"})
    values = {"reason": "Delivery date", "call_on": str(ready.today() + timedelta(days=5))}
    body = {"kind": "callback", "values": values}
    approved = client.post(f"{address}/form/approve", json=body)
    assert approved.status_code == 200, approved.text
    assert len(internet.hub.records["tickets"]) == 1


def test_connecting_a_store(client: TestClient, internet: Internet) -> None:
    pasted = {**SHOP, "store": "https://Pretend.myshopify.com/admin"}
    assert connect(client, "shopify", pasted).status_code == 200
    assert now(client)["store"]["account"] == "Pretend shop"
    assert client.get("/api/customers").json() == []  # the made-up ones are gone
    # The two are independent of each other.
    assert connect(client, "hubspot", HUB).status_code == 200
    assert client.get("/api/customers").json() == []


def test_the_keys_in_the_database_are_encrypted(client: TestClient) -> None:
    connect(client, "shopify", SHOP)

    async def read() -> str:
        async with open_database() as database, database.session() as session:
            row = (await session.execute(text("SELECT * FROM copilot.connections"))).one()
            return str(tuple(row)) + bytes(row.keys).decode("latin-1")

    saved = asyncio.run(read())
    assert "Pretend shop" in saved
    assert "our-secret" not in saved and "our-id" not in saved


def test_wrong_keys_are_not_saved(client: TestClient, internet: Internet) -> None:
    internet.hub.key_is_good = False
    reply = connect(client, "hubspot", HUB)
    assert reply.status_code == 422
    assert reply.json()["detail"] == (
        "HubSpot doesn't accept this. Check that you copied all of it."
    )
    internet.hub.key_is_good, internet.hub.missing = True, "crm.objects.tickets.write"
    reply = connect(client, "hubspot", HUB)
    assert (reply.status_code, "may not do this" in reply.text) == (503, True)
    internet.hub.missing, internet.hub.down = "", True
    assert connect(client, "hubspot", HUB).status_code == 503
    assert now(client)["help_desk"] is None


@pytest.mark.parametrize(
    ("service", "values", "problem"),
    [
        ("hubspot", {}, "Fill in: Service key"),
        ("hubspot", {"key": "two words"}, "Copy it once more"),
        ("hubspot", {"key": "x" * 501}, "Copy it once more"),
        ("shopify", {**SHOP, "store": "127.0.0.1:8000"}, "has to look like"),
        ("shopify", {**SHOP, "store": "evil.com/x.myshopify.com"}, "has to look like"),
        ("shopify", {**SHOP, "store": "x.myshopify.com.evil.com"}, "has to look like"),
        ("shopify", {**SHOP, "store": "me@evil.com#.myshopify.com"}, "has to look like"),
        (
            "zoho",
            {"place": "evil.com", "client_id": "a", "client_secret": "b", "code": "c"},
            "choose one from the list",
        ),
    ],
)
def test_keys_only_go_to_the_service_itself(
    client: TestClient, internet: Internet, service: str, values: dict[str, str], problem: str
) -> None:
    reply = connect(client, service, values)
    assert reply.status_code == 422
    assert problem in reply.json()["detail"]
    assert internet.hub.requests == internet.shop.questions == []


def test_an_unknown_service_and_nothing_to_disconnect(client: TestClient) -> None:
    assert connect(client, "excel", {}).status_code == 404
    assert client.post("/api/connections/store/check").status_code == 404
    assert client.post("/api/connections/store/disconnect").status_code == 404
    assert client.post("/api/connections/kitchen/disconnect").status_code == 422


def test_only_admins_may(client: TestClient) -> None:
    support = colleague(client)
    visitor = browser(client)
    assert visitor.post("/api/session/demo", json={"company": "appliances"}).status_code == 200
    for person in (support, visitor):
        assert person.get("/api/connections").status_code == 403
        assert connect(person, "hubspot", HUB).status_code == 403
        assert person.post("/api/connections/store/check").status_code == 403
        assert person.post("/api/connections/store/disconnect").status_code == 403


def test_not_during_a_call(client: TestClient) -> None:
    connect(client, "hubspot", HUB)
    support = colleague(client)
    call = support.post("/api/sandbox/calls", json={"phone": "9000000001"}).json()
    for reply in (
        connect(client, "shopify", SHOP),
        client.post("/api/connections/help_desk/disconnect"),
    ):
        assert reply.status_code == 409
        assert reply.json()["detail"].startswith("Ravi is on the phone.")
    support.post(f"/api/calls/{call['id']}/end")
    assert connect(client, "shopify", SHOP).status_code == 200


def test_open_screens_come_back_to_the_new_system(client: TestClient) -> None:
    support = colleague(client)
    with support.websocket_connect(LIVE) as screen:
        assert screen.receive_json() is None
        assert connect(client, "hubspot", HUB).status_code == 200
        with pytest.raises(WebSocketDisconnect) as closed:
            screen.receive_text()
    assert closed.value.code == TRY_LATER
    with support.websocket_connect(LIVE) as screen:
        assert screen.receive_json() is None
    assert support.get("/api/company").json()["help_desk"] == "HubSpot"


def test_checking_and_disconnecting(client: TestClient, internet: Internet) -> None:
    connect(client, "hubspot", HUB)
    works = client.post("/api/connections/help_desk/check").json()
    assert works == {"works": True, "message": "It works: Account 4711."}
    internet.hub.key_is_good = False
    broken = client.post("/api/connections/help_desk/check").json()
    assert not broken["works"] and "refuses our key" in broken["message"]
    page = client.post("/api/connections/help_desk/disconnect").json()
    assert [choice["now"] for choice in page["choices"]] == [None, None]
    assert client.get("/api/company").json()["help_desk"] == "the built-in help desk"


def test_without_a_secret_key_nothing_can_be_saved(
    settings: Settings, cookies: dict[str, str]
) -> None:
    with TestClient(create_app(settings), cookies=cookies) as client:
        assert not client.get("/api/connections").json()["can_save"]
        assert connect(client, "hubspot", HUB).status_code == 409


def test_the_page_wins_over_the_settings_file(
    ready: Settings, cookies: dict[str, str], internet: Internet
) -> None:
    network = httpx2.MockTransport(internet.answer)
    old = PretendHub()
    app = create_app(ready, hub=old.client(), internet=network)
    with TestClient(app, cookies=cookies) as client:
        its = now(client)["help_desk"]
        assert (its["name"], its["account"]) == ("HubSpot", None)
        assert client.post("/api/connections/help_desk/disconnect").status_code == 404
        assert connect(client, "hubspot", HUB).status_code == 200
        old.requests.clear()
        internet.hub.requests.clear()
        client.post("/api/connections/help_desk/check")
        assert internet.hub.requests and not old.requests
        page = client.post("/api/connections/help_desk/disconnect").json()
        assert page["choices"][1]["falls_back_to"] == "HubSpot"
        client.post("/api/connections/help_desk/check")
        assert old.requests


# ---------- The previews ----------


def previews(client: TestClient) -> dict[str, Any]:
    reply = client.get("/api/connections/previews")
    assert reply.status_code == 200, reply.text
    return {preview["service"]: preview for preview in reply.json()}


def file_a_form(client: TestClient, today: date) -> str:
    call = client.post("/api/sandbox/calls", json={"phone": "9000000001"}).json()
    address = f"/api/calls/{call['id']}"
    client.post(f"{address}/answer")
    client.post(f"{address}/form", json={"kind": "callback"})
    values = {"reason": "Delivery date", "call_on": str(today + timedelta(days=5))}
    body = {"kind": "callback", "values": values}
    filed = client.post(f"{address}/form/approve", json=body).json()
    client.post(f"{address}/end")
    return str(filed["draft"]["reference"])


def test_an_admin_sees_what_really_arrived(
    client: TestClient, internet: Internet, ready: Settings
) -> None:
    assert previews(client) == {}  # nothing is connected
    connect(client, "hubspot", HUB)
    reference = file_a_form(client, ready.today())
    (hubspot,) = previews(client).values()
    assert (hubspot["works"], hubspot["is_example"]) == (True, False)
    (ticket,) = hubspot["records"]
    assert ticket["number"] == reference
    assert (ticket["customer"], ticket["status"]) == ("Sunita Rao", "Open")
    assert "Delivery date" in ticket["notes"]
    assert ticket["due"]
    internet.hub.down = True
    (hubspot,) = previews(client).values()
    assert (hubspot["works"], hubspot["records"]) == (False, [])
    assert colleague(client).get("/api/connections/previews").status_code == 403


def test_a_visitor_sees_examples_and_nothing_of_the_real_accounts(
    client: TestClient, internet: Internet, ready: Settings
) -> None:
    connect(client, "hubspot", HUB)
    file_a_form(client, ready.today())
    visitor = browser(client)
    visitor.post("/api/session/demo", json={"company": "appliances"})
    before = len(internet.hub.requests)
    theirs = file_a_form(visitor, ready.today())
    assert len(internet.hub.requests) == before  # a visitor writes nothing there
    shown = previews(visitor)
    assert {key: its["works"] for key, its in shown.items()} == {
        "shopify": None,
        "hubspot": True,
        "zoho": None,
    }
    assert all(its["is_example"] for its in shown.values())
    orders = shown["shopify"]["records"]
    assert len(orders) == 3
    assert all(order["price_paise"] > 0 and order["customer"] for order in orders)
    assert "Account 4711" not in str(shown)
    # It is their own ticket, in the words of each help desk.
    first = {key: shown[key]["records"][0] for key in ("hubspot", "zoho")}
    assert {its["number"] for its in first.values()} == {theirs}
    assert (first["hubspot"]["status"], first["zoho"]["status"]) == ("New", "Open")
    # The next visitor doesn't make us ask HubSpot again.
    asked = len(internet.hub.requests)
    previews(visitor)
    assert len(internet.hub.requests) == asked


def test_in_production_visitors_learn_nothing_about_real_accounts(
    ready: Settings, cookies: dict[str, str], internet: Internet
) -> None:
    async def look() -> None:
        async with open_database() as database:
            network = httpx2.MockTransport(internet.answer)
            links = connections(database, ready, hub=internet.hub.client(), internet=network)
            workspace = await demo_data.open_company(database, "appliances", ready.today())
            visitor = Person(
                id=0,
                workspace_id=workspace,
                name="V",
                email=None,
                role=Role.VISITOR,
                must_change_password=False,
            )
            profile = standard_profile("appliances")
            directory = SandboxDirectory(database, workspace)
            for environment, works in (("sandbox", True), ("production", None)):
                there = ready.model_copy(update={"environment": environment})
                shown = await make_previews(visitor, directory, profile, links, Checks(), there)
                assert {its.service: its.works for its in shown}["hubspot"] is works

    asyncio.run(look())


# ---------- Other companies, and restarts ----------


def test_a_shop_does_not_suit_an_internet_provider(
    ready: Settings, internet: Internet, cookies: dict[str, str]
) -> None:
    async def make_admin() -> None:
        async with open_database() as database:
            team = commands.Team(database, commands.Sessions(database))
            workspace = await demo_data.open_company(database, "internet", ready.today())
            await team.make_admin(workspace, "Ada", "ada@example.com", "three random words")

    asyncio.run(make_admin())
    network = httpx2.MockTransport(internet.answer)
    with TestClient(create_app(ready, internet=network)) as ada:
        signed_in = ada.post(
            "/api/session", json={"email": "ada@example.com", "password": "three random words"}
        )
        assert signed_in.status_code == 200
        store, help_desk = ada.get("/api/connections").json()["choices"]
        assert ["sell and ship" in offer["why_not"] for offer in store["offers"]] == [True]
        assert all(offer["why_not"] is None for offer in help_desk["offers"])
        assert connect(ada, "shopify", SHOP).status_code == 409
        assert connect(ada, "hubspot", HUB).status_code == 200
        # The other company doesn't notice.
        tess = browser(ada)
        tess.cookies.update(cookies)
        assert now(tess)["help_desk"] is None
        assert tess.get("/api/company").json()["help_desk"] == "the built-in help desk"


def test_it_is_still_there_after_a_restart_and_a_reset(
    ready: Settings, cookies: dict[str, str], internet: Internet
) -> None:
    network = httpx2.MockTransport(internet.answer)
    with TestClient(create_app(ready, internet=network), cookies=cookies) as client:
        connect(client, "hubspot", HUB)
    assert "connections" in demo_data.KEEP
    with TestClient(create_app(ready, internet=network), cookies=cookies) as client:
        assert client.get("/api/company").json()["help_desk"] == "HubSpot"


def test_with_another_secret_key(
    ready: Settings, cookies: dict[str, str], internet: Internet
) -> None:
    network = httpx2.MockTransport(internet.answer)
    with TestClient(create_app(ready, internet=network), cookies=cookies) as client:
        connect(client, "hubspot", HUB)
    other = ready.model_copy(update={"secret_key": SecretStr(new_secret_key())})
    # Never quietly the made-up company instead.
    with TestClient(create_app(other, internet=network), cookies=cookies) as client:
        reply = client.get("/api/customers")
        assert (reply.status_code, reply.json()["detail"]) == (503, UNREADABLE)
        with client.websocket_connect(LIVE) as screen, pytest.raises(WebSocketDisconnect) as closed:
            screen.receive_text()
        assert closed.value.code == TRY_LATER
        # An admin can still see what it was, and connect it again.
        assert now(client)["help_desk"]["account"] == "Account 4711"
        assert connect(client, "hubspot", HUB).status_code == 200
        assert client.get("/api/customers").status_code == 200

    async def look() -> None:
        async with open_database() as database:
            for safe in (None, Safe(new_secret_key())):
                assert await unreadable(database, safe) == [(TEAM, Kind.HELP_DESK)]
            assert other.secret_key
            assert await unreadable(database, Safe(other.secret_key.get_secret_value())) == []
            await forget(database, [(TEAM, Kind.HELP_DESK)])
            async with database.session() as session:
                assert await session.scalar(select(ConnectionRow)) is None

    asyncio.run(look())


def test_serving_with_the_wrong_key_is_refused(
    ready: Settings,
    cookies: dict[str, str],
    internet: Internet,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    served: list[Any] = []
    monkeypatch.setattr(commands.uvicorn, "run", lambda *_, **__: served.append(1))
    network = httpx2.MockTransport(internet.answer)
    with TestClient(create_app(ready, internet=network), cookies=cookies) as client:
        connect(client, "hubspot", HUB)
    with pytest.raises(SystemExit, match="COPILOT_SECRET_KEY is missing"):
        commands.serve(ready.model_copy(update={"secret_key": None}))
    assert not served
    commands.serve(ready)
    assert served


def test_the_log_never_has_a_key(
    client: TestClient, internet: Internet, caplog: pytest.LogCaptureFixture
) -> None:
    connect(client, "shopify", SHOP)
    internet.shop.keys_are_good = False
    connect(client, "shopify", SHOP)
    connect(client, "hubspot", {"key": "wrong-key"})
    logged = json.dumps([record.getMessage() for record in caplog.records])
    assert "our-secret" not in logged and "wrong-key" not in logged and KEY not in logged


def test_a_company_down_error_is_a_connection_error() -> None:
    """`desk_for` relies on it: such a problem closes a live connection with "try again later"."""
    assert issubclass(CompanyDownError, OSError)
