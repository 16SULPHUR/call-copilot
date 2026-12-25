"""Shows a policy next to the call, together with whether it holds for this customer.

Who does what: the company writes the text. The AI only points at the policy that matters now, and
has to quote the customer's words for it. Whether ten days have passed is worked out by our own
code, and the text is shown as it was written. So the AI can't invent a rule, bend one, or promise
something that the company never wrote down.
"""

from collections.abc import Iterable, Sequence
from datetime import date

from pydantic import BaseModel

from call_copilot.calls.tables import LineRow, Speaker
from call_copilot.company.profile import Policy, Profile
from call_copilot.company.rules import Facts
from call_copilot.directory import Customer
from call_copilot.forms.checks import Mention, find_quote
from call_copilot.forms.definitions import FieldType, items
from call_copilot.forms.tables import DraftRow
from call_copilot.policies.tables import PolicyRow

MOST_CHECKS = 5


class Check(BaseModel):
    """What the policy says about one thing the customer has."""

    title: str
    number: str
    holds: bool
    because: str  # the state it is in, such as "Delivered 3 Jan 2026"


class PolicyNote(BaseModel):
    """The text itself isn't in here. The screen already has it, as part of the company."""

    name: str
    quote: str | None  # None: the AI didn't point at it, but a person can still look it up
    line: int | None
    checks: list[Check]


def chosen_item(profile: Profile, draft: DraftRow | None) -> str | None:
    """What the form is about, if it says so."""
    form = profile.form(draft.kind) if draft else None
    for field in form.fields if form else ():
        filled = draft.fields.get(field.name) if draft else None
        if field.type is FieldType.ITEM and filled:
            return filled.value
    return None


def describe_policies(
    profile: Profile,
    pointed_at: Iterable[PolicyRow],
    customer: Customer | None,
    about: str | None,
    today: date,
) -> list[PolicyNote]:
    """All policies of the company. `about` is what the form is about, see `chosen_item`."""
    rows = {row.name: row for row in pointed_at}
    return [
        PolicyNote(
            name=policy.name,
            quote=row.quote if (row := rows.get(policy.name)) else None,
            line=row.line if row else None,
            checks=_checks(policy, profile, customer, about, today),
        )
        for policy in profile.policies
    ]


def _checks(
    policy: Policy,
    profile: Profile,
    customer: Customer | None,
    about: str | None,
    today: date,
) -> list[Check]:
    if not policy.holds_if:
        return []
    everything = items(customer)
    if about in everything:
        everything = {about: everything[about]}
    checks = []
    for order, item in list(everything.values())[:MOST_CHECKS]:
        known = Facts(order, item, today, profile.things.labels)
        state = profile.things.state(order.status)
        checks.append(
            Check(
                title=item.title,
                number=order.number,
                holds=known.fit(policy.holds_if),
                because=known.write(state.line) if state else order.status,
            )
        )
    return checks


def believable(
    mentions: Iterable[Mention], profile: Profile, lines: Sequence[LineRow]
) -> dict[str, tuple[str, int]]:
    """The policies the AI pointed at, with the quote and its line. Only what the customer really
    said counts: a policy that nobody asked about would just be in the way."""
    found = {}
    for mention in mentions:
        line = find_quote(mention.quote, lines, Speaker.CUSTOMER)
        if line and profile.policy(mention.policy):
            found[mention.policy] = (mention.quote.strip(), line.number)
    return found
