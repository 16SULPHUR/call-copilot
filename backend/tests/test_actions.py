"""One click changes something in the company's system. So most of this is about when it doesn't.

Each test works as a visitor of the demo, who has a copy of the company. So an order that is
cancelled here isn't missing in other tests.
"""

from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from typing import Any
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from call_copilot.actions.view import possible_actions
from call_copilot.directory import Effect
from call_copilot.sandbox.companies import COMPANIES
from call_copilot.sandbox.samples import SampleCompany
from tests.test_calls import ring
from tests.test_people import browser
from tests.test_samples import as_customer

ANIL_AND_REKHA = "+919000000005"
SUNITA = "+919000000001"
VIKRAM = "+919100000004"
CANCEL = {"name": "cancel", "order_number": "HA1005"}


def visitor(client: TestClient, company: str = "appliances") -> TestClient:
    guest = browser(client)
    assert guest.post("/api/session/demo", json={"company": company}).status_code == 200
    return guest


def with_anil(guest: TestClient) -> str:
    """A call with somebody whose order can still be cancelled."""
    address = f"/api/calls/{ring(guest, ANIL_AND_REKHA)['id']}"
    guest.post(f"{address}/answer")
    call = guest.post(f"{address}/order", json={"order_number": "HA1005"}).json()
    assert call["customer"]["name"] == "Anil Mehta"
    return address


def test_cancelling_an_order(client: TestClient) -> None:
    guest = visitor(client)
    address = with_anil(guest)
    before = guest.post(f"{address}/order", json={"order_number": "HA1005"}).json()
    assert [(a["name"], a["order_number"]) for a in before["actions"]] == [("cancel", "HA1005")]
    assert "Order HA1005 (Induction cooktop) will be cancelled" in before["actions"][0]["warning"]
    assert before["customer"]["orders"][0]["status"] == "placed"

    after = guest.post(f"{address}/actions", json=CANCEL)
    assert after.status_code == 200
    call = after.json()
    assert call["customer"]["orders"][0]["status"] == "cancelled"
    assert call["actions"] == []
    assert [done["result"] for done in call["done"]] == [
        "Order HA1005 is cancelled, and the customer gets the money back."
    ]
    again = guest.post(f"{address}/actions", json=CANCEL)
    assert (again.status_code, "already done" in again.json()["detail"]) == (409, True)


def test_many_clicks_cancel_once(client: TestClient) -> None:
    guest = visitor(client)
    address = with_anil(guest)

    def click(_: int) -> int:
        return guest.post(f"{address}/actions", json=CANCEL).status_code

    with ThreadPoolExecutor() as pool:
        assert sorted(pool.map(click, range(4))) == [200, 409, 409, 409]


@pytest.mark.parametrize(
    ("body", "status"),
    [
        ({"name": "cancel", "order_number": "HA0990"}, 404),  # somebody else's order
        ({"name": "cancel", "order_number": "HA1005 "}, 404),
        ({"name": "refund_everything", "order_number": "HA1005"}, 404),
        ({"name": "cancel"}, 422),
    ],
)
def test_nothing_else_can_be_done(client: TestClient, body: dict[str, str], status: int) -> None:
    guest = visitor(client)
    address = with_anil(guest)
    assert guest.post(f"{address}/actions", json=body).status_code == status


def test_a_shipped_order_is_not_cancelled(client: TestClient) -> None:
    guest = visitor(client)
    call = ring(guest, SUNITA)
    guest.post(f"/api/calls/{call['id']}/answer")
    body = {"name": "cancel", "order_number": "HA1001"}
    refused = guest.post(f"/api/calls/{call['id']}/actions", json=body)
    assert refused.status_code == 409
    assert "isn't possible any more" in refused.json()["detail"]


