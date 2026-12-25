"""The fields of a call summary. Written as data, for the same reason as the forms."""

from call_copilot.calls.tables import Speaker
from call_copilot.directory import Outcome
from call_copilot.forms.definitions import Field, FieldType, options

FIELDS: tuple[Field, ...] = (
    Field(
        "summary",
        "Summary",
        FieldType.TEXT,
        "Why the customer called and what came of it, for a colleague who has to go on from here. "
        "One to three short sentences, together at most 50 words",
        required=True,
        # It covers the whole call, so there is no single sentence to point to.
        needs_quote=False,
    ),
    Field(
        "outcome",
        "Outcome",
        FieldType.CHOICE,
        "How the call ended",
        required=True,
        options=options(
            **{
                Outcome.SOLVED: "Solved",
                Outcome.FOLLOW_UP: "We follow up",
                Outcome.CUSTOMER: "Customer gets back to us",
                Outcome.UNSOLVED: "Not solved",
            }
        ),
    ),
    Field(
        "promise",
        "What we promised",
        FieldType.TEXT,
        "What the support person said we will do after the call. One short sentence that starts "
        'with a verb, such as "Call back with a delivery date"',
        # The customer saying "you'll send it tomorrow, right?" is not a promise.
        said_by=Speaker.SUPPORT,
    ),
    Field(
        "promise_on",
        "By when",
        FieldType.DATE,
        "The day we promised it for. With several days, the first",
    ),
)
