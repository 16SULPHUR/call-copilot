"""The week before a visitor arrives: calls that two made-up colleagues have already handled.

Without them, somebody who tries the demo would find an empty home page and an empty list of calls,
and couldn't see what those pages are for. Everything here is invented. The app says so on screen.

How: each call below is written as text, like the sample calls, plus what was saved from it. A value
with a quote was written by the AI. One without was typed by the colleague.
"""

from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from uuid import uuid4
from zoneinfo import ZoneInfo

from sqlalchemy.ext.asyncio import AsyncSession

from call_copilot.calls.tables import CallRow, CallStatus, LineRow
from call_copilot.directory import Outcome, RequestKind
from call_copilot.forms.tables import DraftFieldRow, DraftRow, DraftStatus, Source
from call_copilot.people.tables import PersonRow, Role
from call_copilot.sandbox.sample_calls import ScriptLine, script
from call_copilot.sandbox.tables import ContactRow, CustomerRow
from call_copilot.wrapup.tables import SummaryFieldRow, SummaryRow, SummaryStatus

PRIYA, ARJUN = "Priya Nair", "Arjun Das"
SECONDS_PER_LINE = 5

Values = dict[str, tuple[str, str | None]]  # field, to the value and the words that support it


@dataclass
class PastCall:
    phone: str | None
    colleague: str
    days_ago: int
    at: time
    said: list[ScriptLine] = field(default_factory=list)  # empty: nobody answered in time
    form: RequestKind | None = None
    reference: str | None = None
    values: Values = field(default_factory=dict)
    summary: str = ""
    outcome: tuple[Outcome, str] | None = None
    promise: tuple[str, str] | None = None
    promise_in: int | None = None  # days from the day of the call
    kept: bool = False
    # False when the call is already among the customer's earlier contacts in demo_data.py.
    log: bool = True


