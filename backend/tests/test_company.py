"""The settings page: changing how the company works, and that the next call already uses it."""

import asyncio
from typing import Any

import pytest
from fastapi.testclient import TestClient

from call_copilot.company.profile import Profile
from call_copilot.sandbox.companies.appliances.profile import PROFILE
from tests.conftest import skip_summaries
from tests.test_calls import ring
from tests.test_people import browser, colleague

SUNITA = "+919000000001"


def page(client: TestClient) -> Any:
    return client.get("/api/company").json()


def save(client: TestClient, profile: Any, version: int) -> Any:
    return client.post("/api/company", json={"profile": profile, "version": version})


@pytest.fixture(autouse=True)
def standard_again(client: TestClient) -> Any:
    yield
    client.post("/api/company/reset", json={"version": page(client)["version"]})


def test_starts_with_the_standard_profile(client: TestClient) -> None:
    company = page(client)
    assert Profile.model_validate(company["profile"]) == PROFILE
    assert (company["own"], company["may_change"]) == (False, True)
    assert client.get("/api/company/ticket-fields").json() == []


def test_a_new_field_works_on_the_next_call(client: TestClient) -> None:
    company = page(client)
    visit = company["profile"]["forms"][1]
    floor = {
        "name": "floor",
        "label": "Floor",
        "type": "choice",
        "meaning": "Which floor the customer lives on",
        "options": [{"value": "ground", "label": "Ground floor"}, {"value": "up", "label": "Up"}],
    }
    visit["fields"].append(floor)
    visit["subject"] = "{work} visit, {floor}"
    saved = save(client, company["profile"], company["version"])
    assert saved.status_code == 200
    assert (saved.json()["own"], saved.json()["version"]) == (True, company["version"] + 1)

    call = ring(client, SUNITA)
    form = f"/api/calls/{call['id']}/form"
    client.post(f"/api/calls/{call['id']}/answer")
    draft = client.post(form, json={"kind": "repair"}).json()["draft"]
    assert draft["fields"][-1]["label"] == "Floor"
    values = {"product": "HA1001 Mixer grinder 750 W", "work": "repair", "floor": "ground"}
    done = client.post(f"{form}/approve", json={"kind": "repair", "values": values}).json()
    assert done["customer"]["requests"][0]["subject"] == "Repair visit, Ground floor"
    assert "Floor: Ground floor" in done["customer"]["requests"][0]["notes"]

    # The admin removes the whole form again. What was approved with it stays readable.
    company = page(client)
    del company["profile"]["forms"][1]
    assert save(client, company["profile"], company["version"]).status_code == 200
    client.post(f"/api/calls/{call['id']}/end")
    asyncio.run(skip_summaries())
    old = client.get(f"/api/history/{call['id']}").json()["call"]["draft"]
    assert old["label"] == "Repair"
    assert {field["label"]: field["value"] for field in old["fields"]}["Floor"] == "ground"


def test_a_form_that_was_removed_while_it_was_open(client: TestClient) -> None:
    call = ring(client, SUNITA)
    form = f"/api/calls/{call['id']}/form"
    client.post(f"/api/calls/{call['id']}/answer")
    client.post(form, json={"kind": "repair"})
    company = page(client)
    del company["profile"]["forms"][1]
    save(client, company["profile"], company["version"])
    refused = client.post(f"{form}/field", json={"name": "notes", "value": "Hello"})
    assert refused.status_code == 409
    assert "removed from the settings" in refused.json()["detail"]
    assert client.post(form, json={"kind": "complaint"}).json()["draft"]["label"] == "Complaint"
    client.post(f"{form}/discard")
    client.post(f"/api/calls/{call['id']}/end")


def test_two_admins_at_the_same_time(client: TestClient) -> None:
    company = page(client)
    assert save(client, company["profile"], company["version"]).status_code == 200
    late = save(client, company["profile"], company["version"])
    assert late.status_code == 409
    assert "Somebody else" in late.json()["detail"]


def test_back_to_the_standard(client: TestClient) -> None:
    company = page(client)
    company["profile"]["name"] = "Another name"
    version = save(client, company["profile"], company["version"]).json()["version"]
    assert page(client)["profile"]["name"] == "Another name"
    assert client.post("/api/company/reset", json={"version": version}).json()["own"] is False
    assert page(client)["profile"]["name"] == PROFILE.name


def _two_the_same(profile: Any) -> None:
    profile["forms"].append(profile["forms"][0])


def _unknown_blank(profile: Any) -> None:
    profile["forms"][0]["subject"] = "{nothing}"


def _no_choices(profile: Any) -> None:
    profile["forms"][0]["fields"][1]["options"] = []


def _never_solved(profile: Any) -> None:
    del profile["outcomes"][0]


def _a_novel(profile: Any) -> None:
    profile["forms"][0]["use_when"] = "x" * 401


def _unknown_fact(profile: Any) -> None:
    profile["reasons"][0]["when"][1]["fact"] = "moon"


def _too_much_for_the_ai(profile: Any) -> None:
    text = {"type": "text", "meaning": "x" * 400, "label": "Text"}
    for form in profile["forms"]:
        form["fields"] += [{**text, "name": f"{form['kind']}_{n}"} for n in range(9)]
        form["fields"] = form["fields"][:15]


@pytest.mark.parametrize(
    ("break_it", "explanation"),
    [
        (_two_the_same, "Two forms are called “return”."),
        (_unknown_blank, "The title of “Return” uses {nothing}, which isn't a field."),
        (_no_choices, "“Reason” needs at least one answer to choose from."),
        (_never_solved, "One of the outcomes has to mean “solved”."),
        (_a_novel, "Forms → use when: String should have at most 400 characters."),
        (_unknown_fact, "Nothing is known as “moon” about orders."),
        (_too_much_for_the_ai, "All descriptions together are too long for the AI."),
    ],
)
def test_mistakes_are_explained(client: TestClient, break_it: Any, explanation: str) -> None:
    company = page(client)
    break_it(company["profile"])
    refused = save(client, company["profile"], company["version"])
    assert refused.status_code == 422
    assert explanation in refused.json()["detail"]
    assert page(client)["version"] == company["version"]


def test_who_may_change_it(client: TestClient) -> None:
    ravi = colleague(client)
    company = page(ravi)
    assert company["may_change"] is False
    assert save(ravi, company["profile"], company["version"]).status_code == 403
    assert ravi.post("/api/company/reset", json={"version": 0}).status_code == 403
    assert ravi.get("/api/company/ticket-fields").status_code == 403


def test_a_visitor_changes_only_their_own_company(client: TestClient) -> None:
    visitor = browser(client)
    visitor.post("/api/session/demo", json={"company": "appliances"})
    company = page(visitor)
    company["profile"]["name"] = "Mine"
    assert save(visitor, company["profile"], company["version"]).status_code == 200
    assert page(visitor)["profile"]["name"] == "Mine"
    assert page(client)["profile"]["name"] == PROFILE.name
