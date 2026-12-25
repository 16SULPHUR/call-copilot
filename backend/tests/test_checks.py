"""The checks between the AI's answer and the form. No AI and no database needed."""

from datetime import UTC, date, datetime, timedelta
from uuid import uuid4

import pytest

from call_copilot.calls.tables import LineRow, Speaker
from call_copilot.directory import Customer, Order, OrderItem, OrderStatus, RequestKind
from call_copilot.errors import BadValueError
from call_copilot.forms.checks import Change, check_changes, find_quote, tidy, with_dates
from call_copilot.forms.days import names_day
from call_copilot.forms.definitions import FORMS
from call_copilot.forms.drafts import describe
from call_copilot.forms.tables import DraftFieldRow, DraftRow, DraftStatus, Source

TODAY = date(2026, 12, 23)
REPAIR = FORMS[RequestKind.REPAIR]

CUSTOMER = Customer(
    id=1,
    name="Asha",
    city="Kochi",
    languages="Hindi",
    email_hint=None,
    customer_since=TODAY,
    orders=[
        Order(
            number="HA1",
            bought_through="Website",
            status=OrderStatus.DELIVERED,
            placed_on=TODAY,
            promised_on=TODAY,
            delivered_on=TODAY,
            items=[OrderItem(title="Fan", quantity=1, price_paise=100, warranty_until=None)],
        )
    ],
    requests=[],
    contacts=[],
)


def lines(*texts: str) -> list[LineRow]:
    now = datetime.now(UTC)
    return [
        LineRow(number=number, speaker=Speaker.CUSTOMER, text=text, said_at=now)
        for number, text in enumerate(texts, 1)
    ]


@pytest.mark.parametrize(
    ("name", "typed", "stored"),
    [
        ("product", "HA1 Fan", "HA1 Fan"),
        ("product", "HA2 Fan", None),  # not this customer's order
        ("work", "repair", "repair"),
        ("work", "magic", None),
        ("visit_on", "2026-12-23", "2026-12-23"),  # today is still possible
        ("visit_on", "2026-12-22", None),
        ("visit_on", "2027-12-23", None),  # most likely a slip of the keyboard
        ("visit_on", "Saturday", None),
        ("visit_from", "17:00", "17:00"),
        ("visit_from", "17:00:00", "17:00"),
        ("visit_from", "shaam", None),
        ("problem", "  Makes   noise ", "Makes noise"),
        ("problem", "x" * 501, None),
        ("problem", "   ", None),
    ],
)
def test_only_sensible_values_get_in(name: str, typed: str, stored: str | None) -> None:
    field = REPAIR.field(name)
    assert field is not None
    if stored is None:
        with pytest.raises(BadValueError, match=field.label):
            tidy(field, typed, CUSTOMER, TODAY)
    else:
        assert tidy(field, typed, CUSTOMER, TODAY) == stored


@pytest.mark.parametrize(
    ("quote", "found_in"),
    [
        ("Friday kar do", 1),
        ("friday, KAR do!", 1),  # capitals and punctuation don't matter
        ("Friday", 2),  # the last time it was said
        ("riday", None),  # only whole words
        ("Friday kar do. Friday nahi", None),  # stitched together from two lines
        ("Sunday", None),
        ("नहीं आया", 3),  # Hindi letters, as in a live call
        ("नह", None),  # "नहीं" without its vowel signs is not a word
        ("?!", None),
        ("", None),
    ],
)
def test_a_quote_must_really_have_been_said(quote: str, found_in: int | None) -> None:
    line = find_quote(quote, lines("Friday kar do.", "Nahi, Friday nahi, Saturday", "नहीं आया।"))
    assert (line.number if line else None) == found_in


def test_what_the_ai_gets_wrong_is_dropped_and_the_rest_is_kept() -> None:
    usable, dropped = check_changes(
        [
            Change(field="problem", quote="awaaz aati hai", value="Makes noise"),
            Change(field="work", quote="please repair it", value="repair"),  # nobody said that
            Change(field="product", quote="pankha", value="HA9 Fan"),  # no such order
            Change(field="solution", quote="pankha", value="refund"),  # not in this form
            Change(field="visit_on", quote="Saturday nahi", value=None),  # taken back
        ],
        REPAIR.fields,
        CUSTOMER,
        lines("Mera pankha, usme se awaaz aati hai", "Saturday nahi, main batata hoon"),
        TODAY,
    )
    assert [(c.name, c.value, c.line) for c in usable] == [
        ("problem", "Makes noise", 1),
        ("visit_on", None, 2),
    ]
    assert dropped == [
        "work: nobody said that",
        "product: value not allowed",
        "solution: not in this form",
    ]