PAST_CALLS = [
    PastCall(
        "+919000000011",
        PRIYA,
        0,
        time(9, 40),
        script("""
            Support: Namaste, Sandbox Home Appliances. Hum aapki kya madad kar sakte hain?
            Customer: Hello, Deepak Verma, Bhopal se. Cooker ka payment do baar kat gaya.
            Support: Sorry sir. Dono baar UPI se?
            Customer: Haan, dono UPI. Ek wapas chahiye.
            Support: Mujhe dono payment dikh rahe hain. Aaj shaam tak ek wapas kar dete hain.
            Customer: Aaj pakka?
            Support: Ji, aaj hi. Aapko message bhi aa jayega.
            Customer: Theek hai, thank you.
        """),
        RequestKind.COMPLAINT,
        "RQ2011",
        {
            "topic": ("billing", "Cooker ka payment do baar kat gaya."),
            "product": ("HA1104 Pressure cooker 5 L", "Cooker ka payment do baar kat gaya."),
            "wish": ("One payment back", "Ek wapas chahiye."),
        },
        "The customer paid twice for a pressure cooker by UPI. We can see both payments and will "
        "return one today.",
        (Outcome.FOLLOW_UP, "Aaj shaam tak ek wapas kar dete hain."),
        ("Return the second payment and send a message", "Aaj shaam tak ek wapas kar dete hain."),
        0,
    ),
    PastCall(None, ARJUN, 0, time(9, 5)),
    PastCall(
        "+919000000012",
        ARJUN,
        1,
        time(16, 10),
        script("""
            Support: Namaste, Sandbox Home Appliances. Hum aapki kya madad kar sakte hain?
            Customer: Hi, Farah Khan. Purane fridge ka exchange milta hai kya?
            Support: Ji, milta hai. Fridge kitne saal purana hai?
            Customer: Lagbhag aath saal.
            Support: Aath saal tak exchange ho jata hai. Store pe ya website pe, dono jagah.
            Customer: Perfect, website se kar lungi. Thanks!
        """),
        summary="The customer asked whether she can exchange an eight-year-old fridge. She can, in "
        "a store or on the website.",
        outcome=(Outcome.SOLVED, "Perfect, website se kar lungi."),
    ),
    PastCall(
        "+919000000013",
        PRIYA,
        2,
        time(11, 25),
        script("""
            Support: Namaste, Sandbox Home Appliances. Hum aapki kya madad kar sakte hain?
            Customer: Main Meena Pillai, Kochi se. Washing machine ki drum mein se awaaz aa rahi.
            Support: Kab se ho raha hai?
            Customer: Installation ke agle din se. Spin karte waqt zor se.
            Support: Ho sakta hai transport bolt andar reh gaye hon. Pehle woh check karna hoga.
            Customer: Woh kaise dekhte hain?
            Support: Hum kal aapko uska video bhej denge. Usse na ho to technician bhejenge.
            Customer: Theek hai, video bhej dijiye.
        """),
        summary="The new washing machine is loud while spinning. The transport bolts may still be "
        "inside. If removing them doesn't help, a technician has to visit.",
        outcome=(Outcome.FOLLOW_UP, "Hum kal aapko uska video bhej denge."),
        promise=(
            "Send the video about removing the transport bolts",
            "Hum kal aapko uska video bhej denge.",
        ),
        promise_in=1,
    ),
    PastCall(
        "+919000000014",
        ARJUN,
        2,
        time(14, 50),
        script("""
            Support: Namaste, Sandbox Home Appliances. Hum aapki kya madad kar sakte hain?
            Customer: Arvind Joshi, Nagpur. Microwave garam nahi kar raha, bas ghoomta hai.
            Support: Microwave warranty mein hai, to repair free hogi. Technician bhej dein?
            Customer: Haan bhej dijiye, gyarah baje ke baad.
            Support: Theek hai, visit book ho gayi.
            Customer: Shukriya.
        """),
        RequestKind.REPAIR,
        "RQ2012",
        {
            "product": ("HA1102 Microwave oven 20 L", "Microwave garam nahi kar raha"),
            "work": ("repair", "Technician bhej dein?"),
            "problem": ("Turns, but doesn't heat", "Microwave garam nahi kar raha, bas ghoomta"),
            "visit_from": ("11:00", "gyarah baje ke baad"),
            "notes": ("In warranty, so the repair is free.", None),
        },
        "The microwave turns but doesn't heat. It is in warranty, so a technician will repair it "
        "for free.",
        (Outcome.FOLLOW_UP, "Theek hai, visit book ho gayi."),
        ("Send a technician", "Theek hai, visit book ho gayi."),
        5,
    ),
    PastCall("+919000000016", PRIYA, 3, time(18, 55)),
    PastCall(
        "+919000000001",
        ARJUN,
        3,
        time(12, 15),
        script("""
            Support: Namaste, Sandbox Home Appliances. Hum aapki kya madad kar sakte hain?
            Customer: Sunita Rao, Pune se. Mera mixer grinder kab aayega?
            Support: Ma'am, courier ke paas hai. Do din aur lagenge.
            Customer: Pakka do din?
            Support: Ji ma'am.
            Customer: Theek hai.
        """),
        summary="Asked where the mixer grinder is. We said two more days.",
        outcome=(Outcome.CUSTOMER, "Do din aur lagenge."),
        log=False,
    ),
    PastCall(
        "+919000000004",
        PRIYA,
        4,
        time(10, 30),
        script("""
            Support: Namaste, Sandbox Home Appliances. Hum aapki kya madad kar sakte hain?
            Customer: Harpreet Gill, Ludhiana. Pankhe se ghis ghis ki awaaz aa rahi hai.
            Support: Technician bhej dete hain. Das se ek ke beech theek rahega?
            Customer: Haan ji, theek hai.
        """),
        RequestKind.REPAIR,
        "RQ2002",
        {
            "product": ("HA0612 Ceiling fan 1200 mm", "Pankhe se ghis ghis ki awaaz aa rahi hai."),
            "work": ("repair", "Technician bhej dete hain."),
            "problem": ("Makes a grinding noise", "Pankhe se ghis ghis ki awaaz aa rahi hai."),
            "visit_from": ("10:00", "Das se ek ke beech theek rahega?"),
        },
        "Reported a noisy fan. Repair visit booked.",
        (Outcome.FOLLOW_UP, "Technician bhej dete hain."),
        log=False,
    ),
    PastCall(
        "+919000000015",
        PRIYA,
        5,
        time(17, 20),
        script("""
            Support: Namaste, Sandbox Home Appliances. Hum aapki kya madad kar sakte hain?
            Customer: Lakshmi Iyer, Chennai se. Bas batana tha, naya blender mil gaya.
            Support: Bahut accha! Sab theek chal raha hai?
            Customer: Haan, ekdum badhiya. Itni jaldi badal diya, thank you.
        """),
        summary="The replacement blender arrived and works well. The customer called to thank us.",
        outcome=(Outcome.SOLVED, "Haan, ekdum badhiya."),
    ),
    PastCall(
        "+919000000016",
        ARJUN,
        6,
        time(13, 0),
        script("""
            Support: Namaste, Sandbox Home Appliances. Hum aapki kya madad kar sakte hain?
            Customer: Gurmeet Kaur, Amritsar. Aapka purana sandwich maker phir se milega kya?
            Support: Sorry ma'am, woh model ab band ho gaya hai.
            Customer: Accha. Koi aur nahi chahiye, wahi accha tha.
            Support: Samajh sakte hain. Sorry ma'am.
        """),
        summary="The customer wanted to buy the old sandwich maker again. We no longer sell it, "
        "and she doesn't want another one.",
        outcome=(Outcome.UNSOLVED, "Sorry ma'am, woh model ab band ho gaya hai."),
    ),
]


