"""How Sandbox Home Appliances works. An admin can change most of it on the settings page."""

from call_copilot.company.profile import (
    Action,
    Ending,
    Fact,
    FactChange,
    FactType,
    Outcome,
    Policy,
    Profile,
    ReasonRule,
    State,
    Things,
    Urgency,
)
from call_copilot.company.rules import Condition, How
from call_copilot.directory import Effect
from call_copilot.forms.definitions import Field, FieldType, Form, Option

THINGS = Things(
    one="order",
    many="orders",
    item="product",
    started="Ordered",
    example="HA1002",
    states=(
        State(value="placed", label="Placed", line="Placed, promised by {promised_on}"),
        State(value="shipped", label="Shipped", line="Shipped, promised by {promised_on}"),
        State(value="delivered", label="Delivered", line="Delivered {delivered_on}"),
        State(value="returned", label="Returned", line="Returned"),
        State(value="cancelled", label="Cancelled", line="Cancelled"),
    ),
    facts=(
        Fact(name="bought_through", label="Bought through", type=FactType.TEXT),
        # The state above already says these two.
        Fact(name="promised_on", label="Promised", show=False),
        Fact(name="delivered_on", label="Delivered", show=False),
        Fact(name="warranty_until", label="Warranty until", of_item=True),
    ),
)

ON_ITS_WAY = Condition(fact="status", how=How.IS, values=("placed", "shipped"))
WITH_THE_CUSTOMER = Condition(fact="status", how=How.IS, values=("delivered",))

REASONS = (
    ReasonRule(
        urgency=Urgency.PROBLEM,
        when=(ON_ITS_WAY, Condition(fact="promised_on", how=How.PASSED)),
        title="Delivery is {promised_on.days} late",
        detail="{items} · {number}",
    ),
    ReasonRule(
        urgency=Urgency.INFO,
        when=(WITH_THE_CUSTOMER, Condition(fact="delivered_on", how=How.LAST_DAYS, days=7)),
        title="Delivered {delivered_on.when}",
        detail="{items} · {number}",
    ),
    ReasonRule(
        urgency=Urgency.INFO,
        when=(WITH_THE_CUSTOMER, Condition(fact="warranty_until", how=How.NEXT_DAYS, days=30)),
        title="Warranty ends {warranty_until.when}",
        detail="{item} · {number}",
    ),
)


# ---------- Fields used by several forms ----------


def options(**labels: str) -> tuple[Option, ...]:
    return tuple(Option(value=value, label=label) for value, label in labels.items())


def product(required: bool) -> Field:
    return Field(
        name="product",
        label="Product",
        type=FieldType.ITEM,
        meaning="The product this is about, exactly as written in the list of products",
        required=required,
    )


NOTES = Field(
    name="notes",
    label="Notes",
    type=FieldType.TEXT,
    meaning="Anything else a colleague needs that no other field holds, such as the day for a "
    "pickup or a delivery, in one or two short sentences",
)


def call_back(required: bool) -> tuple[Field, Field]:
    return (
        Field(
            name="call_on",
            label="Call back on",
            type=FieldType.DATE,
            meaning="The day we should phone them",
            required=required,
            due=True,
        ),
        Field(
            name="call_from",
            label="Call back from",
            type=FieldType.TIME,
            meaning="The earliest time to phone them",
        ),
    )


# ---------- The forms ----------

RETURN = Form(
    kind="return",
    label="Return",
    use_when="the customer wants to send a product back, for their money or for a new one",
    subject="{solution} for {product}",
    show_facts=("warranty_until",),
    fields=(
        product(required=True),
        Field(
            name="return_reason",
            label="Reason",
            type=FieldType.CHOICE,
            meaning="Why it goes back",
            required=True,
            options=options(
                defective="Defective",
                damaged="Arrived damaged",
                wrong_item="Wrong item",
                not_as_described="Not as described",
                not_needed="No longer needed",
                other="Other",
            ),
        ),
        Field(
            name="solution",
            label="Customer wants",
            type=FieldType.CHOICE,
            meaning="What the customer wants for it",
            required=True,
            options=options(refund="Refund", replacement="Replacement"),
        ),
        *call_back(required=False),
        NOTES,
    ),
)

VISIT = Form(
    kind="repair",
    label="Technician visit",
    use_when="a technician has to visit, to repair or to install a product, or such a visit has to "
    "move to another day",
    subject="{work} visit for {product}",
    show_facts=("warranty_until",),
    fields=(
        product(required=True),
        Field(
            name="work",
            label="Work",
            type=FieldType.CHOICE,
            meaning="What the technician comes to do",
            required=True,
            options=options(repair="Repair", installation="Installation"),
        ),
        Field(
            name="problem",
            label="Problem",
            type=FieldType.TEXT,
            meaning="What is wrong with the product",
        ),
        Field(
            name="visit_on",
            label="Visit on",
            type=FieldType.DATE,
            meaning="The day that suits the customer",
            due=True,
        ),
        Field(
            name="visit_from",
            label="Visit from",
            type=FieldType.TIME,
            meaning="The earliest time for a visit",
        ),
        NOTES,
    ),
)

COMPLAINT = Form(
    kind="complaint",
    label="Complaint",
    use_when="we did something late or wrong, such as a late delivery, a wrong bill or bad service",
    subject="Complaint: {topic}",
    fields=(
        Field(
            name="topic",
            label="Topic",
            type=FieldType.CHOICE,
            meaning="What the complaint is about",
            required=True,
            options=options(
                late_delivery="Late delivery",
                late_refund="Late refund",
                product="Product quality",
                billing="Bill or payment",
                service="Staff or service",
                other="Other",
            ),
        ),
        product(required=False),
        Field(
            name="wish",
            label="Customer wants",
            type=FieldType.TEXT,
            meaning="What the customer wants us to do about it, in a few words",
            required=True,
        ),
        *call_back(required=False),
        NOTES,
    ),
)

