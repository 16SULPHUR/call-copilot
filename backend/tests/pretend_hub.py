"""A pretend HubSpot that lives in memory. The counterpart of pretend_shop.py.

It is as strict as the real one where that matters to us: it refuses fields that nobody added, a
second record with the same unique value and a second field with the same label. Its search is slow
to notice new records.
"""

import json
import re
from datetime import UTC, datetime
from typing import Any

import httpx2

from call_copilot.hubspot.client import HubSpotClient

KEY = "pretend-key"
PLURAL = {"contacts", "tickets", "calls"}

KNOWN = {
    "contacts": {"email", "firstname", "lastname", "phone", "mobilephone"},
    "tickets": {"subject", "content", "hs_pipeline", "hs_pipeline_stage", "createdate"},
    "calls": {
        "hs_timestamp",
        "hs_call_title",
        "hs_call_body",
        "hs_call_status",
        "hs_call_direction",
    },
}


def _stage(number: str, label: str, state: str, order: int) -> dict[str, Any]:
    metadata = {"ticketState": state}
    return {"id": number, "label": label, "displayOrder": order, "metadata": metadata}


class PretendHub:
    def __init__(self) -> None:
        self.records: dict[str, dict[str, dict[str, Any]]] = {kind: {} for kind in PLURAL}
        self.links: dict[str, dict[str, list[str]]] = {}  # contact -> kind -> numbers
        self.fields = {kind: set(names) for kind, names in KNOWN.items()}
        self.unique: dict[str, set[str]] = {kind: set() for kind in PLURAL}
        self.groups: set[str] = set()
        # A real account comes with hundreds of fields. These have labels that we might want too.
        self.labels = {kind: {"Form": "its own", "Call": "its own"} for kind in PLURAL}
        self.described: dict[str, dict[str, Any]] = {}  # of tickets, by name
        self.requests: list[str] = []
        self.pipelines = [
            {
                "id": "0",
                "label": "Support",
                "displayOrder": 0,
                # Not in order on purpose: HubSpot doesn't promise one.
                "stages": [
                    _stage("4", "Closed", "CLOSED", 3),
                    _stage("1", "New", "OPEN", 0),
                    _stage("2", "Waiting for us", "OPEN", 1),
                ],
            }
        ]
        # Things a test can change:
        self.down = False
        self.key_is_good = True
        self.missing = ""  # a permission that the key doesn't have
        self.too_many = 0  # refuse this many requests, as if there had been too many
        self.search_is_behind = False  # new records and changes don't show up in a search
        self.lose_answer_of = ""  # do what was asked at this address, but the answer never arrives
        self._last_number = 500

    def client(self) -> HubSpotClient:
        return HubSpotClient(KEY, httpx2.MockTransport(self.answer))

    def add(self, kind: str, contact: str | None = None, **properties: Any) -> str:
        """Somebody types this into HubSpot, without the copilot."""
        self._last_number += 1
        number = str(self._last_number)
        now = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%S.000Z")
        its = {"createdate": now, **properties} if kind == "tickets" else properties
        searchable = None if self.search_is_behind else dict(its)
        self.records[kind][number] = {"id": number, "properties": its, "searchable": searchable}
        if contact:
            self.links.setdefault(contact, {}).setdefault(kind, []).append(number)
        return number

    def only(self, kind: str) -> dict[str, Any]:
        """The properties of the one record there is."""
        (record,) = self.records[kind].values()
        found: dict[str, Any] = record["properties"]
        return found

    # ---------- Answering ----------

    def answer(self, request: httpx2.Request) -> httpx2.Response:
        assert request.url.host == "api.hubapi.com"
        path = request.url.path
        self.requests.append(f"{request.method} {path}")
        if self.down:
            raise httpx2.ConnectTimeout("no answer")
        if not self.key_is_good or request.headers["Authorization"] != f"Bearer {KEY}":
            return httpx2.Response(401, json={"message": "+919000000001"})
        if self.missing:
            explained = {"message": "+919000000001", "requiredGranularScopes": [self.missing]}
            return httpx2.Response(403, json={"category": "MISSING_SCOPES", "errors": [explained]})
        if self.too_many:
            self.too_many -= 1
            return httpx2.Response(429, json={"policyName": "TEN_SECONDLY_ROLLING"})
        body = json.loads(request.content) if request.content else {}
        status, answer = self._handle(request.method, path, dict(request.url.params), body)
        if self.lose_answer_of == path:
            self.lose_answer_of = ""
            raise httpx2.ReadTimeout("no answer")
        return httpx2.Response(status, json=answer)

    def _handle(
        self, method: str, path: str, query: dict[str, str], body: dict[str, Any]
    ) -> tuple[int, Any]:
        if path == "/account-info/v3/details":
            return 200, {"portalId": 4711}
        if path == "/crm/v3/pipelines/tickets":
            return 200, {"results": self.pipelines}
        if found := re.fullmatch(r"/crm/v3/properties/(\w+)(/groups)?", path):
            return self._property(method, found[1], bool(found[2]), body)
        if found := re.fullmatch(r"/crm/v3/objects/(\w+)/batch/read", path):
            wanted = [entry["id"] for entry in body["inputs"]]
            shown = [self._show(found[1], number, body["properties"]) for number in wanted]
            return 200, {"results": shown}
        if found := re.fullmatch(r"/crm/v3/objects/(\w+)/search", path):
            return 200, {"results": self._search(found[1], body)}
        if found := re.fullmatch(r"/crm/v3/objects/(\w+)", path):
            if method == "GET":
                return 200, {"results": [{"id": number} for number in self.records[found[1]]]}
            return self._create(found[1], body)
        found = re.fullmatch(r"/crm/v3/objects/(\w+)/([\w-]+)", path)
        assert found, path
        return self._one(method, found[1], found[2], query, body)

    def describe(self, name: str, label: str, kind: str, input_kind: str, **options: str) -> None:
        """A field that the company has added to its tickets."""
        choices = [{"value": value, "label": text} for value, text in options.items()]
        self.fields["tickets"].add(name)
        self.described[name] = {
            "name": name,
            "label": label,
            "type": kind,
            "fieldType": input_kind,
            "options": choices,
        }

    def _property(
        self, method: str, kind: str, is_group: bool, body: dict[str, Any]
    ) -> tuple[int, Any]:
        if method == "GET":
            plain = {"label": "Text", "type": "string", "fieldType": "text", "hidden": True}
            return 200, {
                "results": [
                    self.described.get(name) or {"name": name, **plain}
                    for name in sorted(self.fields[kind])
                ]
            }
        if is_group:
            if kind in self.groups:
                return 409, {"message": "exists"}
            self.groups.add(kind)
            return 201, {}
        assert body["groupName"] == "call_copilot" and kind in self.groups
        owner = self.labels[kind].get(body["label"])
        if owner == "its own" or owner in self.fields[kind]:  # a removed field frees its label
            problem = "PropertyValidationError.NON_UNIQUE_PROPERTY_LABEL"
            return 400, {"message": "Property labels must be unique", "subCategory": problem}
        self.labels[kind][body["label"]] = body["name"]
        self.fields[kind].add(body["name"])
        if body.get("hasUniqueValue"):
            self.unique[kind].add(body["name"])
        return 201, body

    def _create(self, kind: str, body: dict[str, Any]) -> tuple[int, Any]:
        its = body["properties"]
        if problem := self._refuse(kind, its, None):
            return problem
        contact = None
        for link in body.get("associations", []):
            number = {"tickets": 16, "calls": 194}[kind]
            assert link["types"][0]["associationTypeId"] == number
            contact = link["to"]["id"]
        return 201, self._show(kind, self.add(kind, contact, **its), list(its))

    def _refuse(self, kind: str, its: dict[str, Any], itself: str | None) -> tuple[int, Any] | None:
        if unknown := set(its) - self.fields[kind]:
            return 400, {"message": f"Property doesn't exist: {unknown}"}
        for name in self.unique[kind] | {"email"}:
            for number, other in self.records[kind].items():
                if name in its and number != itself and other["properties"].get(name) == its[name]:
                    # The real one has a different answer for an email address that exists already.
                    return (409 if name == "email" else 400), {"message": "exists"}
        return None

    def _one(
        self, method: str, kind: str, number: str, query: dict[str, str], body: dict[str, Any]
    ) -> tuple[int, Any]:
        if name := query.get("idProperty"):
            assert name in self.unique[kind], "only works for a field with unique values"
            records = self.records[kind].values()
            number = next((r["id"] for r in records if r["properties"].get(name) == number), "")
        record = self.records[kind].get(number)
        if record is None:
            return 404, {}
        if method == "PATCH":
            if problem := self._refuse(kind, body["properties"], number):
                return problem
            record["properties"].update(body["properties"])
            if not self.search_is_behind:
                record["searchable"] = dict(record["properties"])
        answer = self._show(kind, number, query.get("properties", "").split(","))
        if "associations" in query:
            answer["associations"] = {
                other: {"results": [{"id": n, "type": f"contact_to_{other}"} for n in numbers * 2]}
                for other, numbers in self.links.get(number, {}).items()
            }
        return 200, answer

    def _show(self, kind: str, number: str, properties: list[str]) -> dict[str, Any]:
        its = self.records[kind][number]["properties"]
        return {"id": number, "properties": {name: its.get(name) or None for name in properties}}

    def _search(self, kind: str, body: dict[str, Any]) -> list[dict[str, Any]]:
        def fits(its: dict[str, Any], test: dict[str, Any]) -> bool:
            name = test["propertyName"]
            if name.startswith("hs_searchable_calculated_"):
                field = "phone" if "phone_number" in name else "mobilephone"
                return bool(its.get(field, "").endswith(test["value"]))
            value = its.get(name)
            match test["operator"]:
                case "EQ":
                    return bool(value == test["value"])
                case "HAS_PROPERTY":
                    return bool(value)
                case "IN":
                    return value in test["values"]
                case "GTE":
                    moment = datetime.fromisoformat(value or "1970-01-01T00:00:00Z")
                    return moment.timestamp() * 1000 >= int(test["value"])
            raise AssertionError(test)

        return [
            self._show(kind, number, body["properties"])
            for number, record in reversed(self.records[kind].items())
            if record["searchable"]
            and any(
                all(fits(record["searchable"], test) for test in group["filters"])
                for group in body["filterGroups"]
            )
        ]