async def add_past_calls(
    session: AsyncSession,
    workspace_id: int,
    customers: list[CustomerRow],
    today: date,
    zone: ZoneInfo,
) -> None:
    """`customers` must already have their ids."""
    now = datetime.now(zone)
    colleagues = {
        name: PersonRow(
            workspace_id=workspace_id,
            name=name,
            role=Role.SUPPORT,
            active=False,  # nobody can sign in as them
            created_at=now,
        )
        for name in (PRIYA, ARJUN)
    }
    session.add_all(colleagues.values())
    await session.flush()
    by_phone = {customer.phone: customer for customer in customers}
    for past in PAST_CALLS:
        day = today - timedelta(days=past.days_ago)
        # Early in the morning, a call "today at 9:40" would still be in the future.
        rang = min(datetime.combine(day, past.at, zone), now - timedelta(minutes=30))
        customer = by_phone.get(past.phone or "")
        length = timedelta(seconds=SECONDS_PER_LINE * (len(past.said) + 1))
        answered = rang + timedelta(seconds=8) if past.said else None
        call = CallRow(
            id=uuid4(),
            person_id=colleagues[past.colleague].id,
            phone=past.phone,
            customer_id=customer.id if customer else None,
            customer_name=customer.name if customer else None,
            status=CallStatus.ENDED,
            started_at=rang,
            answered_at=answered,
            ended_at=(answered or rang) + length,
        )
        session.add(call)
        await session.flush()  # the rows below point at this one
        if answered:
            _add_conversation(session, call, past, answered)
        if customer and past.log and past.outcome:
            promise_on = None if past.promise_in is None else day + timedelta(days=past.promise_in)
            session.add(
                ContactRow(
                    workspace_id=workspace_id,
                    customer_id=customer.id,
                    channel="Phone",
                    summary=past.summary,
                    happened_on=day,
                    outcome=past.outcome[0],
                    promise=past.promise[0] if past.promise else None,
                    promise_on=promise_on,
                    submission=call.id,
                )
            )


def _add_conversation(
    session: AsyncSession, call: CallRow, past: PastCall, answered: datetime
) -> None:
    for number, line in enumerate(past.said, start=1):
        said_at = answered + timedelta(seconds=SECONDS_PER_LINE * number)
        session.add(
            LineRow(
                call_id=call.id,
                number=number,
                speaker=line.speaker,
                text=line.text,
                said_at=said_at,
            )
        )
    if past.form:
        draft = DraftRow(
            call_id=call.id,
            kind=past.form,
            chosen_by=Source.AI,
            status=DraftStatus.APPROVED,
            reference=past.reference,
            created_at=answered,
        )
        draft.fields = {
            name: DraftFieldRow(name=name, **_filled(past, value, quote))
            for name, (value, quote) in past.values.items()
        }
        session.add(draft)
    summary = SummaryRow(call_id=call.id, status=SummaryStatus.SAVED, written=True)
    saved: Values = {"summary": (past.summary, "")}
    if past.outcome:
        saved["outcome"] = (past.outcome[0].value, past.outcome[1])
    if past.promise:
        saved["promise"] = past.promise
        if past.promise_in is not None:
            day = answered.date() + timedelta(days=past.promise_in)
            saved["promise_on"] = (day.isoformat(), past.promise[1])
    summary.fields = {
        name: SummaryFieldRow(name=name, **_filled(past, value, quote))
        for name, (value, quote) in saved.items()
    }
    session.add(summary)


def _filled(past: PastCall, value: str, quote: str | None) -> dict[str, object]:
    line = next((n for n, line in enumerate(past.said, 1) if quote and quote in line.text), None)
    source = Source.PERSON if quote is None else Source.AI
    return {"value": value, "source": source, "quote": quote or None, "line": line}
