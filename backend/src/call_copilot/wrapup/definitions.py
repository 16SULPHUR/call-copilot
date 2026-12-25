"""The fields of a call summary. Every company has the same ones, but its own list of outcomes."""

from call_copilot.calls.tables import Speaker
from call_copilot.company.profile import Profile
from call_copilot.forms.definitions import Field, FieldType


def fields_of(profile: Profile) -> tuple[Field, ...]:
    return (
        Field(
            name="summary",
            label="Summary",
            type=FieldType.TEXT,
            meaning="Why the customer called and what came of it, for a colleague who has to "
            "go on from here. One to three short sentences, together at most 50 words",
            required=True,
            # It covers the whole call, so there is no single sentence to point to.
            needs_quote=False,
        ),
        Field(
            name="outcome",
            label="Outcome",
            type=FieldType.CHOICE,
            meaning="How the call ended",
            required=True,
            options=profile.outcome_options,
        ),
        Field(
            name="promise",
            label="What we promised",
            type=FieldType.TEXT,
            meaning="What the support person said we will do after the call. One short "
            'sentence that starts with a verb, such as "Call back with a delivery date"',
            # The customer saying "you'll send it tomorrow, right?" is not a promise.
            said_by=Speaker.SUPPORT,
        ),
        Field(
            name="promise_on",
            label="By when",
            type=FieldType.DATE,
            meaning="The day we promised it for. With several days, the first",
        ),
    )
