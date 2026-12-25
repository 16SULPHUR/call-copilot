"""Customers and orders from a Shopify store. See pretend_shop.py for the stand-in."""

import asyncio
import logging
from collections.abc import Awaitable, Callable, Iterator
from datetime import date
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from call_copilot import memory
from call_copilot.app import create_app
from call_copilot.config import Settings
from call_copilot.directory import CompanyDownError, Customer, Effect
from call_copilot.errors import ConflictError
from call_copilot.people.tables import TEAM
from call_copilot.sandbox import demo_data
from call_copilot.sandbox.companies.appliances.people import people
from call_copilot.sandbox.directory import SandboxDirectory
from call_copilot.sandbox.helpdesk import SandboxHelpDesk
from call_copilot.shopify import client as shopify_client
from call_copilot.shopify import directory as shopify_directory
from call_copilot.shopify.client import KEYS_REFUSED, NO_ANSWER, NOT_ALLOWED, ShopifyClient, connect
from call_copilot.shopify.demo_store import TAG, ShopifyDemoStore
from call_copilot.shopify.directory import ShopifyDirectory
from tests.conftest import open_database
from tests.pretend_shop import PretendShop
from tests.test_calls import ring
from tests.test_forms import COMPLAINT

SUNITA = "+919000000001"


async def fill(shop: PretendShop, today: date) -> None:
    client = shop.client()
    async with open_database() as database:
        await demo_data.rebuild(
            database, today, ShopifyDemoStore(client, "Asia/Kolkata", pause=0.01)
        )
    await client.close()


@pytest.fixture
def shop(settings: Settings, today: date) -> Iterator[PretendShop]:
    """A store with the demo customers. Afterwards they are back in our own tables."""
    shop = PretendShop()
    asyncio.run(fill(shop, today))
    shop.questions.clear()
    yield shop

    async def put_back() -> None:
        async with open_database() as database:
            await demo_data.rebuild(database, today)

    asyncio.run(put_back())


@pytest.fixture
def client(shop: PretendShop, settings: Settings, cookies: dict[str, str]) -> Iterator[TestClient]:
    """The whole backend, connected to the pretend store."""
    with TestClient(create_app(settings, shop=shop.client()), cookies=cookies) as client:
        yield client


def ask[Answer](
    shop: PretendShop, settings: Settings, question: Callable[[ShopifyDirectory], Awaitable[Answer]]
) -> Answer:
    async def run() -> Answer:
        client = shop.client()
        try:
            async with open_database() as database:
                return await question(
                    ShopifyDirectory(client, SandboxHelpDesk(database, TEAM), settings)
                )
        finally:
            await client.close()

    return asyncio.run(run())


def pass_a_minute(monkeypatch: pytest.MonkeyPatch) -> None:
    """Nothing counts as recent any more."""
    monkeypatch.setattr(memory, "REMEMBER_SECONDS", 0)


# ---------- The copilot can't tell the difference ----------


def test_the_store_tells_exactly_what_our_own_tables_tell(
    settings: Settings, today: date, shop: PretendShop
) -> None:
    async def from_the_store(directory: ShopifyDirectory) -> dict[str, Customer | None]:
        ids = [int(id.rsplit("/", 1)[1]) for id in shop.people]
        return {c.name: c for id in ids if (c := await directory.get(id))}

    async def from_our_tables() -> dict[str, Customer | None]:
        async with open_database() as database:
            await demo_data.rebuild(database, today)
            directory = SandboxDirectory(database, TEAM)
            return {c.name: c for id in range(1, 7) if (c := await directory.get(id))}

    def without_id(people: dict[str, Customer | None]) -> dict[str, Any]:
        return {name: c.model_dump(exclude={"id"}) for name, c in people.items() if c}

    store = without_id(ask(shop, settings, from_the_store))
    assert len(store) == 6
    assert store == without_id(asyncio.run(from_our_tables()))


def test_a_whole_call_with_the_store(client: TestClient) -> None:
    call = ring(client, SUNITA)
    assert call["customer"]["id"] > 2**31  # Shopify's ids are longer than ordinary numbers
    assert call["likely_reasons"][0]["title"] == "Delivery is 4 days late"
    address = f"/api/calls/{call['id']}"
    client.post(f"{address}/answer")
    client.post(f"{address}/form", json={"kind": "complaint"})
    form = {"kind": "complaint", "values": COMPLAINT}
    done = client.post(f"{address}/form/approve", json=form).json()
    # The help desk is asked every time, so the new request is there at once.
    request = done["customer"]["requests"][0]
    assert (request["reference"], request["order_number"]) == (done["draft"]["reference"], "HA1001")


