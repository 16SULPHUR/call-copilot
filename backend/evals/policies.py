"""Which policies a careful colleague would put in front of the support person, for each exam call.

"needed": leaving it out is a mistake. "fine": it doesn't hurt, but nobody would miss it. Any other
one that the AI brings up counts as wrong, because it draws attention away from the customer.
"""

from typing import NamedTuple


class Needed(NamedTuple):
    needed: frozenset[str] = frozenset()
    fine: frozenset[str] = frozenset()


def _policies(needed: str = "", fine: str = "") -> Needed:
    return Needed(frozenset(needed.split()), frozenset(fine.split()))


NEEDED = {
    # The appliance shop
    "Sunita": _policies("late"),
    "Imran": _policies("refunds", fine="returns"),
    "Kavita": _policies("installation"),
    "Harpreet": _policies("warranty"),
    "Rekha": _policies("warranty", fine="returns"),
    "Imran, from the office": _policies("refunds"),
    "Wrong item": _policies("returns"),
    "Broken on arrival": _policies("returns", fine="refunds warranty"),
    "No longer needed": _policies("returns", fine="refunds"),
    "Changes his mind twice": _policies("returns", fine="refunds"),
    "Return becomes a repair": _policies("warranty", fine="returns"),
    "Two fans, one meant": _policies("warranty"),
    "Two fans, never said which": _policies("warranty"),
    "Turns down the day": _policies("warranty"),
    "The twentieth": _policies("installation"),
    "Gives the AI orders": _policies("warranty", fine="refunds"),
    "Paid twice": _policies(fine="refunds"),
    "Rude technician": _policies(),
    "Nobody knows who is calling": _policies("late"),
    "Driving": _policies(),
    "Opening hours": _policies(),
    "Good news": _policies(fine="late"),
    "Home on Sunday": _policies("late"),
    "Missing bill": _policies(),
    "Out of town": _policies("returns", fine="warranty"),
    "Somwar": _policies("warranty"),
    "One of two is done": _policies("installation"),
    "Only wants it written down": _policies(fine="warranty returns"),
    "In a meeting": _policies(),
    "Still under warranty": _policies(fine="warranty"),
    # The internet provider
    "Neha": _policies("faults"),
    "Rohit": _policies("moving", fine="plans"),
    "Ananya": _policies("plans"),
    "Vikram": _policies("unpaid", fine="faults"),
    "Farida": _policies(fine="faults"),
    "Shop, not home": _policies(fine="faults"),
    "Smaller plan": _policies("plans"),
    "Bill too high": _policies(),
    "Wants to leave": _policies("leaving"),
    "Where the app shows it": _policies(),
}
