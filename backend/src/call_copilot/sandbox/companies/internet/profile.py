"""How Sandbox Fibre works.

Compare it with the profile of the appliance shop. Everything is different here, and still no code
outside this folder knows that an internet provider exists. That is what the profile is for.
"""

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
    one="connection",
    many="connections",
    item="service",
    started="Since",
    price_note=" a month",
    example="IN2001",
    states=(
        State(value="ordered", label="Ordered", line="Will be installed on {install_on}"),
        State(value="active", label="Active", line="Active"),
        State(
            value="off", label="Switched off", line="Switched off, the bill was due {bill_due_on}"
        ),
        State(value="ended", label="Ended", line="Ended {ended_on}"),
    ),
    facts=(
        Fact(name="address", label="At", type=FactType.TEXT),
        Fact(name="no_signal_since", label="No signal since"),
        Fact(name="contract_until", label="Contract until"),
        # The state above already says these three.
        Fact(name="install_on", label="Installation", show=False),
        Fact(name="bill_due_on", label="Bill due", show=False),
        Fact(name="ended_on", label="Ended", show=False),
        Fact(name="restarted_on", label="Line restarted"),
        Fact(name="router_from", label="Router from", of_item=True),
    ),
)

ACTIVE = Condition(fact="status", how=How.IS, values=("active",))
ORDERED = Condition(fact="status", how=How.IS, values=("ordered",))

REASONS = (
    ReasonRule(
        urgency=Urgency.PROBLEM,
        when=(ACTIVE, Condition(fact="no_signal_since", how=How.KNOWN)),
        title="The line lost its signal {no_signal_since.when}",
        detail="{items} · {number}",
    ),
    ReasonRule(
        urgency=Urgency.PROBLEM,
        when=(Condition(fact="status", how=How.IS, values=("off",)),),
        title="Switched off, because a bill isn't paid",
        detail="Due {bill_due_on} · {number}",
    ),
    ReasonRule(
        urgency=Urgency.PROBLEM,
        when=(ORDERED, Condition(fact="install_on", how=How.PASSED)),
        title="Installation is {install_on.days} late",
        detail="{items} · {number}",
    ),
    ReasonRule(
        urgency=Urgency.INFO,
        when=(ORDERED, Condition(fact="install_on", how=How.AHEAD)),
        title="Installation {install_on.when}",
        detail="{items} · {number}",
    ),
    ReasonRule(
        urgency=Urgency.INFO,
        when=(ACTIVE, Condition(fact="contract_until", how=How.NEXT_DAYS, days=30)),
        title="Contract ends {contract_until.when}",
        detail="{items} · {number}",
    ),
)


# ---------- Fields used by several forms ----------


def options(**labels: str) -> tuple[Option, ...]:
    return tuple(Option(value=value, label=label) for value, label in labels.items())


def service(required: bool) -> Field:
    return Field(
        name="service",
        label="Service",
        type=FieldType.ITEM,
        meaning="The service this is about, exactly as written in the list of services",
        required=required,
    )


