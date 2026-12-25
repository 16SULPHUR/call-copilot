"""Fills a Shopify test store with the demo customers, their products and their orders.

Part of `python -m call_copilot reset`. It only touches customers that it made itself, which carry a
tag, and it refuses any store that isn't a development store.
"""

import asyncio
import logging
from collections import Counter
from datetime import datetime, time
from decimal import Decimal
from typing import Any
from zoneinfo import ZoneInfo

from call_copilot.directory import CompanyDownError
from call_copilot.sandbox.tables import CustomerRow, ItemRow, OrderRow
from call_copilot.shopify.client import ShopifyClient
from call_copilot.shopify.directory import (
    DELIVERED,
    OUR_FIELDS,
    PROMISED,
    RETURNED,
    WARRANTY,
    number_in,
)

log = logging.getLogger(__name__)

TAG = "call-copilot-demo"
# Shopify lets a development store add five orders a minute. This is its answer to the sixth.
TOO_FAST = "Too many attempts"

IS_TEST_STORE = "query IsTestStore { shop { plan { partnerDevelopment } } }"

OLD_CUSTOMERS = """
query OldCustomers($search: String!) {
  customers(first: 50, query: $search) {
    nodes { id tags orders(first: 50) { nodes { id } } }
  }
}"""

# A product is recognised by its handle, so running this again updates it instead of adding another.
SAVE_PRODUCT = """
mutation SaveProduct($handle: String!, $product: ProductSetInput!) {
  result: productSet(synchronous: true, identifier: {handle: $handle}, input: $product) {
    product { variants(first: 1) { nodes { id } } }
    userErrors { message }
  }
}"""

ADD_CUSTOMER = """
mutation AddCustomer($customer: CustomerInput!) {
  result: customerCreate(input: $customer) { customer { id } userErrors { message } }
}"""

# No receipts: nobody should ever get an email about a made-up order.
ADD_ORDER = """
mutation AddOrder($order: OrderCreateOrderInput!) {
  result: orderCreate(
    order: $order, options: {sendReceipt: false, sendFulfillmentReceipt: false}
  ) { order { id } userErrors { message } }
}"""

DELETE_ORDER = """
mutation DeleteOrder($id: ID!) {
  result: orderDelete(orderId: $id) { userErrors { message } }
}"""

DELETE_CUSTOMER = """
mutation DeleteCustomer($id: ID!) {
  result: customerDelete(input: {id: $id}) { userErrors { message } }
}"""