def test_a_family_shares_a_number_on_their_addresses(client: TestClient) -> None:
    call = ring(client, "90000-00005")
    assert (call["caller"], call["customer"]) == ("shared", None)
    assert [p["name"] for p in call["same_number"]] == ["Anil Mehta", "Rekha Mehta"]


def test_someone_new_is_a_stranger(client: TestClient) -> None:
    """The pretend search returns everyone. No other customer's details may show up here."""
    call = ring(client, "9000000099")
    assert (call["caller"], call["same_number"], call["customer"]) == ("unknown", [], None)


# ---------- Looking for a customer yourself ----------


@pytest.mark.parametrize(
    ("text", "names"),
    [
        ("sun", ["Sunita Rao"]),
        ("rao sunita", ["Sunita Rao"]),
        ("90000 00001", ["Sunita Rao"]),  # Shopify itself finds nothing with a space in it
        ("+91 90000-00005", ["Anil Mehta", "Rekha Mehta"]),
        ("9000000099", []),
        ("ha 1002", ["Imran Qureshi"]),
        ('a" OR *', []),  # Shopify's search language gets no chance
    ],
)
def test_searching_the_store(client: TestClient, text: str, names: list[str]) -> None:
    found = client.get("/api/customers", params={"search": text}).json()
    assert [customer["name"] for customer in found] == names


def test_names_for_a_list(shop: PretendShop, settings: Settings) -> None:
    meena = int(shop.add_person(firstName="Meena")["id"].rsplit("/", 1)[1])
    assert ask(shop, settings, lambda d: d.names({meena, 123})) == {meena: "Meena"}
    shop.questions.clear()
    assert ask(shop, settings, lambda d: d.names(set())) == {}
    assert shop.questions == []  # nothing to ask, so nothing is asked


# ---------- Real stores are untidy ----------


def test_a_customer_typed_in_by_hand(shop: PretendShop, settings: Settings) -> None:
    person = shop.add_person(phone="+919000000050")
    shop.add_order(person)  # late at night in UTC, which is already the next day in India
    known = ask(shop, settings, lambda d: d.find_by_phone("+919000000050"))[0]
    assert (known.name, known.city) == ("Customer without a name", None)
    customer = ask(shop, settings, lambda d: d.get(known.id))
    assert customer is not None
    assert (customer.languages, customer.email_hint) == (None, None)
    assert customer.customer_since == date(2026, 7, 1)
    order = customer.orders[0]
    assert (order.number, order.facts, order.status) == (
        "1001",
        {"bought_through": "Website"},
        "placed",
    )
    assert order.started_on == date(2026, 7, 1)


def test_a_number_on_an_address_may_be_written_in_any_way(
    shop: PretendShop, settings: Settings
) -> None:
    shop.add_person(firstName="Meena", addresses=[{"city": "Pune", "phone": "090000 00051"}])
    found = ask(shop, settings, lambda d: d.find_by_phone("+919000000051"))
    assert [(match.name, match.city) for match in found] == [("Meena", "Pune")]


@pytest.mark.parametrize(
    ("details", "expected"),
    [
        ({"displayFulfillmentStatus": "FULFILLED"}, "shipped"),
        ({"fulfillments": [{"deliveredAt": "2026-07-02T06:00:00Z"}]}, "delivered"),
        ({"customAttributes": [{"key": "Delivered on", "value": "soon"}]}, "placed"),
        ({"returnStatus": "RETURNED"}, "returned"),
        ({"cancelledAt": "2026-07-02T06:00:00Z", "returnStatus": "RETURNED"}, "cancelled"),
    ],
)
def test_the_state_of_an_order(
    shop: PretendShop, settings: Settings, details: dict[str, Any], expected: str
) -> None:
    person = shop.add_person(firstName="Meena")
    shop.add_order(person, **details)
    customer = ask(shop, settings, lambda d: d.get(int(person["id"].rsplit("/", 1)[1])))
    assert customer is not None
    assert customer.orders[0].status == expected


@pytest.mark.parametrize(
    ("as_spoken", "name"),
    [
        ("ha 1002", "Imran Qureshi"),
        ("1001", "Meena"),
        ("# 1001", "Meena"),
        ("HA100", None),
        ("*", None),
        ('HA1001" OR name:*', None),
        ("", None),
    ],
)
def test_finds_a_customer_by_order_number(
    shop: PretendShop, settings: Settings, as_spoken: str, name: str | None
) -> None:
    shop.add_order(shop.add_person(firstName="Meena"))
    match = ask(shop, settings, lambda d: d.find_by_order_number(as_spoken))
    assert (match.name if match else None) == name


# ---------- Asking less, and coping when nobody answers ----------


