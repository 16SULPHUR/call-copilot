"""The home page, the history and the customers page."""

from datetime import date, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient

from tests.test_calls import ring
from tests.test_demo import visitor  # noqa: F401 (a fixture)

SUNITA = "+919000000001"


def history(client: TestClient, **query: str) -> Any:
    return client.get("/api/history", params=query).json()


# ---------- History ----------


@pytest.mark.parametrize(
    ("text", "names"),
    [
        ("pillai", ["Meena Pillai"]),
        ("transport bolt", ["Meena Pillai"]),  # what was said, or what the summary says
        ("RQ2012", ["Arvind Joshi"]),
        ("90000 00012", ["Farah Khan"]),
        ("100%", []),  # a % is just a %
        ("nobody at all", []),
    ],
)
def test_searching_past_calls(
    visitor: TestClient,  # noqa: F811
    text: str,
    names: list[str],
) -> None:
    assert [call["customer_name"] for call in history(visitor, search=text)["calls"]] == names


def test_a_long_history_comes_in_pages(
    visitor: TestClient,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    everything = history(visitor)
    assert not everything["more"]
    monkeypatch.setattr("call_copilot.calls.history.PAGE", 4)
    first = history(visitor)
    second = history(visitor, before=first["calls"][-1]["started_at"])
    third = history(visitor, before=second["calls"][-1]["started_at"])
    assert [first["more"], second["more"], third["more"]] == [True, True, False]
    assert first["calls"] + second["calls"] + third["calls"] == everything["calls"]


def test_a_call_that_is_still_going_on_is_not_history(client: TestClient) -> None:
    call = ring(client, SUNITA)
    assert history(client)["calls"] == []
    client.post(f"/api/calls/{call['id']}/end")
    past = history(client)["calls"][0]
    assert (past["customer_name"], past["seconds"]) == ("Sunita Rao", None)
    assert past["phone"] == "+91 90000 00001"


# ---------- Home ----------


def test_the_home_page_adds_up(visitor: TestClient, today: date) -> None:  # noqa: F811
    page = visitor.get("/api/overview").json()
    assert page["today"] == today.isoformat()
    assert len(page["days"]) == 7
    assert page["days"][-1]["day"] == today.isoformat()
    calls = history(visitor)["calls"]
    talked = [call["seconds"] for call in calls if call["seconds"] is not None]
    assert sum(day["answered"] for day in page["days"]) == len(talked) == 8
    assert sum(day["missed"] for day in page["days"]) == 2
    assert page["talk_seconds"] == pytest.approx(sum(talked), abs=len(talked))
    assert sum(outcome["calls"] for outcome in page["outcomes"]) == 8
    assert {person["name"]: person["calls"] for person in page["people"]} == {
        "Priya Nair": 4,
        "Arjun Das": 4,
    }
    assert 0 < page["fields_by_ai"] < page["fields_saved"]


def test_what_we_owe_comes_with_the_most_urgent_first(
    visitor: TestClient,  # noqa: F811
    today: date,
) -> None:
    todos = visitor.get("/api/overview").json()["todos"]
    assert all(todo["customer_name"] for todo in todos)
    days = [todo["due_on"] for todo in todos if todo["due_on"]]
    assert days == sorted(days)
    video = next(todo for todo in todos if "video" in todo["title"])
    assert video["overdue"]
    assert video["due_on"] == str(today - timedelta(days=1))


def test_ticking_something_off_and_taking_it_back(
    visitor: TestClient,  # noqa: F811
) -> None:
    def open_ones() -> list[str]:
        return [todo["title"] for todo in visitor.get("/api/overview").json()["todos"]]

    before = visitor.get("/api/overview").json()["todos"]
    promise = next(todo for todo in before if todo["contact_id"])
    request = next(todo for todo in before if todo["reference"])
    for todo, address in (
        (promise, f"/api/promises/{promise['contact_id']}/done"),
        (request, f"/api/requests/{request['reference']}/done"),
    ):
        assert visitor.post(address, json={"done": True}).status_code == 200
        assert todo["title"] not in open_ones()
        assert visitor.post(address, json={"done": False}).status_code == 200
        assert todo["title"] in open_ones()
    assert visitor.post("/api/promises/99999999/done", json={"done": True}).status_code == 404
    assert visitor.post("/api/requests/RQ1/done", json={"done": True}).status_code == 404


def test_a_kept_promise_is_no_reason_to_call(visitor: TestClient) -> None:  # noqa: F811
    todos = visitor.get("/api/overview").json()["todos"]
    promise = next(todo for todo in todos if todo["contact_id"])
    page = f"/api/customers/{promise['customer_id']}"

    def reasons() -> list[str]:
        return [reason["detail"] for reason in visitor.get(page).json()["likely_reasons"]]

    assert promise["title"] in reasons()
    visitor.post(f"/api/promises/{promise['contact_id']}/done", json={"done": True})
    assert promise["title"] not in reasons()


def test_a_support_person_does_not_see_numbers_about_others(client: TestClient) -> None:
    from tests.test_people import colleague

    assert colleague(client).get("/api/overview").json()["people"] == []


# ---------- Customers ----------


@pytest.mark.parametrize(
    ("text", "names"),
    [
        ("sunita", ["Sunita Rao"]),
        ("surat", ["Anil Mehta", "Rekha Mehta"]),
        ("ha 1001", ["Sunita Rao"]),
        ("9000000001", ["Sunita Rao"]),
        ("90", []),  # two digits are in half of all numbers
        ("%", []),
        ("_", []),
    ],
)
def test_finding_a_customer(client: TestClient, text: str, names: list[str]) -> None:
    found = client.get("/api/customers", params={"search": text}).json()
    assert [customer["name"] for customer in found] == names


def test_a_customers_page(visitor: TestClient) -> None:  # noqa: F811
    found = visitor.get("/api/customers", params={"search": "pillai"}).json()[0]
    page = visitor.get(f"/api/customers/{found['id']}").json()
    assert page["customer"]["orders"][0]["number"] == "HA1101"
    assert [call["customer_name"] for call in page["calls"]] == ["Meena Pillai"]
    # The address and the full email stay hidden, here as well.
    assert "Example Street" not in str(page)
    assert "meena@example.com" not in str(page)
