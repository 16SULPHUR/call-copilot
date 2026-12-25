"""Answers the copilot's questions from a Shopify store.

Shopify knows customers and their orders. It has no place for service requests or earlier calls, so
those come from the help desk, as in many real companies. The rest of the copilot doesn't notice.
"""

import logging
import re
import time
from collections.abc import Awaitable, Callable
from datetime import date, datetime
from decimal import Decimal
from typing import Any
from zoneinfo import ZoneInfo

from call_copilot.calls import phone
from call_copilot.config import Settings
from call_copilot.directory import (
    CompanyDownError,
    Customer,
    CustomerMatch,
    Order,
    OrderItem,
    OrderStatus,
    email_hint,
    tidy_order_number,
)
from call_copilot.sandbox.helpdesk import HelpDesk, WithHelpDesk
from call_copilot.shopify.client import ShopifyClient

log = logging.getLogger(__name__)

# What Shopify has no field for is kept as extra details, which you can see in the store.
OUR_FIELDS = "call_copilot"  # on customers. Shopify calls them metafields, grouped by this name
PROMISED = "Promised on"  # on orders, under "Additional details"
DELIVERED = "Delivered on"
RETURNED = "Returned"  # "Yes"
WARRANTY = "Warranty until"  # on one item of an order

REMEMBER_SECONDS = 60

# The $name parts are blanks. The values are sent separately, see `ShopifyClient.ask`.
FIND_CUSTOMERS = """
query FindCustomers($search: String!) {
  customers(first: 20, query: $search) {
    nodes {
      id firstName lastName
      defaultPhoneNumber { phoneNumber }
      defaultAddress { city }
      addressesV2(first: 10) { nodes { phone } }
    }
  }
}"""

FIND_ORDER = """
query FindOrder($search: String!) {
  orders(first: 10, query: $search) {
    nodes { name customer { id firstName lastName defaultAddress { city } } }
  }
}"""

SEARCH_CUSTOMERS = """
query SearchCustomers($search: String!) {
  customers(first: 50, query: $search, sortKey: NAME) {
    nodes { id firstName lastName defaultAddress { city } }
  }
}"""

GET_NAMES = """
query GetNames($ids: [ID!]!) {
  nodes(ids: $ids) { ... on Customer { id firstName lastName defaultAddress { city } } }
}"""

GET_CUSTOMER = """
query GetCustomer($id: ID!, $fields: String!) {
  customer(id: $id) {
    id firstName lastName createdAt
    defaultEmailAddress { emailAddress }
    defaultAddress { city }
    languages: metafield(namespace: $fields, key: "languages") { value }
    since: metafield(namespace: $fields, key: "customer_since") { value }
    orders(first: 20, sortKey: PROCESSED_AT, reverse: true) {
      nodes {
        name sourceName processedAt cancelledAt returnStatus displayFulfillmentStatus
        customAttributes { key value }
        fulfillments(first: 5) { deliveredAt }
        lineItems(first: 20) {
          nodes {
            title quantity
            originalUnitPriceSet { shopMoney { amount } }
            customAttributes { key value }
          }
        }
      }
    }
  }
}"""