class ShopifyDemoStore:
    """Can be handed to `demo_data.rebuild` as its `DemoStore`."""

    def __init__(self, shop: ShopifyClient, timezone: str, pause: float = 15) -> None:
        self._shop = shop
        self._zone = ZoneInfo(timezone)
        self._pause = pause  # seconds until the next try, when Shopify wants us to slow down

    async def refill(self, customers: list[CustomerRow]) -> list[int]:
        answer = await self._shop.ask(IS_TEST_STORE)
        if not answer["shop"]["plan"]["partnerDevelopment"]:
            raise CompanyDownError("Refused: demo customers only go into a development store.")
        await self._remove_old()
        items = {item.title: item for c in customers for order in c.orders for item in order.items}
        # Products don't depend on each other, so they are saved at the same time.
        saved = await asyncio.gather(*(self._save_product(item) for item in items.values()))
        products = dict(zip(items, saved, strict=True))

        users_of = Counter(customer.phone for customer in customers)
        ids = [await self._add_customer(c, users_of[c.phone] > 1) for c in customers]
        for customer, shopify_id in zip(customers, ids, strict=True):
            for order in customer.orders:
                await self._add_order(order, shopify_id, products)
        log.info("the store has %d demo customers", len(ids))
        return [number_in(shopify_id) for shopify_id in ids]

    async def _remove_old(self) -> None:
        answer = await self._shop.ask(OLD_CUSTOMERS, search=f"tag:{TAG}")
        for customer in answer["customers"]["nodes"]:
            if TAG not in customer["tags"]:  # never trust a search alone before deleting
                continue
            for order in customer["orders"]["nodes"]:
                await self._change(DELETE_ORDER, id=order["id"])
            # Shopify keeps a customer who has orders, and needs a moment to notice they are gone.
            await self._change(DELETE_CUSTOMER, tries=8, wait=2, id=customer["id"])

    async def _save_product(self, item: ItemRow) -> str:
        """Returns the id to order it by. For Shopify that is a "variant", such as a size."""
        handle = "demo-" + "-".join(item.title.lower().replace(".", "-").split())
        only = "Default Title"  # how Shopify marks a product without sizes or colours
        product = {
            "handle": handle,
            "title": item.title,
            "status": "ACTIVE",
            "tags": [TAG],
            "productOptions": [{"name": "Title", "values": [{"name": only}]}],
            "variants": [
                {
                    "optionValues": [{"optionName": "Title", "name": only}],
                    "price": _rupees(item.price_paise),
                }
            ],
        }
        result = await self._change(SAVE_PRODUCT, handle=handle, product=product)
        return str(result["product"]["variants"]["nodes"][0]["id"])

    async def _add_customer(self, customer: CustomerRow, shares_number: bool) -> str:
        first, _, last = customer.name.partition(" ")
        details: dict[str, Any] = {
            "firstName": first,
            "lastName": last,
            "email": customer.email,
            "tags": [TAG],
            "addresses": [
                {
                    "firstName": first,
                    "lastName": last,
                    "address1": customer.street_address,
                    "city": customer.city,
                    "countryCode": "IN",
                    "phone": customer.phone,
                }
            ],
            "metafields": [
                {
                    "namespace": OUR_FIELDS,
                    "key": "languages",
                    "type": "single_line_text_field",
                    "value": customer.languages,
                },
                {
                    "namespace": OUR_FIELDS,
                    "key": "customer_since",
                    "type": "date",
                    "value": customer.customer_since.isoformat(),
                },
            ],
        }
        # Shopify gives each number to one customer only. A shared one stays on their addresses.
        if not shares_number:
            details["phone"] = customer.phone
        result = await self._change(ADD_CUSTOMER, customer=details)
        return str(result["customer"]["id"])

    async def _add_order(self, order: OrderRow, customer: str, products: dict[str, str]) -> None:
        noon = datetime.combine(order.started_on, time(12), tzinfo=self._zone)
        extra = {
            PROMISED: order.facts.get("promised_on"),
            DELIVERED: order.facts.get("delivered_on"),
        }
        if order.status == "returned":
            extra[RETURNED] = "Yes"
        details = {
            "name": order.number,
            "test": True,  # Shopify marks it as a test order and leaves it out of the sales figures
            "processedAt": noon.isoformat(),
            "sourceName": order.facts["bought_through"],
            "currency": "INR",
            "financialStatus": "PAID",
            "tags": [TAG],
            "customer": {"toAssociate": {"id": customer}},
            "customAttributes": [{"key": k, "value": v} for k, v in extra.items() if v],
            # Without a payment there would be nothing to give back when somebody cancels it.
            "transactions": [
                {
                    "kind": "SALE",
                    "status": "SUCCESS",
                    "gateway": "manual",
                    "test": True,
                    "amountSet": {"shopMoney": {"amount": _total(order), "currencyCode": "INR"}},
                }
            ],
            "lineItems": [
                {
                    "variantId": products[item.title],
                    "quantity": item.quantity,
                    "properties": [{"name": WARRANTY, "value": item.facts["warranty_until"]}]
                    if "warranty_until" in item.facts
                    else [],
                }
                for item in order.items
            ],
        }
        if order.status != "placed":
            details["fulfillmentStatus"] = "FULFILLED"
        await self._change(ADD_ORDER, tries=8, wait=self._pause, order=details)

    async def _change(
        self, question: str, tries: int = 1, wait: float = 0, **values: Any
    ) -> dict[str, Any]:
        """Ask for a change. If Shopify refuses it, wait and try again, `tries` times in all."""
        for attempt in range(1, tries + 1):
            result: dict[str, Any] = (await self._shop.ask(question, **values))["result"]
            if not result["userErrors"]:
                return result
            problem = result["userErrors"][0]["message"]
            if attempt < tries:
                if TOO_FAST in problem:
                    log.info("Shopify allows 5 new orders a minute, so this takes a little longer")
                await asyncio.sleep(wait)
        raise CompanyDownError(f"Shopify refused a change: {problem}")


def _total(order: OrderRow) -> str:
    return _rupees(sum(item.price_paise * item.quantity for item in order.items))


def _rupees(paise: int) -> str:
    return str(Decimal(paise) / 100)
