"""A call from ringing to ended, through the same web addresses the frontend uses."""

from concurrent.futures import ThreadPoolExecutor
from typing import Any
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from call_copilot.app import create_app
from call_copilot.config import Settings


def ring(client: TestClient, phone: str | None) -> dict[str, Any]:
    response = client.post("/api/sandbox/calls", json={"phone": phone})
    assert response.status_code == 200, response.text
    call: dict[str, Any] = response.json()
    return call


def test_a_known_caller_is_recognised_while_the_phone_rings(client: TestClient) -> None:
    call = ring(client, "09000000001")
    assert (call["status"], call["caller"]) == ("ringing", "known")
    assert call["customer"]["name"] == "Sunita Rao"
    assert [reason["title"] for reason in call["likely_reasons"]] == [
        "Delivery is 4 days late",
        "Contacted us twice in the last 7 days",
    ]


def test_every_sample_caller_shows_what_it_is_meant_to(client: TestClient) -> None:
    seen = {}
    for sample in client.get("/api/sandbox/callers").json()["callers"]:
        call = ring(client, sample["phone"])
        first_reason = call["likely_reasons"][0]["title"] if call["likely_reasons"] else None
        seen[sample["name"]] = (call["caller"], first_reason)
        client.post(f"/api/calls/{call['id']}/end")
    assert seen == {
        "Sunita Rao": ("known", "Delivery is 4 days late"),
        "Imran Qureshi": ("known", "Refund for electric kettle is 3 days overdue"),
        "Kavita Sharma": ("known", "Delivered 2 days ago"),
        "Harpreet Gill": ("known", "Repair visit for ceiling fan is due tomorrow"),
        "Mehta family": ("shared", None),
        "New number": ("unknown", None),
        "Hidden number": ("hidden", None),
    }


def test_a_shared_number_shows_no_details_until_someone_is_picked(client: TestClient) -> None:
    call = ring(client, "9000000005")
    assert call["customer"] is None
    assert [person["name"] for person in call["same_number"]] == ["Anil Mehta", "Rekha Mehta"]

    pick = f"/api/calls/{call['id']}/customer"
    rekha, anil = call["same_number"][1], call["same_number"][0]
    picked = client.post(pick, json={"customer_id": rekha["id"]}).json()
    assert (picked["caller"], picked["customer"]["name"]) == ("known", "Rekha Mehta")
    # A wrong pick can be corrected during the call.
    corrected = client.post(pick, json={"customer_id": anil["id"]}).json()
    assert corrected["customer"]["name"] == "Anil Mehta"


def test_only_people_on_that_number_can_be_picked(client: TestClient) -> None:
    call = ring(client, "9000000005")
    sunita = 1
    response = client.post(f"/api/calls/{call['id']}/customer", json={"customer_id": sunita})
    assert response.status_code == 409


@pytest.mark.parametrize("phone", ["9000000099", None, "9000000003"])
def test_an_order_number_finds_the_customer(client: TestClient, phone: str | None) -> None:
    """For an unknown number, a hidden one, and someone using another customer's phone."""
    address = f"/api/calls/{ring(client, phone)['id']}/order"
    wrong = client.post(address, json={"order_number": "HA9999"})
    assert (wrong.status_code, "No order has that number" in wrong.json()["detail"]) == (404, True)
    found = client.post(address, json={"order_number": "ha 1002"}).json()
    assert (found["caller"], found["customer"]["name"]) == ("known", "Imran Qureshi")


def test_a_call_only_moves_forward(client: TestClient) -> None:
    address = f"/api/calls/{ring(client, '9000000001')['id']}"
    answered = client.post(f"{address}/answer").json()
    assert answered["status"] == "active"
    assert answered["answered_at"] is not None
    assert client.post(f"{address}/answer").status_code == 409
    assert client.post(f"{address}/end").json()["status"] == "ended"
    for step in ("answer", "end"):
        assert client.post(f"{address}/{step}").status_code == 409
    assert client.post(f"/api/calls/{uuid4()}/answer").status_code == 404


def test_only_one_call_at_a_time_even_when_two_arrive_together(client: TestClient) -> None:
    def try_to_ring(phone: str) -> int:
        return client.post("/api/sandbox/calls", json={"phone": phone}).status_code

    with ThreadPoolExecutor() as pool:
        results = pool.map(try_to_ring, ["9000000001", "9000000002", "9000000003", "9000000004"])
    assert sorted(results) == [200, 409, 409, 409]


def test_the_log_has_no_personal_details(
    client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level("DEBUG", logger="call_copilot")
    call = ring(client, "9000000001")
    assert call["id"] in caplog.text
    assert "Sunita" not in caplog.text
    assert "9000000001" not in caplog.text


def test_there_is_no_simulated_phone_outside_the_sandbox(settings: Settings) -> None:
    real = settings.model_copy(update={"environment": "production"})
    with TestClient(create_app(real)) as client:
        assert client.get("/api/sandbox/callers").status_code == 404
        assert client.post("/api/sandbox/calls", json={"phone": None}).status_code == 404