class ShopifyDirectory(WithHelpDesk):
    """Has every method of `CompanyDirectory`, so it can be used wherever one is expected."""

    def __init__(self, shop: ShopifyClient, help_desk: HelpDesk, settings: Settings) -> None:
        super().__init__(help_desk)
        self._shop = shop
        self._country = settings.phone_country
        self._zone = ZoneInfo(settings.timezone)
        self._matches: Memory[str, list[CustomerMatch]] = Memory()
        self._customers: Memory[int, Customer | None] = Memory()
        self._names: Memory[frozenset[int], dict[int, str]] = Memory()

    async def find_by_phone(self, phone: str) -> list[CustomerMatch]:
        return await self._matches.get(phone, self._find_by_phone)

    async def _find_by_phone(self, number: str) -> list[CustomerMatch]:
        answer = await self._shop.ask(FIND_CUSTOMERS, search=f"phone:{number}")
        # A search may return near misses. Showing a stranger's orders would be worse than showing
        # nothing, so we compare the numbers ourselves. A family can't share a number in Shopify,
        # except on their addresses, so those count too.
        found = [
            _match(customer)
            for customer in answer["customers"]["nodes"]
            if number in self._numbers_of(customer)
        ]
        return sorted(found, key=lambda match: match.name)

    def _numbers_of(self, customer: dict[str, Any]) -> list[str | None]:
        own = customer["defaultPhoneNumber"]
        written = [own["phoneNumber"]] if own else []
        written += [address["phone"] for address in customer["addressesV2"]["nodes"]]
        return [phone.standard(number, self._country) for number in written]

    async def find_by_order_number(self, number: str) -> CustomerMatch | None:
        wanted = tidy_order_number(number)
        # Shopify's search has its own language, in which * means "anything". Only letters and
        # digits get through, so nobody can search for more than one order number.
        if not re.fullmatch("[A-Z0-9]{1,20}", wanted):
            return None
        # Shopify's own order numbers start with a #, which nobody says on the phone.
        answer = await self._shop.ask(FIND_ORDER, search=f'name:"{wanted}" OR name:"#{wanted}"')
        for order in answer["orders"]["nodes"]:
            if tidy_order_number(order["name"]) == wanted and order["customer"]:
                return _match(order["customer"])
        return None

    async def get(self, customer_id: int) -> Customer | None:
        customer = await self._customers.get(customer_id, self._get)
        if customer is None:
            return None
        # Not remembered but asked every time: a form approved a second ago must show up here.
        requests, contacts = await self._help_desk.history(customer_id)
        return customer.model_copy(update={"requests": requests, "contacts": contacts})

    async def _get(self, customer_id: int) -> Customer | None:
        answer = await self._shop.ask(
            GET_CUSTOMER, id=f"gid://shopify/Customer/{customer_id}", fields=OUR_FIELDS
        )
        found = answer["customer"]
        if found is None:
            return None
        email = found["defaultEmailAddress"]
        since = _day(found["since"]["value"]) if found["since"] else None
        return Customer(
            **_match(found).model_dump(),
            languages=found["languages"]["value"] if found["languages"] else None,
            email_hint=email_hint(email["emailAddress"] if email else None),
            customer_since=since or self._local_day(found["createdAt"]),
            orders=[self._order(order) for order in found["orders"]["nodes"]],
            requests=[],
            contacts=[],
        )

    async def search(self, text: str) -> list[CustomerMatch]:
        # Shopify doesn't find "90000 00001", because of the space. So a complete phone number is
        # looked up in the same way as when somebody calls.
        has_letters = any(map(str.isalpha, text))
        number = None if has_letters else phone.standard(text, self._country)
        if number and (known := await self.find_by_phone(number)):
            return known
        by_order = await self.find_by_order_number(text) if any(map(str.isdigit, text)) else None
        if by_order:
            return [by_order]
        # As above: only letters, digits and spaces get through to Shopify's search language. The *
        # at the end finds "Sunita" while you have only typed "sun".
        words = re.sub(r"[^\w\s]|_", " ", text).split()
        answer = await self._shop.ask(SEARCH_CUSTOMERS, search=" ".join(f"{w}*" for w in words))
        return [_match(customer) for customer in answer["customers"]["nodes"]]

    async def names(self, customer_ids: set[int]) -> dict[int, str]:
        return await self._names.get(frozenset(customer_ids), self._ask_names)

    async def _ask_names(self, customer_ids: frozenset[int]) -> dict[int, str]:
        if not customer_ids:
            return {}
        ids = [f"gid://shopify/Customer/{customer_id}" for customer_id in sorted(customer_ids)]
        answer = await self._shop.ask(GET_NAMES, ids=ids)
        found = [_match(customer) for customer in answer["nodes"] if customer]
        return {match.id: match.name for match in found}

    def _order(self, order: dict[str, Any]) -> Order:
        extra = _extra(order)
        delivered_on = _day(extra.get(DELIVERED))
        for parcel in order["fulfillments"]:
            if delivered_on is None and parcel["deliveredAt"]:
                delivered_on = self._local_day(parcel["deliveredAt"])
        return Order(
            number=order["name"].removeprefix("#"),
            bought_through=_bought_through(order["sourceName"]),
            status=_status(order, delivered_on),
            placed_on=self._local_day(order["processedAt"]),
            promised_on=_day(extra.get(PROMISED)),
            delivered_on=delivered_on,
            items=[_item(item) for item in order["lineItems"]["nodes"]],
        )

    def _local_day(self, moment: str) -> date:
        """Shopify tells the time in UTC. An order from 2 in the morning counts for that day."""
        return datetime.fromisoformat(moment).astimezone(self._zone).date()


