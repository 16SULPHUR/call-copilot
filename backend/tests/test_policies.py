"""Policies: what the AI may point at, and that our own code decides whether they hold."""

import asyncio
from datetime import date, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient

from call_copilot.calls.service import CallService
from call_copilot.calls.updates import LiveUpdates
from call_copilot.calls.view import Call
from call_copilot.company.profile import Profile
from call_copilot.config import Settings
from call_copilot.directory import Customer, Order, OrderItem
from call_copilot.forms.checks import Mention, Suggestion
from call_copilot.forms.reader import Reading, answer_shape, instructions, understand
from call_copilot.forms.service import FormService
from call_copilot.people.tables import TEAM
from call_copilot.policies.view import MOST_CHECKS, describe_policies
from call_copilot.sandbox.companies.appliances.profile import PROFILE
from call_copilot.sandbox.directory import SandboxDirectory
from call_copilot.wrapup import writer
from tests.conftest import TESTER, open_database, the_company
from tests.test_forms import SUNITA, answered

TODAY = date(2026, 1, 14)


def customer(*orders: Order) -> Customer:
    return Customer(
        id=1,
        name="Meena",
        city=None,
        languages=None,
        email_hint=None,
        customer_since=TODAY,
        orders=list(orders),
        requests=[],
        contacts=[],
    )


def delivered(number: str, days_ago: int, title: str = "Kettle") -> Order:
    day = TODAY - timedelta(days=days_ago)
    item = OrderItem(title=title, quantity=1, price_paise=100, facts={})
    known = {"delivered_on": day.isoformat()}
    return Order(number=number, status="delivered", started_on=day, facts=known, items=[item])


def returns(who: Customer | None, about: str | None = None) -> list[tuple[str, bool]]:
    notes = describe_policies(PROFILE, [], who, about, TODAY)
    policy = next(note for note in notes if note.name == "returns")
    return [(check.number, check.holds) for check in policy.checks]


def test_ten_days_are_ten_days() -> None:
    who = customer(delivered("HA1", 10), delivered("HA2", 11))
    assert returns(who) == [("HA1", True), ("HA2", False)]
    assert returns(who, about="HA2 Kettle") == [("HA2", False)]  # the form says which one
    assert returns(None) == []
    many = customer(*(delivered(f"HA{n}", 1) for n in range(9)))
    assert len(returns(many)) == MOST_CHECKS


def test_a_policy_without_conditions_is_only_a_text() -> None:
    notes = describe_policies(PROFILE, [], customer(delivered("HA1", 1)), None, TODAY)
    assert next(note for note in notes if note.name == "refunds").checks == []


def suggest(settings: Settings, *suggestions: Suggestion) -> Call:
    """A call with Sunita, in which the AI answers with these, one after the other."""

    async def run() -> Call:
        async with open_database() as database:
            company, directory = the_company(database), SandboxDirectory(database, TEAM)
            calls = CallService(TESTER, database, directory, company, LiveUpdates(), settings)
            forms = FormService(database, calls, directory, company, settings)
            call = await calls.answer((await calls.ring(SUNITA)).id)
            for speaker, text in (
                ("support", "Kya aap order cancel karna chahte hain?"),
                ("customer", "Das din ho gaye, abhi tak nahi aaya."),
            ):
                await calls.hear(call.id, speaker, text)  # type: ignore[arg-type]
            for suggestion in suggestions:
                await forms.suggest(call.id, suggestion)
            current = await calls.current()
            assert current is not None
            return current

    return asyncio.run(run())


def pointing(policy: str, quote: str) -> Suggestion:
    return Suggestion(form=None, changes=[], policies=[Mention(policy=policy, quote=quote)])


def shown(call: Call) -> dict[str, tuple[str, int | None]]:
    return {note.name: (note.quote, note.line) for note in call.policies if note.quote}


def test_the_ai_points_at_a_policy(settings: Settings, cookies: Any) -> None:
    call = suggest(
        settings,
        pointing("late", "abhi tak nahi aaya"),
        Suggestion(form=None, changes=[]),  # it doesn't repeat it, and it still stays
        pointing("late", "Das din"),  # nor does it move to other words
    )
    assert shown(call) == {"late": ("abhi tak nahi aaya", 2)}
    assert call.draft is None  # a policy alone opens no form
    late = next(note for note in call.policies if note.name == "late")
    assert [check.number for check in late.checks if check.holds] == []


@pytest.mark.parametrize(
    ("policy", "quote"),
    [
        ("late", "mujhe refund chahiye"),  # nobody said that
        ("cancelling", "order cancel karna"),  # said by us, not by the customer
        ("free_money", "abhi tak nahi aaya"),  # the company has no such policy
        ("late", ""),
    ],
)
def test_what_nobody_asked_for_stays_away(
    settings: Settings, cookies: Any, policy: str, quote: str
) -> None:
    assert shown(suggest(settings, pointing(policy, quote))) == {}


def test_every_policy_can_be_looked_up_without_the_ai(client: TestClient) -> None:
    call = client.post(f"{answered(client, SUNITA)}/end").json()
    assert [note["name"] for note in call["policies"]] == [p.name for p in PROFILE.policies]
    assert {note["quote"] for note in call["policies"]} == {None}


def test_what_the_ai_is_told_and_may_answer() -> None:
    text = instructions(PROFILE)
    assert "- returns: the customer wants to send a product back" in text
    assert "₹" not in text  # only when to show it. The rules themselves aren't the AI's business
    shape = answer_shape(PROFILE)
    assert shape["required"] == ["form", "changes", "policies"]
    answer = '{"form": "none", "changes": [], "policies": [{"quote": "x", "policy": "late"}]}'
    assert understand(answer, PROFILE).policies == [Mention(policy="late", quote="x")]


def test_a_company_without_policies_asks_nothing_about_them() -> None:
    plain: Profile = PROFILE.model_copy(update={"policies": ()})
    assert "polic" not in instructions(plain)
    assert "policies" not in answer_shape(plain)["properties"]


def test_the_summary_knows_what_was_done() -> None:
    before = Reading(TODAY, None, [], None, PROFILE)
    after = Reading(TODAY, None, [], None, PROFILE, ["Order HA1005 is cancelled."])
    assert "Already done" not in writer.question(before)
    assert writer.question(after).endswith("- Order HA1005 is cancelled.")