def test_talking_does_not_ask_the_store_again(client: TestClient, shop: PretendShop) -> None:
    call = ring(client, SUNITA)
    assert shop.questions == ["FindCustomers", "GetCustomer"]
    for step in ("answer", "end"):
        client.post(f"/api/calls/{call['id']}/{step}")
    assert shop.questions == ["FindCustomers", "GetCustomer"]
    assert shop.sign_ins == 2  # one to fill the store, and one for all of this


def test_details_are_fresh_again_after_a_minute(
    client: TestClient, shop: PretendShop, monkeypatch: pytest.MonkeyPatch
) -> None:
    call = ring(client, SUNITA)
    sunita = next(p for p in shop.people.values() if p["firstName"] == "Sunita")
    sunita["orders"]["nodes"][0]["cancelledAt"] = "2026-07-02T06:00:00Z"
    pass_a_minute(monkeypatch)
    after = client.post(f"/api/calls/{call['id']}/answer").json()
    assert after["customer"]["orders"][0]["status"] == "cancelled"


def test_the_call_goes_on_when_the_store_stops_responding(
    client: TestClient, shop: PretendShop, monkeypatch: pytest.MonkeyPatch
) -> None:
    call = ring(client, SUNITA)
    shop.down = True
    pass_a_minute(monkeypatch)
    after = client.post(f"/api/calls/{call['id']}/answer").json()
    assert after["customer"] == call["customer"]


def test_says_so_when_the_store_is_down(client: TestClient, shop: PretendShop) -> None:
    shop.down = True
    response = client.post("/api/sandbox/calls", json={"phone": SUNITA})
    assert (response.status_code, response.json()["detail"]) == (503, NO_ANSWER)
    # Nothing is left half done: when the store is back, the phone rings.
    shop.down = False
    assert ring(client, SUNITA)["caller"] == "known"


def test_old_answers_are_forgotten(shop: PretendShop, settings: Settings) -> None:
    async def many(directory: ShopifyDirectory) -> int:
        for number in range(60):
            await directory.find_by_phone(f"+9190000001{number:02}")
        return len(directory._matches._known)

    assert ask(shop, settings, many) == 50


# ---------- Cancelling an order ----------


