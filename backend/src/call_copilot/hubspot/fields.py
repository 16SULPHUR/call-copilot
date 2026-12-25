"""The extra fields we need in HubSpot, and the command that adds them.

HubSpot knows tickets, contacts and calls, but not which of our forms a ticket came from, or what
was promised on a call. Like most help desks, it lets a company add fields of its own for that. In
HubSpot you find them in a group called "Call Copilot".
"""

from typing import Any

from call_copilot.directory import CompanyDownError, TicketField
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


# HubSpot refuses a second field with the same label, and it has hundreds of its own. One of them is
# called "Form", for example. So all our labels start with a word that theirs don't.


def _text(name: str, label: str, unique: bool = False) -> dict[str, Any]:
    # "unique" makes HubSpot refuse a second record with the same value. It also lets us fetch a
    # record by this field instead of by HubSpot's own number.
    field: dict[str, Any] = {"name": name, "label": label, "type": "string", "fieldType": "text"}
    return {**field, "hasUniqueValue": True} if unique else field


def _day(name: str, label: str) -> dict[str, Any]:
    return {"name": name, "label": label, "type": "date", "fieldType": "date"}


EXTRA: dict[str, list[dict[str, Any]]] = {
    "contacts": [_text(CUSTOMER, "Copilot customer number", unique=True)],
    "tickets": [
        _text(SUBMISSION, "Copilot form", unique=True),
        _text(CUSTOMER, "Copilot customer number"),
        _text(KIND, "Copilot kind of form"),
        _text(ORDER, "Copilot order number"),
        _day(DUE_ON, "Copilot due on"),
    ],
    "calls": [
        _text(SUBMISSION, "Copilot call", unique=True),
        _text(CUSTOMER, "Copilot customer number"),
        _text(OUTCOME, "Copilot outcome"),
        _text(PROMISE, "Copilot promise"),
        _day(PROMISE_ON, "Copilot promised by"),
        _day(KEPT_ON, "Copilot promise kept on"),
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


# HubSpot fills these in itself, or our ticket already does.
TAKEN = {"subject", "content", "createdate", "closed_date", "source_type"}


def ticket_field(its: dict[str, Any]) -> TicketField | None:
    """One of HubSpot's fields in our words. None if a form can't fill it in.

    `its` is how HubSpot describes the field.
    """
    name = str(its["name"])
    limits = its.get("modificationMetadata") or {}
    if (
        name in TAKEN
        or name.startswith(("copilot_", "hs_"))
        or its.get("hidden")
        or its.get("calculated")
        or limits.get("readOnlyValue")
    ):
        # Fields with "hs_" are HubSpot's own. The one that people do fill in is the priority.
        if name != "hs_ticket_priority":
            return None
    match its["type"], its.get("fieldType"):
        case "enumeration" | "bool", "select" | "radio" | "booleancheckbox":
            options = {
                str(option["value"]): str(option["label"])
                for option in its.get("options", [])
                if not option.get("hidden")
            }
            if not options:
                return None  # such as the ticket's owner: HubSpot keeps that list somewhere else
            return TicketField(name=name, label=its["label"], type="choice", options=options)
        case "date", _:
            return TicketField(name=name, label=its["label"], type="date")
        case "string", "text" | "textarea":
            return TicketField(name=name, label=its["label"], type="text")
    return None  # numbers, people, files: no field of ours has such a value
