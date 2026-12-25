"""Everything that makes one company different from another, in one description.

Why: a shop has orders and an internet provider has connections. A shop takes things back, and an
internet provider restarts a line. If those words were in the code, each new company would need a
programmer. Here they are data. The admin changes them on the settings page, and the next question
to the AI, the next form and the next check already use them.

How: a `Profile` is checked as a whole when it is saved (see the validators), so the rest of the
code never has to wonder whether a rule names a fact that doesn't exist. To see a complete one, open
sandbox/companies/appliances/profile.py.
"""

from collections.abc import Iterable, Sequence
from enum import StrEnum
from typing import Annotated, Self

from pydantic import StringConstraints, model_validator

from call_copilot.company.rules import IN_A_SENTENCE, STARTED, STATUS, Condition
from call_copilot.directory import Effect
from call_copilot.forms.definitions import (
    Field,
    Form,
    Label,
    Name,
    Option,
    Part,
    Sentence,
    Value,
)

# ---------- What customers have ----------


class FactType(StrEnum):
    DATE = "date"
    TEXT = "text"


class Fact(Part):
    """One more thing we know about an order, or about each item of it."""

    name: Name
    label: Label
    type: FactType = FactType.DATE
    of_item: bool = False
    show: bool = True  # among the details on the screen


class State(Part):
    """What can be the matter with an order."""

    value: Name
    label: Label
    line: Sentence  # what the screen says, such as "Shipped, promised by {promised_on}"


class Things(Part):
    """What the company's customers have from it. The code calls them orders and items."""

    one: Label  # "order"
    many: Label  # "orders"
    item: Label  # "product"
    started: Label  # "Ordered", in front of the day it began
    price_note: str = ""  # " a month", behind the price
    example: Label  # a number, to show people what one looks like
    states: tuple[State, ...]
    facts: tuple[Fact, ...]

    def state(self, value: str) -> State | None:
        return next((state for state in self.states if state.value == value), None)

    @property
    def labels(self) -> dict[str, str]:
        return {state.value: state.label for state in self.states}


# ---------- Why somebody may be calling ----------


class Urgency(StrEnum):
    """Listed from most to least urgent. calls/reasons.py relies on this order."""

    PROBLEM = "problem"  # we are late, or the customer had to ask again
    OPEN = "open"  # something is being worked on
    INFO = "info"  # good to know


class ReasonRule(Part):
    """If all conditions are true, this is a likely reason for the call."""

    urgency: Urgency
    when: tuple[Condition, ...]
    title: Sentence
    detail: Sentence


# ---------- How a call can end ----------


class Ending(StrEnum):
    """What an outcome means for us. A company words its own outcomes, but each is one of these."""

    DONE = "done"  # nobody has to do anything any more
    OURS = "ours"  # we still have to do something
    THEIRS = "theirs"  # the next step is the customer's
    OPEN = "open"  # not solved, and nobody will do anything about it for now


class Outcome(Part):
    value: Name
    label: Label
    meaning: Sentence  # tells the AI when to choose it
    ending: Ending


# ---------- What the company allows, and what one click can do ----------

PolicyText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]


class Policy(Part):
    """A rule of the company, shown word for word. See policies/view.py for who decides what."""

    name: Name
    title: Label
    use_when: Sentence  # tells the AI when the support person needs it
    text: PolicyText
    # If there are conditions, our code checks them for what the customer has, and says which of
    # the two it is.
    holds_if: tuple[Condition, ...] = ()
    yes: Label = "Allowed"
    no: Label = "Not allowed"


class FactChange(Part):
    """What is known afterwards: a text, or a day counted from today. Neither: it is forgotten."""

    fact: Name  # or "status"
    value: Value | None = None
    days: int | None = None


class Action(Part):
    """Something the support person can do with one click, and a second one to confirm."""

    name: Name
    label: Label
    allowed_if: tuple[Condition, ...]
    warning: Sentence  # shown before the second click
    done: Sentence  # shown afterwards, and told to the AI that writes the summary
    effect: Effect
    changes: tuple[FactChange, ...] = ()


# ---------- All of it together ----------

# How much text the AI may get to read about the forms, in letters. It reads all of it for every
# question, so a very long text would make each answer slower and use up the AI account.
LONGEST_FOR_AI = 15_000

Note = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=600)]


