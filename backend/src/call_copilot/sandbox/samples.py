"""What a sample company consists of. The companies themselves are in companies/.

A sample company is only data: who its customers are, how it works, and what people say when they
call. Adding one means adding such data. No other code has to know about it.
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, time
from typing import NamedTuple

from pydantic import BaseModel

from call_copilot.calls.tables import Speaker
from call_copilot.company.profile import Profile
from call_copilot.sandbox.tables import ContactRow, CustomerRow, RequestRow


class SampleCaller(BaseModel):
    """One button on the simulated phone."""

    name: str
    situation: str
    phone: str | None  # None when the caller hides their number


class ScriptLine(NamedTuple):
    speaker: Speaker
    text: str


def script(written: str) -> list[ScriptLine]:
    """Turns a conversation written as "Customer: Hello?" into a list of lines."""
    lines = []
    for line in written.strip().splitlines():
        speaker, _, text = line.partition(":")
        # Speaker(...) stops the backend with an error when a name is misspelled.
        lines.append(ScriptLine(Speaker(speaker.strip().lower()), text.strip()))
    return lines


class Actor(NamedTuple):
    voice: str  # one of Gemini's ready-made voices
    manner: str


@dataclass
class DemoPerson:
    """One made-up customer, and what the help desk knows about them."""

    customer: CustomerRow
    requests: list[RequestRow] = field(default_factory=list)
    contacts: list[ContactRow] = field(default_factory=list)
    # Only there to make the lists look like a real company's. They never ring, and they stay out of
    # a Shopify store, which accepts just five orders a minute.
    extra: bool = False


Values = dict[str, tuple[str, str | None]]  # field, to the value and the words that support it


@dataclass
class PastCall:
    phone: str | None
    colleague: str
    days_ago: int
    at: time
    said: list[ScriptLine] = field(default_factory=list)  # empty: nobody answered in time
    form: str | None = None
    reference: str | None = None
    values: Values = field(default_factory=dict)
    summary: str = ""
    outcome: tuple[str, str] | None = None
    promise: tuple[str, str] | None = None
    promise_in: int | None = None  # days from the day of the call
    kept: bool = False
    # False when the call is already among the customer's earlier contacts.
    log: bool = True


@dataclass(frozen=True)
class SampleCompany:
    """In the four dictionaries, the key is the caller's number in standard form, or None for the
    caller who hides it."""

    key: str
    profile: Profile
    callers: list[SampleCaller]
    calls: dict[str | None, list[ScriptLine]]  # what they say on the simulated phone
    voices: dict[str | None, Actor]
    roles: dict[str | None, str]  # who Gemini plays when you answer the phone yourself
    people: Callable[[date], list[DemoPerson]]  # its customers, with days counted from today
    past_calls: list[PastCall]  # the week before a visitor arrives
