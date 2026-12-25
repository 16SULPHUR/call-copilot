"""The small tests that an admin builds rules from. See company/rules.py."""

from datetime import date

import pytest

from call_copilot.company.rules import Condition, Facts, How
from call_copilot.directory import Order, OrderItem, facts

TODAY = date(2026, 6, 15)
ORDER = Order(
    number="N1",
    status="active",
    started_on=date(2026, 6, 5),  # ten days ago
    facts=facts(router_until=date(2026, 6, 18), area="Baner"),
    items=[
        OrderItem(title="Fibre 100", quantity=1, price_paise=100, facts={}),
        OrderItem(title="Router", quantity=1, price_paise=0, facts={"colour": "black"}),
    ],
)
ABOUT = Facts(ORDER, ORDER.items[1], TODAY, {"active": "Working"})


@pytest.mark.parametrize(
    ("fact", "how", "with_what", "fits"),
    [
        ("status", How.IS, ("active", "paused"), True),
        ("status", How.IS_NOT, ("paused",), True),
        ("status", How.IS_NOT, ("active",), False),
        ("colour", How.IS, ("black",), True),  # a fact of the item
        ("nobody_knows", How.IS_NOT, ("x",), True),
        ("nobody_knows", How.KNOWN, None, False),
        ("area", How.KNOWN, None, True),
        ("started_on", How.PASSED, None, True),
        ("started_on", How.AHEAD, None, False),
        ("started_on", How.LAST_DAYS, 10, True),
        ("started_on", How.LAST_DAYS, 9, False),
        ("started_on", How.LONGER_AGO, 9, True),
        ("started_on", How.LONGER_AGO, 10, False),
        ("router_until", How.NEXT_DAYS, 3, True),
        ("router_until", How.NEXT_DAYS, 2, False),
        ("router_until", How.AHEAD, None, True),
        ("router_until", How.LAST_DAYS, 10, False),  # it is still to come
        # An unknown day never counts, in either direction.
        ("nobody_knows", How.PASSED, None, False),
        ("nobody_knows", How.LONGER_AGO, 1, False),
        ("area", How.LAST_DAYS, 5, False),  # not a day at all
    ],
)
def test_one_test(fact: str, how: How, with_what: tuple[str, ...] | int | None, fits: bool) -> None:
    days = with_what if isinstance(with_what, int) else None
    values = with_what if isinstance(with_what, tuple) else ()
    assert ABOUT.fit((Condition(fact=fact, how=how, values=values, days=days),)) is fits


def test_all_tests_have_to_be_true() -> None:
    working = Condition(fact="status", how=How.IS, values=("active",))
    new = Condition(fact="started_on", how=How.LAST_DAYS, days=3)
    assert ABOUT.fit((working,))
    assert not ABOUT.fit((working, new))


def test_blanks_in_a_sentence() -> None:
    assert ABOUT.write("{item} of {number}, {status}") == "Router of N1, Working"
    assert ABOUT.write("{items}") == "Fibre 100, Router"
    assert ABOUT.write("{started_on} {started_on.when} {started_on.days}") == (
        "5 Jun 2026 10 days ago 10 days"
    )
    assert (
        ABOUT.write("until {router_until.when}, {area}, {gone}")
        == "until in 3 days, Baner, unknown"
    )


@pytest.mark.parametrize("how", [How.IS, How.LAST_DAYS])
def test_an_incomplete_test_is_refused(how: How) -> None:
    with pytest.raises(ValueError, match="needs"):
        Condition(fact="status", how=how)