CALL_BACK = Form(
    kind="callback",
    label="Call back",
    use_when="we have to call the customer back, and none of the other forms fits",
    subject="Call back: {reason}",
    fallback=True,
    fields=(
        Field(
            name="reason",
            label="Reason",
            type=FieldType.TEXT,
            meaning="What the call back is about, in a few words",
            required=True,
        ),
        *call_back(required=True),
        NOTES,
    ),
)

OUTCOMES = (
    Outcome(
        value="solved",
        label="Solved",
        meaning="the customer has what they called for, and nobody has to do anything any more. A "
        "question that was answered is solved",
        ending=Ending.DONE,
    ),
    Outcome(
        value="follow_up",
        label="We follow up",
        meaning="we still have to do something, such as send somebody, pick something up, refund, "
        "check, call back, or pass a complaint on. That we agreed to do it doesn't make it solved",
        ending=Ending.OURS,
    ),
    Outcome(
        value="customer",
        label="Customer gets back to us",
        meaning="the next step is the customer's. They will look something up, decide, or call "
        "again",
        ending=Ending.THEIRS,
    ),
    Outcome(
        value="unsolved",
        label="Not solved",
        meaning="the customer didn't get what they wanted, and nobody will do anything about it",
        ending=Ending.OPEN,
    ),
)

# ---------- Policies: shown word for word, and checked against the order ----------

PLACED = Condition(fact="status", how=How.IS, values=("placed",))

POLICIES = (
    Policy(
        name="returns",
        title="Returns within 10 days",
        use_when="the customer wants to send a product back for their money or a new one, or asks "
        "whether they can",
        text="A product can go back within 10 days after delivery, with the box and everything "
        "that came in it. If it is defective, damaged or the wrong one, the pickup is free. If it "
        "is simply not needed any more, we keep ₹100 for the pickup, and it has to be unused.",
        holds_if=(WITH_THE_CUSTOMER, Condition(fact="delivered_on", how=How.LAST_DAYS, days=10)),
        yes="Can go back",
        no="Can't go back",
    ),
    Policy(
        name="refunds",
        title="How long a refund takes",
        use_when="the customer asks when or how they get their money back",
        text="We refund within 2 working days after we have the product back, or right away when "
        "an order is cancelled. The bank then needs up to 7 working days. The money always goes "
        "back the way it was paid. For cash on delivery, we need the customer's UPI ID by message, "
        "never on the phone.",
    ),
    Policy(
        name="late",
        title="Late deliveries",
        use_when="the customer complains that an order hasn't arrived on time",
        text="Apologise, and find out the new day from the courier before you name one. If the "
        "order is more than 5 days late, the customer may choose: ₹200 off the next order, or "
        "cancel it for a full refund if it hasn't been shipped.",
        holds_if=(ON_ITS_WAY, Condition(fact="promised_on", how=How.LONGER_AGO, days=5)),
        yes="More than 5 days late",
        no="Not 5 days late",
    ),
    Policy(
        name="cancelling",
        title="Cancelling an order",
        use_when="the customer wants to cancel an order, or asks whether they still can",
        text="An order can be cancelled for free until it is shipped. After that, the customer can "
        "refuse the parcel at the door, or send it back under the rules for returns.",
        holds_if=(PLACED,),
        yes="Can be cancelled",
        no="Can't be cancelled",
    ),
    Policy(
        name="warranty",
        title="Repairs under warranty",
        use_when="a product is broken or doesn't work well, or the customer asks what a repair "
        "costs",
        text="Under warranty, the visit and the parts are free. Damage by water, by a fall or by "
        "somebody else's repair isn't covered. Without warranty, a visit costs ₹350, and we name "
        "the price of the parts before we start.",
        holds_if=(
            WITH_THE_CUSTOMER,
            Condition(fact="warranty_until", how=How.AHEAD),
        ),
        yes="Under warranty",
        no="No warranty",
    ),
    Policy(
        name="installation",
        title="Free installation",
        use_when="the customer asks about installing a product, or what that costs",
        text="The first installation of water purifiers and fans is free, if the customer asks for "
        "it within 30 days after delivery. Later it costs ₹350. They need a power socket nearby, "
        "and for a purifier also a tap.",
        holds_if=(WITH_THE_CUSTOMER, Condition(fact="delivered_on", how=How.LAST_DAYS, days=30)),
        yes="Within 30 days",
        no="After 30 days",
    ),
)

# ---------- Actions: one click, and a second one to confirm ----------

ACTIONS = (
    Action(
        name="cancel",
        label="Cancel order",
        allowed_if=(PLACED,),
        warning="Order {number} ({items}) will be cancelled, and the customer gets the full amount "
        "back. This can't be undone.",
        done="Order {number} is cancelled, and the customer gets the money back.",
        effect=Effect.CANCEL,
        changes=(FactChange(fact="status", value="cancelled"),),
    ),
)

PROFILE = Profile(
    name="Sandbox Home Appliances",
    about="a company that sells home appliances",
    things=THINGS,
    reasons=REASONS,
    forms=(RETURN, VISIT, COMPLAINT, CALL_BACK),
    outcomes=OUTCOMES,
    ai_notes=(
        '"call_on" and "call_from" are only for a phone call that we should make. The day of a '
        "delivery or a pickup goes into the notes.",
    ),
    policies=POLICIES,
    actions=ACTIONS,
)
