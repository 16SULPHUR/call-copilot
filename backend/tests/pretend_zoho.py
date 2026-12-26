"""A pretend Zoho Desk that lives in memory. The counterpart of pretend_hub.py.

It is made after Zoho's published description of its API, and is as strict where that matters to us:
passes run out, a code works once, an empty list comes back as "204 no content", and an unknown
field is refused. Its search may be slow to notice changes. How it says no to wrong keys was checked
against the real Zoho on 26 December 2026.
"""

import json
import re
from datetime import UTC, datetime, timedelta
from fnmatch import fnmatch
from typing import Any
from urllib.parse import parse_qsl

import httpx2

from call_copilot.zoho.client import ZohoClient, ZohoKeys

ACCOUNT, DEPARTMENT = "60001", "7001"
CLIENT_ID, CLIENT_SECRET, CODE, TOKEN = "1000.PRETEND", "our-secret", "the-code", "refresh-1"
KEYS = ZohoKeys("in", CLIENT_ID, CLIENT_SECRET, TOKEN, ACCOUNT)

CONTACT_FIELDS = {"firstName", "lastName", "email", "phone", "mobile"}
TICKET_FIELDS = {
    "subject",
    "description",
    "contactId",
    "departmentId",
    "status",
    "channel",
    "dueDate",
    "priority",
    "category",
    "subCategory",
    "classification",
    "cf",
}
STATUS_TYPES = {"Open": "Open", "Closed": "Closed", "On Hold": "On Hold", "Escalated": "Open"}
# Not in the list of a contact's tickets: there, Zoho leaves out the long texts.
ONLY_ALONE = {"description", "cf"}


