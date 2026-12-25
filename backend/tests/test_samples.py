"""The sample companies are only data. These tests find what somebody forgot or mistyped in it."""

from datetime import date

import pytest

from call_copilot.calls import phone
from call_copilot.calls.tables import Speaker
from call_copilot.directory import Customer, Order, OrderItem
from call_copilot.forms.checks import tidy
from call_copilot.sandbox.companies import COMPANIES
from call_copilot.sandbox.recordings import recording, seconds
from call_copilot.sandbox.samples import DemoPerson, SampleCompany

TODAY = date(2026, 12, 23)

every_company = pytest.mark.parametrize("company", COMPANIES.values(), ids=COMPANIES.keys())


def as_customer(person: DemoPerson) -> Customer:
    row = person.customer
    orders = [
        Order(
            number=order.number,
            status=order.status,
            started_on=order.started_on,
            facts=order.facts,
            items=[
                OrderItem(
                    title=item.title,
                    quantity=item.quantity,
                    price_paise=item.price_paise,
                    facts=item.facts,
                )
                for item in order.items
            ],
        )
        for order in row.orders
    ]
    return Customer(
        id=1,
        name=row.name,
        city=row.city,
        languages=row.languages,
        email_hint=None,
        customer_since=row.customer_since,
        orders=orders,
        requests=[],
        contacts=[],
    )


@every_company
def test_every_caller_is_complete(company: SampleCompany) -> None:
    callers = {phone.standard(caller.phone, "IN") for caller in company.callers}
    assert callers == set(company.calls) == set(company.roles) == set(company.voices)
    for conversation in company.calls.values():
        assert {line.speaker for line in conversation} == set(Speaker)
        assert all(line.text for line in conversation)


@every_company
def test_every_line_has_a_recording(company: SampleCompany) -> None:
    """After changing a line, run `python -m call_copilot record`."""
    for caller, conversation in company.calls.items():
        for line in conversation:
            sound = recording(caller, line, company.voices[caller])
            assert sound is not None, line.text
            assert 0.3 < seconds(sound) < 12, line.text


@every_company
def test_what_customers_have_fits_the_profile(company: SampleCompany) -> None:
    things = company.profile.things
    of_order = {fact.name for fact in things.facts if not fact.of_item}
    of_item = {fact.name for fact in things.facts if fact.of_item}
    numbers = []
    for person in company.people(TODAY):
        for order in person.customer.orders:
            numbers.append(order.number)
            assert things.state(order.status), order.number
            assert set(order.facts) <= of_order
            assert all(set(item.facts) <= of_item for item in order.items)
        for request in person.requests:
            assert company.profile.form(request.kind or ""), request.reference
        for contact in person.contacts:
            assert contact.outcome is None or company.profile.outcome(contact.outcome)
    assert len(set(numbers)) == len(numbers)


@every_company
def test_past_calls_were_filled_in_correctly(company: SampleCompany) -> None:
    people = {person.customer.phone: as_customer(person) for person in company.people(TODAY)}
    for past in company.past_calls:
        name = past.said[0].text if past.said else past.phone
        if past.outcome:
            assert company.profile.outcome(past.outcome[0]), name
        if past.form is None:
            continue
        form = company.profile.form(past.form)
        assert form is not None, name
        for field, (value, quote) in past.values.items():
            its = form.field(field)
            assert its is not None, (name, field)
            if its.type not in ("date", "time"):
                assert tidy(its, value, people.get(past.phone or ""), TODAY) == value
            assert quote is None or any(quote in line.text for line in past.said), quote


@every_company
def test_a_name_means_the_same_in_every_form(company: SampleCompany) -> None:
    meanings: dict[str, str] = {}
    for form in company.profile.forms:
        for field in form.fields:
            assert meanings.setdefault(field.name, field.meaning) == field.meaning
