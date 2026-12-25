"""The extra fields we need in HubSpot, and the command that adds them.

HubSpot knows tickets, contacts and calls, but not which of our forms a ticket came from, or what
was promised on a call. Like most help desks, it lets a company add fields of its own for that. In
HubSpot you find them in a group called "Call Copilot".
"""

from typing import Any

from call_copilot.directory import CompanyDownError
from call_copilot.hubspot.client import HubSpotClient, RefusedError

GROUP = {"name": "call_copilot", "label": "Call Copilot"}

CUSTOMER = "copilot_customer"  # the customer's number in the shop
SUBMISSION = "copilot_submission"  # which form or call this came from, so nothing is filed twice
KIND = "copilot_kind"
ORDER = "copilot_order"
DUE_ON = "copilot_due_on"
OUTCOME = "copilot_outcome"
PROMISE = "copilot_promise"
PROMISE_ON = "copilot_promise_on"
KEPT_ON = "copilot_promise_kept_on"


def _text(name: str, label: str, unique: bool = False) -> dict[str, Any]:
    # "unique" makes HubSpot refuse a second record with the same value. It also lets us fetch a
    # record by this field instead of by HubSpot's own number.
    field: dict[str, Any] = {"name": name, "label": label, "type": "string", "fieldType": "text"}
    return {**field, "hasUniqueValue": True} if unique else field


def _day(name: str, label: str) -> dict[str, Any]:
    return {"name": name, "label": label, "type": "date", "fieldType": "date"}


EXTRA: dict[str, list[dict[str, Any]]] = {
    "contacts": [_text(CUSTOMER, "Customer number", unique=True)],
    "tickets": [
        _text(SUBMISSION, "Form", unique=True),
        _text(CUSTOMER, "Customer number"),
        _text(KIND, "Kind of form"),
        _text(ORDER, "Order number"),
        _day(DUE_ON, "Due on"),
    ],
    "calls": [
        _text(SUBMISSION, "Call", unique=True),
        _text(CUSTOMER, "Customer number"),
        _text(OUTCOME, "Outcome"),
        _text(PROMISE, "What we promised"),
        _day(PROMISE_ON, "Promised by"),
        _day(KEPT_ON, "Promise kept on"),
    ],
}


async def prepare(hub: HubSpotClient) -> int:
    """Adds what is missing, and returns how much that was. Running it twice does no harm."""
    added = 0
    for kind, fields in EXTRA.items():
        existing = await hub.get(f"/crm/v3/properties/{kind}")
        if existing is None:
            raise CompanyDownError(f"This HubSpot account has no {kind}.")
        names = {field["name"] for field in existing["results"]}
        missing = [field for field in fields if field["name"] not in names]
        if missing:
            try:
                await hub.post(f"/crm/v3/properties/{kind}/groups", GROUP)
            except RefusedError:
                pass  # the group is there already
        for field in missing:
            await hub.post(f"/crm/v3/properties/{kind}", {**field, "groupName": GROUP["name"]})
            added += 1
    return added