class Profile(Part):
    name: Label
    about: Sentence  # for the AI: "a company that sells home appliances"
    things: Things
    reasons: tuple[ReasonRule, ...] = ()
    forms: tuple[Form, ...]
    outcomes: tuple[Outcome, ...]
    ai_notes: tuple[Note, ...] = ()  # anything else the AI has to know to fill in the forms
    policies: tuple[Policy, ...] = ()
    actions: tuple[Action, ...] = ()

    def form(self, kind: str) -> Form | None:
        return next((form for form in self.forms if form.kind == kind), None)

    def policy(self, name: str) -> Policy | None:
        return next((policy for policy in self.policies if policy.name == name), None)

    def action(self, name: str) -> Action | None:
        return next((action for action in self.actions if action.name == name), None)

    def outcome(self, value: str | None) -> Outcome | None:
        return next((outcome for outcome in self.outcomes if outcome.value == value), None)

    def outcome_that_means(self, ending: Ending) -> Outcome | None:
        return next((outcome for outcome in self.outcomes if outcome.ending is ending), None)

    @property
    def outcome_options(self) -> tuple[Option, ...]:
        return tuple(Option(value=o.value, label=o.label) for o in self.outcomes)

    # ---------- Checks ----------

    @model_validator(mode="after")
    def _fits_together(self) -> Self:
        if not 1 <= len(self.forms) <= 10:
            raise ValueError("A company needs between 1 and 10 forms.")
        if not 2 <= len(self.outcomes) <= 10:
            raise ValueError("A company needs between 2 and 10 outcomes.")
        if len(self.ai_notes) > 10:
            raise ValueError("The AI can get at most 10 extra notes.")
        if len(self.policies) > 20 or len(self.actions) > 10:
            raise ValueError("A company can have at most 20 policies and 10 actions.")
        _no_twins("policy", [policy.name for policy in self.policies])
        _no_twins("action", [action.name for action in self.actions])
        _no_twins("form", [form.kind for form in self.forms])
        _no_twins("form", [form.label.casefold() for form in self.forms])
        _no_twins("outcome", [outcome.value for outcome in self.outcomes])
        # The summary relies on both: "not solved while we still have to do something".
        for ending, words in ((Ending.DONE, "solved"), (Ending.OURS, "we follow up")):
            if self.outcome_that_means(ending) is None:
                raise ValueError(f"One of the outcomes has to mean “{words}”.")
        if sum(form.fallback for form in self.forms) > 1:
            raise ValueError("Only one form can be the one for when nothing else fits.")
        self._check_shared_fields()
        if self._letters_for_ai() > LONGEST_FOR_AI:
            raise ValueError("All descriptions together are too long for the AI. Shorten some.")
        self._check_rules()
        return self

    def _letters_for_ai(self) -> int:
        fields = [field for form in self.forms for field in form.fields]
        texts = [
            *self.ai_notes,
            *(form.use_when for form in self.forms),
            *(field.meaning for field in fields),
            *(option.value + option.label for field in fields for option in field.options),
            *(outcome.meaning for outcome in self.outcomes),
            *(policy.use_when for policy in self.policies),
        ]
        return sum(len(text) for text in texts)

    def _check_shared_fields(self) -> None:
        """When a call turns into another form, fields with the same name keep their value."""
        first: dict[str, Field] = {}
        for form in self.forms:
            for field in form.fields:
                same = first.setdefault(field.name, field)
                if (same.type, same.options) != (field.type, field.options):
                    raise ValueError(
                        f"Two forms use “{field.name}” in different ways. Give one another name."
                    )

    def _check_rules(self) -> None:
        for state in self.things.states:
            self._check_text(state.line)
        for rule in self.reasons:
            self._check_conditions(rule.when)
            self._check_text(rule.title)
            self._check_text(rule.detail)
        for form in self.forms:
            for fact in form.show_facts:
                self._check_fact(fact)
        for policy in self.policies:
            self._check_conditions(policy.holds_if)
        for action in self.actions:
            self._check_action(action)

    def _check_action(self, action: Action) -> None:
        self._check_conditions(action.allowed_if)
        self._check_text(action.warning)
        self._check_text(action.done)
        # An action is about the whole order. What we know about one item of it doesn't count.
        of_items = {fact.name for fact in self.things.facts if fact.of_item}
        used = {condition.fact for condition in action.allowed_if}
        used |= {change.fact for change in action.changes}
        if wrong := used & of_items:
            raise ValueError(
                f"“{action.label}” can't use “{min(wrong)}”, because that belongs to one item."
            )
        # Without this, deleting a line on the settings page could make every order cancellable.
        if not any(condition.fact == STATUS for condition in action.allowed_if):
            raise ValueError(f"“{action.label}” needs a condition about the status.")
        if any("{item}" in text for text in (action.warning, action.done)):
            raise ValueError(f"“{action.label}” is about the whole order, so write {{items}}.")
        for change in action.changes:
            self._check_fact(change.fact)
            if change.fact == STATUS and self.things.state(change.value or "") is None:
                raise ValueError(f"{self.things.many.capitalize()} are never “{change.value}”.")

    @property
    def _fact_names(self) -> set[str]:
        return {STATUS, STARTED, *(fact.name for fact in self.things.facts)}

    def _check_fact(self, name: str) -> None:
        if name not in self._fact_names:
            raise ValueError(f"Nothing is known as “{name}” about {self.things.many}.")

    def _check_conditions(self, conditions: Iterable[Condition]) -> None:
        for condition in conditions:
            self._check_fact(condition.fact)
            if condition.fact == STATUS:
                for value in condition.values:
                    if self.things.state(value) is None:
                        raise ValueError(f"{self.things.many.capitalize()} are never “{value}”.")

    def _check_text(self, text: str) -> None:
        for blank in IN_A_SENTENCE.finditer(text):
            if blank["name"] not in ("number", "items", "item"):
                self._check_fact(blank["name"])


def _no_twins(what: str, names: Sequence[str]) -> None:
    for name in names:
        if names.count(name) > 1:
            many = {"policy": "policies"}.get(what, f"{what}s")
            raise ValueError(f"Two {many} are called “{name}”.")