def _match(customer: dict[str, Any]) -> CustomerMatch:
    names = (customer["firstName"], customer["lastName"])
    address = customer["defaultAddress"]
    return CustomerMatch(
        id=number_in(customer["id"]),
        name=" ".join(name for name in names if name) or "Customer without a name",
        city=address["city"] if address else None,
    )


def number_in(shopify_id: str) -> int:
    """Shopify's ids look like "gid://shopify/Customer/31713621278890". The number is enough."""
    return int(shopify_id.rsplit("/", 1)[1])


def _item(item: dict[str, Any]) -> OrderItem:
    return OrderItem(
        title=item["title"],
        quantity=item["quantity"],
        # Decimal counts like we do on paper. Ordinary computer fractions can be off by a paisa.
        price_paise=int(Decimal(item["originalUnitPriceSet"]["shopMoney"]["amount"]) * 100),
        warranty_until=_day(_extra(item).get(WARRANTY)),
    )


def _status(order: dict[str, Any], delivered_on: date | None) -> OrderStatus:
    if order["cancelledAt"]:
        return OrderStatus.CANCELLED
    if order["returnStatus"] == "RETURNED" or _extra(order).get(RETURNED) == "Yes":
        return OrderStatus.RETURNED
    if delivered_on:
        return OrderStatus.DELIVERED
    # "Fulfilled" is Shopify's word for handed to the delivery company, not for delivered.
    on_its_way = order["displayFulfillmentStatus"] in ("FULFILLED", "PARTIALLY_FULFILLED")
    return OrderStatus.SHIPPED if on_its_way else OrderStatus.PLACED


def _bought_through(source: str | None) -> str:
    known = {"web": "Website", "pos": "Shop", "shopify_draft_order": "Support"}
    # Orders made by another app only carry that app's number, which tells nobody anything.
    return known.get(source or "", source if source and not source.isdigit() else "Shopify")


def _extra(thing: dict[str, Any]) -> dict[str, str | None]:
    return {detail["key"]: detail["value"] for detail in thing["customAttributes"]}


def _day(text: str | None) -> date | None:
    """People can type anything into the store. What isn't a date counts as unknown."""
    try:
        return date.fromisoformat(text) if text else None
    except ValueError:
        return None


class Memory[Key, Answer]:
    """Remembers recent answers for a minute.

    Why: during a call, every spoken line sends the whole call to the screen again. Asking Shopify
    each time would make the transcript stutter and soon exceed Shopify's limit.

    If Shopify stops responding during a call, the last answer stays in use. Details that are a few
    minutes old help the support person more than an error message.
    """

    SIZE = 50  # forgets the oldest beyond this, so private details don't pile up

    def __init__(self) -> None:
        self._known: dict[Key, tuple[float, Answer]] = {}

    async def get(self, key: Key, ask: Callable[[Key], Awaitable[Answer]]) -> Answer:
        known = self._known.get(key)
        if known and time.monotonic() - known[0] < REMEMBER_SECONDS:
            return known[1]
        try:
            answer = await ask(key)
        except CompanyDownError:
            if known is None:
                raise
            log.warning("using what Shopify told us earlier")
            answer = known[1]  # good for another minute, so that not every line waits in vain
        self._known.pop(key, None)  # so that it goes to the end, where the newest are
        self._known[key] = (time.monotonic(), answer)
        if len(self._known) > self.SIZE:
            del self._known[next(iter(self._known))]
        return answer
