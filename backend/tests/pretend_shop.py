"""A pretend Shopify that lives in memory, so the tests need no store, no keys and no internet.

It knows only the questions our code asks. That the real Shopify answers the same way was checked by
hand against a real test store. These tests can't notice if Shopify changes something later.
"""

import json
import re
from typing import Any

import httpx2

from call_copilot.shopify.client import ShopifyClient


class PretendShop:
    def __init__(self) -> None:
        self.people: dict[str, dict[str, Any]] = {}
        self.products: dict[str, dict[str, Any]] = {}
        self.questions: list[str] = []  # the name of every question, in the order they came
        self.sign_ins = 0
        # Things a test can change:
        self.is_test_store = True
        self.down = False
        self.keys_are_good = True
        self.pass_number = 1  # raise it, and earlier passes stop working
        self.next_problem: list[str] = []  # refuse the next questions with these codes
        self.orders_until_too_fast: int | None = None
        self.refuses_to_cancel = False
        self.keeps_the_money = False
        self.looks_until_cancelled: int | None = 1  # None: it never gets done
        self._last_id = 31713621278890  # as long as real ones: they don't fit in a small number

    def client(self) -> ShopifyClient:
        network = httpx2.MockTransport(self.answer)
        return ShopifyClient("pretend.myshopify.com", "our-id", "our-secret", network)

    def answer(self, request: httpx2.Request) -> httpx2.Response:
        assert request.url.host == "pretend.myshopify.com"
        if self.down:
            raise httpx2.ConnectTimeout("no answer")
        if request.url.path == "/admin/oauth/access_token":
            self.sign_ins += 1
            if not self.keys_are_good:
                return httpx2.Response(400, text="invalid_client")
            return httpx2.Response(
                200, json={"access_token": f"pass-{self.pass_number}", "expires_in": 86399}
            )
        if request.headers["X-Shopify-Access-Token"] != f"pass-{self.pass_number}":
            return httpx2.Response(401, json={"errors": "[API] Invalid access token"})
        if self.next_problem:
            problem = {"message": "+919000000001", "extensions": {"code": self.next_problem.pop(0)}}
            return httpx2.Response(200, json={"errors": [problem]})
        body = json.loads(request.content)
        name = re.search(r"(?:query|mutation) (\w+)", body["query"])
        assert name
        self.questions.append(name[1])
        answer = getattr(self, f"_{name[1]}")(**body["variables"])
        return httpx2.Response(200, json={"data": answer})

    def _new_id(self, kind: str) -> str:
        self._last_id += 1
        return f"gid://shopify/{kind}/{self._last_id}"

    # ---------- Questions ----------

    def _WhichShop(self) -> Any:
        return {"shop": {"name": "Pretend shop"}}

    def _FindCustomers(self, search: str) -> Any:
        # Returns everyone, like a search that is far too generous. Our code must check for itself.
        assert re.fullmatch(r"phone:\+\d+", search)
        return {"customers": {"nodes": list(self.people.values())}}

    def _SearchCustomers(self, search: str) -> Any:
        # Like the real one, tried on 25 December 2026: every word has to begin a name.
        assert re.fullmatch(r"(\w+\*( |$))*", search)
        words = search.lower().replace("*", "").split()
        found = []
        for person in self.people.values():
            names = [str(person[part] or "").lower() for part in ("firstName", "lastName")]
            if all(any(name.startswith(word) for name in names) for word in words):
                found.append(person)
        return {"customers": {"nodes": found}}

    def _GetNames(self, ids: list[str]) -> Any:
        return {"nodes": [self.people.get(id) for id in ids]}

    def _FindOrder(self, search: str) -> Any:
        assert re.fullmatch(r'name:"([A-Z0-9]+)" OR name:"#\1"', search)
        orders = [{**o, "customer": p} for p in self.people.values() for o in p["orders"]["nodes"]]
        return {"orders": {"nodes": orders}}

    def _GetOrder(self, search: str) -> Any:
        assert re.fullmatch(r'name:"([A-Za-z0-9]+)" OR name:"#\1"', search)
        orders = [{**o, "customer": p} for p in self.people.values() for o in p["orders"]["nodes"]]
        return {"orders": {"nodes": orders}}  # far too generous, like the other searches

    def _the_order(self, id: str) -> dict[str, Any]:
        everyone = self.people.values()
        found: dict[str, Any] = next(
            order for person in everyone for order in person["orders"]["nodes"] if order["id"] == id
        )
        return found

    def _CancelOrder(self, id: str, note: str) -> Any:
        assert len(note) <= 255
        refused = self.refuses_to_cancel or self._the_order(id)["cancelledAt"]
        return {"orderCancel": {"orderCancelUserErrors": [{"code": "INVALID"}] if refused else []}}

    def _IsCancelled(self, id: str) -> Any:
        order = self._the_order(id)
        if self.looks_until_cancelled is not None:
            self.looks_until_cancelled -= 1
            if self.looks_until_cancelled < 0:
                order["cancelledAt"] = "2026-07-02T06:00:00Z"
        kept = order["paid"] if self.keeps_the_money or not order["cancelledAt"] else "0.0"
        money = {"shopMoney": {"amount": kept}}
        return {"order": {"cancelledAt": order["cancelledAt"], "netPaymentSet": money}}

    def _GetCustomer(self, id: str, fields: str) -> Any:
        person = self.people.get(id)
        ours = {"languages": None, "since": None}
        for field in person["metafields"] if person else []:
            assert field["namespace"] == fields
            ours["since" if field["key"] == "customer_since" else "languages"] = field
        return {"customer": {**person, **ours} if person else None}

    # ---------- What the loader of the demo customers needs ----------

    def _IsTestStore(self) -> Any:
        return {"shop": {"plan": {"partnerDevelopment": self.is_test_store}}}

    def _OldCustomers(self, search: str) -> Any:
        return {"customers": {"nodes": list(self.people.values())}}  # far too generous again

    def _DeleteOrder(self, id: str) -> Any:
        for person in self.people.values():
            person["orders"]["nodes"] = [o for o in person["orders"]["nodes"] if o["id"] != id]
        return _done()

    def _DeleteCustomer(self, id: str) -> Any:
        if self.people[id]["orders"]["nodes"]:
            return _refused("Customer can't be deleted because they have orders")
        del self.people[id]
        return _done()

    def _SaveProduct(self, handle: str, product: dict[str, Any]) -> Any:
        assert product["handle"] == handle
        known = self.products.setdefault(handle, {"id": self._new_id("ProductVariant")})
        known.update(title=product["title"], price=product["variants"][0]["price"])
        return _done(product={"variants": {"nodes": [{"id": known["id"]}]}})

    def _AddCustomer(self, customer: dict[str, Any]) -> Any:
        number = customer.get("phone")
        taken = [p["defaultPhoneNumber"] for p in self.people.values()]
        if number and {"phoneNumber": number} in taken:
            return _refused("Phone has already been taken")
        return _done(customer={"id": self.add_person(**customer)["id"]})

    def add_person(self, **customer: Any) -> dict[str, Any]:
        """Also used by tests, as if someone typed a customer into the store by hand."""
        addresses = customer.get("addresses", [])
        number, email = customer.get("phone"), customer.get("email")
        person = {
            "id": self._new_id("Customer"),
            "firstName": customer.get("firstName"),
            "lastName": customer.get("lastName"),
            "tags": customer.get("tags", []),
            "createdAt": "2026-06-30T20:00:00Z",
            "defaultPhoneNumber": {"phoneNumber": number} if number else None,
            "defaultEmailAddress": {"emailAddress": email} if email else None,
            "defaultAddress": addresses[0] if addresses else None,
            "addressesV2": {"nodes": addresses},
            "metafields": customer.get("metafields", []),
            "orders": {"nodes": []},
        }
        self.people[str(person["id"])] = person
        return person

    def _AddOrder(self, order: dict[str, Any]) -> Any:
        if self.orders_until_too_fast is not None:
            self.orders_until_too_fast -= 1
            if self.orders_until_too_fast < 0:
                self.orders_until_too_fast = None  # a moment later it works again
                return _refused("Too many attempts. Please try again later.")
        variants = {p["id"]: p for p in self.products.values()}
        items = [
            {
                "title": variants[item["variantId"]]["title"],
                "quantity": item["quantity"],
                "originalUnitPriceSet": {
                    "shopMoney": {"amount": variants[item["variantId"]]["price"]}
                },
                "customAttributes": [
                    {"key": p["name"], "value": p["value"]} for p in item["properties"]
                ],
            }
            for item in order["lineItems"]
        ]
        self.add_order(
            self.people[order["customer"]["toAssociate"]["id"]],
            name=order["name"],
            sourceName=order["sourceName"],
            processedAt=order["processedAt"],
            displayFulfillmentStatus=order.get("fulfillmentStatus", "UNFULFILLED"),
            customAttributes=order["customAttributes"],
            paid=order["transactions"][0]["amountSet"]["shopMoney"]["amount"],
            lineItems={"nodes": items},
        )
        return _done()

    def add_order(self, person: dict[str, Any], **details: Any) -> None:
        plain = {
            "id": self._new_id("Order"),
            "name": "#1001",
            "sourceName": "web",
            "processedAt": "2026-06-30T20:00:00Z",
            "cancelledAt": None,
            "paid": "0.0",
            "returnStatus": "NO_RETURN",
            "displayFulfillmentStatus": "UNFULFILLED",
            "customAttributes": [],
            "fulfillments": [],
            "lineItems": {"nodes": []},
        }
        person["orders"]["nodes"].append({**plain, **details})


def _done(**result: Any) -> Any:
    return {"result": {**result, "userErrors": []}}


def _refused(message: str) -> Any:
    return {"result": {"userErrors": [{"message": message}]}}