def test_a_product_without_its_order_number_counts_only_if_there_is_one_like_it() -> None:
    # The real AI did this. The answer was right, and our check threw it away.
    change = Change(field="product", quote="pankha", value="fan")

    usable, _ = check_changes([change], REPAIR.fields, CUSTOMER, lines("pankha"), TODAY)
    assert [found.value for found in usable] == ["HA1 Fan"]

    second = CUSTOMER.orders[0].model_copy(update={"number": "HA2"})
    two_fans = CUSTOMER.model_copy(update={"orders": [*CUSTOMER.orders, second]})
    assert check_changes([change], REPAIR.fields, two_fans, lines("pankha"), TODAY)[0] == []


@pytest.mark.parametrize(
    ("other", "picked_by", "warned"),
    [
        ("Fan 900 mm", Source.AI, True),
        ("Table 900 mm", Source.AI, False),
        ("Fan 900 mm", Source.PERSON, False),  # a person knows what they picked
    ],
)
def test_a_warning_when_the_ai_may_have_picked_the_wrong_size(
    other: str, picked_by: Source, warned: bool
) -> None:
    items = [
        OrderItem(title=title, quantity=1, price_paise=100, warranty_until=None)
        for title in ("Fan 1200 mm", other)
    ]
    order = CUSTOMER.orders[0].model_copy(update={"items": items})
    customer = CUSTOMER.model_copy(update={"orders": [order]})
    product = DraftFieldRow(name="product", value="HA1 Fan 1200 mm", source=picked_by)
    draft = DraftRow(
        id=uuid4(),
        kind=RequestKind.REPAIR,
        chosen_by=Source.AI,
        status=DraftStatus.OPEN,
        fields={"product": product},
    )

    remarks = describe(draft, customer, TODAY).remarks
    assert (f"Check the product: this customer also has {other} (HA1)." in remarks) is warned


def test_no_product_before_we_know_who_is_calling() -> None:
    change = Change(field="product", quote="pankha", value="HA1 Fan")
    assert check_changes([change], REPAIR.fields, None, lines("Mera pankha"), TODAY)[0] == []


def test_every_form_can_be_stored() -> None:
    """The names are limited to 40 letters, and a name means the same thing in every form."""
    meanings: dict[str, str] = {}
    for form in FORMS.values():
        for field in form.fields:
            assert len(field.name) <= 40
            assert meanings.setdefault(field.name, field.meaning) == field.meaning


@pytest.mark.parametrize(
    ("said", "days_ahead", "fits"),
    [
        ("Shaam ko paanch baje ke baad", 1, False),  # only a time
        ("5 baje ke baad", 1, False),
        ("Haan, kal shaam ko", 1, True),
        ("kal", 2, False),
        ("Parson subah", 2, True),
        ("Aaj hi kar lijiye", 0, True),
        ("Saturday chalega", 3, True),  # TODAY is a Wednesday
        ("Saturday chalega", 4, False),
        ("somwar ko bhejiye", 5, True),
        ("कल सुबह दस बजे", 1, True),
        ("शाम को पाँच बजे के बाद", 1, False),
        ("25 ko", 2, True),
        ("25 ko", 3, False),
        ("Bees tareekh ko", 4, True),  # we don't know every number word, so trust it
        ("Do din mein", 2, True),
    ],
)
def test_a_day_has_to_be_named(said: str, days_ahead: int, fits: bool) -> None:
    assert names_day(said, TODAY + timedelta(days=days_ahead), TODAY) is fits


def test_the_line_before_may_name_the_day() -> None:
    def usable(question: str) -> int:
        change = Change(field="visit_on", quote="Do baje ke baad", value="2026-12-24")
        said = lines(question, "Do baje ke baad.")
        return len(check_changes([change], REPAIR.fields, CUSTOMER, said, TODAY)[0])

    assert usable("Kal kis time theek rahega?") == 1
    assert usable("Kis time theek rahega?") == 0


@pytest.mark.parametrize(
    ("written", "stored"),
    [
        ("We call tomorrow afternoon.", "We call on 24 December afternoon."),
        ("Tomorrow we call.", "On 24 December we call."),
        ("Deliver it by tomorrow", "Deliver it by 24 December"),
        ("Broke yesterday, smells today", "Broke on 22 December, smells on 23 December"),
        ("Nothing to change", "Nothing to change"),
    ],
)
def test_texts_name_the_date_instead_of_tomorrow(written: str, stored: str) -> None:
    assert with_dates(written, TODAY) == stored