@pytest.fixture
def quick(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(shopify_directory, "LOOK_AGAIN_AFTER", 0.01)
    monkeypatch.setattr(shopify_directory, "CANCEL_WITHIN", 0.3)


def cancel(client: TestClient) -> Any:
    """Anil calls, and wants his cooktop cancelled."""
    address = f"/api/calls/{ring(client, '+919000000005')['id']}"
    client.post(f"{address}/answer")
    call = client.post(f"{address}/order", json={"order_number": "HA1005"}).json()
    assert [action["name"] for action in call["actions"]] == ["cancel"]
    return client.post(f"{address}/actions", json={"name": "cancel", "order_number": "HA1005"})


def test_cancels_in_the_store(client: TestClient, shop: PretendShop, quick: None) -> None:
    after = cancel(client).json()
    assert after["customer"]["orders"][0]["status"] == "cancelled"
    assert "is cancelled" in after["done"][0]["result"]
    assert shop.questions.count("CancelOrder") == 1
    assert "But" not in after["done"][0]["result"]
    # It asked again until it was really true, and read the order anew before and after.
    assert shop.questions[-3:] == ["IsCancelled", "IsCancelled", "GetCustomer"]


def test_says_nothing_happened_when_shopify_refuses(
    client: TestClient, shop: PretendShop, quick: None
) -> None:
    shop.refuses_to_cancel = True
    refused = cancel(client)
    assert (refused.status_code, "Shopify refuses" in refused.json()["detail"]) == (409, True)
    with client.websocket_connect("/api/calls/live") as screen:
        assert screen.receive_json()["done"] == []


def test_says_when_the_money_was_not_given_back(
    client: TestClient, shop: PretendShop, quick: None
) -> None:
    """The real Shopify did this on 25 December 2026, with an order that had no payment to undo."""
    shop.keeps_the_money = True
    after = cancel(client).json()
    assert after["customer"]["orders"][0]["status"] == "cancelled"
    assert after["done"][0]["result"].endswith("so do that by hand in Shopify.")


def test_does_not_claim_what_it_has_not_seen(
    client: TestClient, shop: PretendShop, quick: None
) -> None:
    shop.looks_until_cancelled = None
    refused = cancel(client)
    assert (refused.status_code, "still busy" in refused.json()["detail"]) == (503, True)


def test_an_order_that_was_sent_a_second_ago(
    client: TestClient, shop: PretendShop, settings: Settings, quick: None
) -> None:
    """Even if the company's own conditions would allow it."""
    person = shop.add_person(firstName="Meena")
    shop.add_order(person, name="HA7", displayFulfillmentStatus="IN_PROGRESS")
    number = int(person["id"].rsplit("/", 1)[1])
    for wrong in (number, number + 1):  # already sent, and then somebody else's
        with pytest.raises(ConflictError):
            ask(shop, settings, lambda d, who=wrong: d.change_order(who, "HA7", Effect.CANCEL, {}))
    with pytest.raises(ConflictError):  # not something Shopify can do
        ask(shop, settings, lambda d: d.change_order(number, "HA7", Effect.UPDATE, {}))
    assert "CancelOrder" not in shop.questions


# ---------- The connection ----------


async def is_test_store(client: ShopifyClient) -> Any:
    return await client.ask("query IsTestStore { shop }")


def test_signs_in_again_when_the_pass_no_longer_works() -> None:
    async def run() -> None:
        shop = PretendShop()
        client = shop.client()
        await asyncio.gather(is_test_store(client), is_test_store(client))
        assert shop.sign_ins == 1  # both waited for the same pass
        shop.pass_number = 2
        assert await is_test_store(client)
        assert shop.sign_ins == 2
        client._pass_ends = 0  # a day later
        assert await is_test_store(client)
        assert shop.sign_ins == 3

    asyncio.run(run())


@pytest.mark.parametrize(
    ("codes", "message"),
    [(["THROTTLED"], None), (["THROTTLED"] * 3, NO_ANSWER), (["ACCESS_DENIED"], NOT_ALLOWED)],
)
def test_a_refused_question(
    codes: list[str],
    message: str | None,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    waited: list[float] = []

    async def no_waiting(seconds: float) -> None:
        waited.append(seconds)

    monkeypatch.setattr(shopify_client.asyncio, "sleep", no_waiting)
    shop = PretendShop()
    shop.next_problem = list(codes)
    if message is None:
        assert asyncio.run(is_test_store(shop.client()))
    else:
        with pytest.raises(CompanyDownError, match=message.split(".")[0]):
            asyncio.run(is_test_store(shop.client()))
    assert waited == [1, 2][: codes.count("THROTTLED")]
    assert "9000000001" not in caplog.text  # Shopify's explanation contains what we sent


def test_wrong_keys_are_explained_and_never_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)
    shop = PretendShop()
    shop.keys_are_good = False
    with pytest.raises(CompanyDownError, match=KEYS_REFUSED.split(".")[0]):
        asyncio.run(is_test_store(shop.client()))
    assert "our-secret" not in caplog.text


def test_all_shopify_settings_or_none() -> None:
    def settings(**values: str) -> Settings:
        return Settings(_env_file=None, **values)  # type: ignore[arg-type, call-arg]

    assert connect(settings()) is None
    keys = {"shopify_client_id": "an-id", "shopify_client_secret": "hush"}
    assert connect(settings(shopify_store="ours.myshopify.com", **keys)) is not None
    # The keys go to this address, so it can't be just any website.
    for store in ("", "evil.example", "evil.example/.myshopify.com", "x@evil.myshopify.com"):
        with pytest.raises(ValidationError) as refused:
            settings(shopify_store=store, **keys)
        assert "hush" not in str(refused.value)


# ---------- Filling the store ----------


def test_filling_again_replaces_only_our_own_customers(shop: PretendShop, today: date) -> None:
    before = set(shop.people)
    stranger = shop.add_person(firstName="Somebody else")
    asyncio.run(fill(shop, today))
    assert stranger["id"] in shop.people
    ours = {id for id, person in shop.people.items() if TAG in person["tags"]}
    assert len(ours) == 6
    assert not ours & before
    assert len(shop.products) == 8


def test_waits_when_shopify_wants_us_to_slow_down(settings: Settings, today: date) -> None:
    shop = PretendShop()
    shop.orders_until_too_fast = 5

    async def run() -> None:
        store = ShopifyDemoStore(shop.client(), "Asia/Kolkata", pause=0.01)
        await store.refill([person.customer for person in people(today) if not person.extra])

    asyncio.run(run())
    assert sum(len(person["orders"]["nodes"]) for person in shop.people.values()) == 7


def test_never_fills_a_store_that_really_sells(settings: Settings, today: date) -> None:
    shop = PretendShop()
    shop.is_test_store = False
    someone = shop.add_person(firstName="Real", tags=[TAG])
    with pytest.raises(CompanyDownError, match="Refused"):
        asyncio.run(fill(shop, today))
    assert list(shop.people) == [someone["id"]]
    assert shop.questions == ["IsTestStore"]