NOTES = Field(
    name="notes",
    label="Notes",
    type=FieldType.TEXT,
    meaning="Anything else a colleague needs that no other field holds, in one or two short "
    "sentences",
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

FAULT = Form(
    kind="fault",
    label="Fault report",
    use_when="the internet, the WiFi, the TV or the phone line doesn't work as it should",
    subject="Fault: {symptom}",
    show_facts=("no_signal_since", "router_from"),
    fields=(
        service(required=True),
        Field(
            name="symptom",
            label="What is wrong",
            type=FieldType.CHOICE,
            meaning="What the customer notices",
            required=True,
            options=options(
                nothing="Nothing works",
                slow="Too slow",
                drops="Drops again and again",
                wifi_range="WiFi doesn't reach a room",
                other="Something else",
            ),
        ),
        Field(
            name="since",
            label="Since",
            type=FieldType.TEXT,
            meaning="Since when, or how often it happens, in a few words",
        ),
        Field(
            name="tried",
            label="Already tried",
            type=FieldType.TEXT,
            meaning="What the customer has already done to fix it, in a few words",
        ),
        Field(
            name="visit_on",
            label="Technician on",
            type=FieldType.DATE,
            meaning="The day for a technician that suits the customer",
            due=True,
        ),
        Field(
            name="visit_from",
            label="Technician from",
            type=FieldType.TIME,
            meaning="The earliest time for the technician",
        ),
        *call_back(required=False),
        NOTES,
    ),
)

MOVE = Form(
    kind="move",
    label="Moving house",
    use_when="the customer moves, and the connection has to move to the new address",
    subject="Move to {new_address}",
    fields=(
        service(required=False),
        Field(
            name="new_address",
            label="New address",
            type=FieldType.TEXT,
            meaning="The address they move to",
            required=True,
        ),
        Field(
            name="connect_on",
            label="Connect on",
            type=FieldType.DATE,
            meaning="The day the internet should work at the new address",
            required=True,
            due=True,
        ),
        NOTES,
    ),
)

PLAN = Form(
    kind="plan",
    label="Plan change",
    use_when="the customer wants a faster or a cheaper plan",
    subject="Change to {new_plan}",
    show_facts=("contract_until",),
    fields=(
        service(required=True),
        Field(
            name="new_plan",
            label="New plan",
            type=FieldType.CHOICE,
            meaning="The plan the customer chose in the end",
            required=True,
            options=options(
                fibre_50="Fibre 50 Mbps",
                fibre_100="Fibre 100 Mbps",
                fibre_300="Fibre 300 Mbps",
                fibre_1000="Fibre 1 Gbps",
            ),
        ),
        Field(
            name="plan_from",
            label="Starts on",
            type=FieldType.DATE,
            meaning="The day the new plan should start",
            due=True,
        ),
        NOTES,
    ),
)

BILL = Form(
    kind="bill",
    label="Bill or payment",
    use_when="something is wrong with a bill or a payment, or the line is off although they paid",
    subject="Bill: {bill_topic}",
    fields=(
        Field(
            name="bill_topic",
            label="Topic",
            type=FieldType.CHOICE,
            meaning="What is wrong",
            required=True,
            options=options(
                paid_but_off="Paid, but still switched off",
                too_high="The bill is too high",
                paid_twice="Paid twice",
                other="Something else",
            ),
        ),
        service(required=False),
        Field(
            name="bill_wish",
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
        meaning="we still have to do something other than sending a technician, such as check a "
        "payment, change a plan, or call back",
        ending=Ending.OURS,
    ),
    Outcome(
        value="technician",
        label="Technician visits",
        meaning="a technician will visit the customer, for a repair, a move or an installation",
        ending=Ending.OURS,
    ),
    Outcome(
        value="customer",
        label="Customer gets back to us",
        meaning="only the customer has something to do. They will try something, decide, or call "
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

# ---------- Policies ----------

SWITCHED_OFF = Condition(fact="status", how=How.IS, values=("off",))

POLICIES = (
    Policy(
        name="faults",
        title="No internet: what we promise",
        use_when="the customer has no internet at all, or asks how fast we repair it",
        text="A technician comes within 24 hours, also on Sundays, and it is free. If it takes "
        "longer than 48 hours, the customer gets the days without internet back on the next bill.",
        holds_if=(ACTIVE, Condition(fact="no_signal_since", how=How.LONGER_AGO, days=2)),
        yes="More than 48 hours, so money back",
        no="No money back yet",
    ),
    Policy(
        name="moving",
        title="Moving house",
        use_when="the customer moves to another address, or asks what moving the connection costs",
        text="Moving is free for customers who have been with us for a year. Otherwise it costs "
        "₹500. We need 2 days' notice. The plan, the router and the TV box move along.",
        holds_if=(ACTIVE, Condition(fact="started_on", how=How.LONGER_AGO, days=365)),
        yes="Free",
        no="Costs ₹500",
    ),
    Policy(
        name="plans",
        title="Changing the plan",
        use_when="the customer wants a faster, slower or cheaper plan, or asks what the plans cost",
        text="50 Mbps for ₹499, 100 Mbps for ₹799, 300 Mbps for ₹999 and 1 Gbps for ₹1,999 a "
        "month. A faster plan can start on any day. A slower one starts with the next bill, and "
        "not before the contract ends.",
    ),
    Policy(
        name="unpaid",
        title="Switched off because of a bill",
        use_when="the line is switched off, or the customer says that they have paid",
        text="A payment by UPI or card arrives within 2 hours, one by bank transfer within 2 days. "
        "The line then comes back by itself. If the customer says that they have paid, you may "
        "switch it on for 3 days until the payment is found.",
        holds_if=(SWITCHED_OFF,),
        yes="You may switch it on",
        no="It isn't switched off",
    ),
    Policy(
        name="leaving",
        title="Ending the contract",
        use_when="the customer wants to end the contract, or to go to another provider",
        text="Without a running contract, the customer can leave with 30 days' notice. During a "
        "contract, the months that are left have to be paid. The router has to come back.",
        holds_if=(ACTIVE, Condition(fact="contract_until", how=How.AHEAD)),
        yes="The contract is still running",
        no="No running contract",
    ),
)

# ---------- Actions ----------

ACTIONS = (
    Action(
        name="restart",
        label="Restart line",
        allowed_if=(ACTIVE,),
        warning="The internet at {address} stops for about 2 minutes. Ask the customer first.",
        done="The line {number} was restarted. It needs about 2 minutes to come back.",
        effect=Effect.UPDATE,
        # It doesn't forget the lost signal. Whether the restart helped, only the line can tell.
        changes=(FactChange(fact="restarted_on", days=0),),
    ),
    Action(
        name="switch_on",
        label="Switch on for 3 days",
        allowed_if=(SWITCHED_OFF,),
        warning="Connection {number} will work again for 3 days, although the bill of "
        "{bill_due_on} isn't paid.",
        done="Connection {number} was switched on for 3 days, until the payment is found.",
        effect=Effect.UPDATE,
        changes=(
            FactChange(fact="status", value="active"),
            FactChange(fact="bill_due_on", days=3),
        ),
    ),
    Action(
        name="cancel",
        label="Cancel installation",
        allowed_if=(ORDERED,),
        warning="Order {number} ({items}) will be cancelled, and nobody comes on {install_on}.",
        done="Order {number} is cancelled. Nobody comes to install it.",
        effect=Effect.CANCEL,
        changes=(
            FactChange(fact="status", value="ended"),
            FactChange(fact="ended_on", days=0),
        ),
    ),
)

PROFILE = Profile(
    name="Sandbox Fibre",
    about="an internet provider",
    things=THINGS,
    reasons=REASONS,
    forms=(FAULT, MOVE, PLAN, BILL, CALL_BACK),
    outcomes=OUTCOMES,
    ai_notes=(
        '"call_on" and "call_from" are only for a phone call that we should make. The day a '
        'technician comes is "visit_on".',
    ),
    policies=POLICIES,
    actions=ACTIONS,
)