class PretendZoho:
    def __init__(self) -> None:
        self.contacts: dict[str, dict[str, Any]] = {}
        self.tickets: dict[str, dict[str, Any]] = {}
        self.searchable: dict[str, dict[str, Any]] = {}  # what the search knows, by number
        self.fields: list[dict[str, Any]] = [
            {"apiName": "subject", "displayLabel": "Subject", "type": "Text"},
        ]
        self.organizations = [
            {"id": "60000", "companyName": "An old try", "isDefault": False},
            {"id": ACCOUNT, "companyName": "Test Shop ", "isDefault": True},
        ]
        self.departments = [{"id": DEPARTMENT, "name": "Support", "isDefault": True}]
        self.requests: list[str] = []  # at the desk
        self.passes = 0  # how many were handed out
        # Things a test can change:
        self.down = False
        self.keys_are_good = True
        self.pass_is_good = True  # False: the current one was taken back early
        self.missing = False  # a permission that the keys don't have
        self.too_many = 0  # refuse this many requests, as if there had been too many
        self.used_up = False  # no more requests today
        self.search_is_behind = False  # new records and changes don't show up in a search
        self.lose_answer_of = ""  # do what was asked at this address, but the answer never arrives
        self.code_is_good = True
        self._last_number = 900000000000

    def transport(self) -> httpx2.MockTransport:
        return httpx2.MockTransport(self.answer)

    def client(self) -> ZohoClient:
        return ZohoClient(KEYS, self.transport())

    # ---------- What people do in Zoho, without the copilot ----------

    def add_contact(self, **its: str) -> str:
        number = self._new_number()
        self.contacts[number] = {"id": number, "isTrashed": False, **its}
        self._let_search_know(self.contacts[number])
        return number

    def add_ticket(self, contact: str, subject: str, status: str = "Open", **its: Any) -> str:
        number = self._new_number()
        self.tickets[number] = {
            "id": number,
            "ticketNumber": str(100 + len(self.tickets) + 1),
            "contactId": contact,
            "subject": subject,
            "status": status,
            "statusType": STATUS_TYPES[status],
            "createdTime": _moment(datetime.now(UTC)),
            "dueDate": None,
            "isSpam": False,
            **its,
        }
        self._let_search_know(self.tickets[number])
        return number

    def change_ticket(self, number: str, **its: Any) -> None:
        self.tickets[number].update(its)
        if "status" in its:
            self.tickets[number]["statusType"] = STATUS_TYPES[its["status"]]
        self._let_search_know(self.tickets[number])

    def delete_ticket(self, number: str) -> None:
        del self.tickets[number]
        self.searchable.pop(number, None)

    def only_ticket(self) -> dict[str, Any]:
        (ticket,) = self.tickets.values()
        return ticket

    def only_contact(self) -> dict[str, Any]:
        (contact,) = self.contacts.values()
        return contact

    def _new_number(self) -> str:
        self._last_number += 1
        return str(self._last_number)

    def _let_search_know(self, record: dict[str, Any]) -> None:
        if not self.search_is_behind:
            self.searchable[record["id"]] = dict(record)

    # ---------- Answering ----------

    def answer(self, request: httpx2.Request) -> httpx2.Response:
        if self.down:
            raise httpx2.ConnectTimeout("no answer")
        if request.url.host == "accounts.zoho.in":
            assert (request.method, request.url.path) == ("POST", "/oauth/v2/token")
            return self._token(dict(parse_qsl(request.content.decode())))
        assert request.url.host == "desk.zoho.in"
        path = request.url.path.removeprefix("/api/v1")
        self.requests.append(f"{request.method} {path}")
        if not self.pass_is_good or request.headers["Authorization"] != (
            f"Zoho-oauthtoken pass-{self.passes}"
        ):
            return _problem(401, "INVALID_OAUTH")
        if self.missing:
            return _problem(403, "SCOPE_MISMATCH")
        if self.used_up:
            return _problem(429, "THRESHOLD_EXCEEDED")
        if self.too_many:
            self.too_many -= 1
            return _problem(429, "TOO_MANY_REQUESTS")
        if path != "/accessibleOrganizations":
            assert request.headers["orgId"] == ACCOUNT
        body = json.loads(request.content) if request.content else {}
        reply = self._handle(request.method, path, dict(request.url.params), body)
        if self.lose_answer_of == f"{request.method} {path}":
            self.lose_answer_of = ""
            raise httpx2.ReadTimeout("no answer")
        return reply

    def _token(self, form: dict[str, str]) -> httpx2.Response:
        # The real one says 200 for all of these.
        if form["client_id"] != CLIENT_ID:
            return httpx2.Response(200, json={"error": "invalid_client"})
        if form["client_secret"] != CLIENT_SECRET:
            return httpx2.Response(200, json={"error": "invalid_client_secret"})
        granted: dict[str, Any] = {"token_type": "Bearer", "expires_in": 3600}
        if form["grant_type"] == "authorization_code":
            if form["code"] != CODE or not self.code_is_good:
                return httpx2.Response(200, json={"error": "invalid_code"})
            self.code_is_good = False  # it works only once
            granted["refresh_token"] = TOKEN
        elif form["refresh_token"] != TOKEN or not self.keys_are_good:
            return httpx2.Response(200, json={"error": "invalid_code"})
        self.passes += 1
        self.pass_is_good = True
        return httpx2.Response(200, json={**granted, "access_token": f"pass-{self.passes}"})

    def _handle(
        self, method: str, path: str, query: dict[str, str], body: dict[str, Any]
    ) -> httpx2.Response:
        match method, path.strip("/").split("/"):
            case "GET", ["accessibleOrganizations"]:
                return _list(self.organizations)
            case "GET", ["organizations", number]:
                return _found(next((o for o in self.organizations if o["id"] == number), None))
            case "GET", ["departments"]:
                return _list(self.departments)
            case "GET", ["organizationFields"]:
                assert query == {"module": "tickets", "departmentId": DEPARTMENT}
                return _list(self.fields)
            case "GET", ["contacts" | "tickets" as kind]:
                records = self.contacts if kind == "contacts" else self.tickets
                return _list(list(records.values())[: int(query["limit"])])
            case "GET", ["contacts" | "tickets" as kind, "search"]:
                return self._search(self.contacts if kind == "contacts" else self.tickets, query)
            case "GET", ["contacts", number]:
                return _found(self.contacts.get(number))
            case "GET", ["contacts", number, "tickets"]:
                return self._tickets_of(number, query)
            case "POST", ["contacts"]:
                if wrong := set(body) - CONTACT_FIELDS or {"lastName"} - set(body):
                    return _wrong_fields(wrong)
                return _found(self.contacts[self.add_contact(**body)])
            case "POST", ["tickets"]:
                return self._add_ticket(body)
            case "PATCH", ["tickets", number]:
                if number not in self.tickets:
                    return _found(None)
                self.change_ticket(number, **body)
                return _found(self.tickets[number])
        raise AssertionError(f"{method} {path}")

    def _add_ticket(self, body: dict[str, Any]) -> httpx2.Response:
        own = {field["apiName"] for field in self.fields if field["apiName"].startswith("cf_")}
        wrong = (set(body) - TICKET_FIELDS) | (set(body.get("cf", {})) - own)
        wrong |= {"contactId", "departmentId", "subject"} - set(body)
        if body.get("contactId") not in self.contacts:
            wrong.add("contactId")
        for field in self.fields:
            allowed = [value["value"] for value in field.get("allowedValues", [])]
            value = body.get(field["apiName"]) or body.get("cf", {}).get(field["apiName"])
            if allowed and value and value not in allowed:
                wrong.add(field["apiName"])
        if wrong:
            return _wrong_fields(wrong)
        assert len(body["subject"]) <= 255
        more = {name: value for name, value in body.items() if name not in ("contactId", "subject")}
        return _found(self.tickets[self.add_ticket(body["contactId"], body["subject"], **more)])

    def _tickets_of(self, contact: str, query: dict[str, str]) -> httpx2.Response:
        assert query["sortBy"] == "-createdTime"
        if contact not in self.contacts:
            return _found(None)
        found = [
            {name: value for name, value in ticket.items() if name not in ONLY_ALONE}
            for ticket in self.tickets.values()
            if ticket["contactId"] == contact
        ]
        found.sort(key=lambda ticket: (ticket["createdTime"], ticket["id"]), reverse=True)
        return _list(found[: int(query["limit"])])

    def _search(self, records: dict[str, Any], query: dict[str, str]) -> httpx2.Response:
        limit = int(query.pop("limit"))
        assert limit <= 100 and query
        found = [
            record
            for number in records
            if (record := self.searchable.get(number))
            and all(
                any(fnmatch(str(record.get(name) or "").lower(), one) for one in wanted.split(","))
                for name, wanted in ((n, w.lower()) for n, w in query.items())
            )
        ]
        return _list(found[:limit])


def _moment(when: datetime) -> str:
    return when.strftime("%Y-%m-%dT%H:%M:%S.000Z")


def days_ago(days: int) -> str:
    return _moment(datetime.now(UTC) - timedelta(days=days))


def _list(records: list[dict[str, Any]]) -> httpx2.Response:
    return httpx2.Response(200, json={"data": records}) if records else httpx2.Response(204)


def _found(record: dict[str, Any] | None) -> httpx2.Response:
    return httpx2.Response(200, json=record) if record else _problem(404, "URL_NOT_FOUND")


def _wrong_fields(names: set[str]) -> httpx2.Response:
    errors = [
        {"fieldName": f"/{re.sub('[0-9]', '', name)}", "errorType": "invalid"} for name in names
    ]
    return _problem(422, "INVALID_DATA", errors=errors)


def _problem(status: int, code: str, **more: Any) -> httpx2.Response:
    # The message repeats something private, to prove that we never write it down.
    body = {"errorCode": code, "message": "+919000000001 sunita@example.com", **more}
    return httpx2.Response(status, json=body)