def test_only_during_your_own_answered_call(client: TestClient) -> None:
    guest = visitor(client)
    call = ring(guest, ANIL_AND_REKHA)
    address = f"/api/calls/{call['id']}"
    guest.post(f"{address}/order", json={"order_number": "HA1005"})
    early = guest.post(f"{address}/actions", json=CANCEL)
    assert (early.status_code, early.json()["detail"]) == (409, "Answer the call first.")

    guest.post(f"{address}/answer")
    assert client.post(f"{address}/actions", json=CANCEL).status_code == 404  # not their call
    assert guest.post(f"/api/calls/{uuid4()}/actions", json=CANCEL).status_code == 404
    guest.cookies.clear()
    assert guest.post(f"{address}/actions", json=CANCEL).status_code == 401


def test_not_after_the_call_is_finished(client: TestClient) -> None:
    guest = visitor(client)
    address = with_anil(guest)
    ended = guest.post(f"{address}/end").json()  # nobody said a word, so there is no summary
    assert ended["actions"] == []
    late = guest.post(f"{address}/actions", json=CANCEL)
    assert (late.status_code, late.json()["detail"]) == (409, "This call is finished.")


def test_an_admin_forbids_it_while_the_button_is_on_the_screen(client: TestClient) -> None:
    guest = visitor(client)
    address = with_anil(guest)
    company = guest.get("/api/company").json()
    company["profile"]["actions"] = []
    saved = guest.post(
        "/api/company", json={"profile": company["profile"], "version": company["version"]}
    )
    assert saved.status_code == 200
    assert guest.post(f"{address}/actions", json=CANCEL).status_code == 404


def test_the_internet_provider_does_other_things(client: TestClient, today: date) -> None:
    guest = visitor(client, "internet")
    call = ring(guest, VIKRAM)
    address = f"/api/calls/{call['id']}"
    ready = guest.post(f"{address}/answer").json()
    assert [action["label"] for action in ready["actions"]] == ["Switch on for 3 days"]
    body = {"name": "switch_on", "order_number": "IN2004"}
    done = guest.post(f"{address}/actions", json=body).json()
    line = done["customer"]["orders"][0]
    assert line["status"] == "active"
    assert line["facts"]["bill_due_on"] == (today + timedelta(days=3)).isoformat()
    assert [action["label"] for action in done["actions"]] == ["Restart line"]


@pytest.mark.parametrize("company", COMPANIES.values(), ids=COMPANIES.keys())
def test_no_warning_talks_about_something_unknown(company: SampleCompany, today: date) -> None:
    seen = set()
    for person in company.people(today):
        customer = as_customer(person)
        for action in possible_actions(company.profile, customer, frozenset(Effect), [], today):
            seen.add(action.name)
            assert "unknown" not in action.warning
            assert "{" not in action.warning
    assert seen == {action.name for action in company.profile.actions}  # each can be tried out


def broken(change: Any) -> Any:
    def apply(profile: Any) -> None:
        profile["actions"][0].update(change)

    return apply


@pytest.mark.parametrize(
    ("break_it", "explanation"),
    [
        (broken({"allowed_if": []}), "“Cancel order” needs a condition about the status."),
        (broken({"done": "{item} is gone"}), "is about the whole order, so write {items}."),
        (broken({"warning": "{moon}"}), "Nothing is known as “moon” about orders."),
        (
            broken({"changes": [{"fact": "status", "value": "lost"}]}),
            "Orders are never “lost”.",
        ),
        (
            broken({"changes": [{"fact": "warranty_until", "days": 1}]}),
            "can't use “warranty_until”, because that belongs to one item.",
        ),
        (lambda profile: profile["policies"].append(profile["policies"][0]), "Two policies are"),
    ],
)
def test_mistakes_in_the_settings_are_explained(
    client: TestClient, break_it: Any, explanation: str
) -> None:
    guest = visitor(client)
    company = guest.get("/api/company").json()
    break_it(company["profile"])
    refused = guest.post(
        "/api/company", json={"profile": company["profile"], "version": company["version"]}
    )
    assert refused.status_code == 422
    assert explanation in refused.json()["detail"]
