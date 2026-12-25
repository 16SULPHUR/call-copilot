"""Calls that two made-up colleagues have already handled. Everything here is invented."""

from datetime import time

from call_copilot.sandbox.samples import PastCall, script

MEERA, KABIR = "Meera Joshi", "Kabir Sen"

PAST_CALLS = [
    PastCall(
        "+919100000011",
        MEERA,
        0,
        time(9, 35),
        script("""
            Support: Namaste, Sandbox Fibre. Hum aapki kya madad kar sakte hain?
            Customer: Suresh Iyer, Chennai. Is mahine ka bill do baar kat gaya.
            Support: Sorry sir, humein dono payment dikh rahe hain. Ek wapas kar dein?
            Customer: Haan, ek wapas kar dijiye.
            Support: Theek hai, kal tak aa jayega.
            Customer: Thank you.
        """),
        "bill",
        "RQ2101",
        {
            "bill_topic": ("paid_twice", "Is mahine ka bill do baar kat gaya."),
            "service": ("IN2011 Fibre 100 Mbps", "Is mahine ka bill do baar kat gaya."),
            "bill_wish": ("One payment back", "Haan, ek wapas kar dijiye."),
        },
        "The customer paid this month's bill twice. We can see both payments and will return one.",
        ("follow_up", "Theek hai, kal tak aa jayega."),
        ("Return the second payment", "Theek hai, kal tak aa jayega."),
        1,
    ),
    PastCall("+919100000014", KABIR, 0, time(8, 50)),
    PastCall(
        "+919100000012",
        KABIR,
        1,
        time(15, 20),
        script("""
            Support: Namaste, Sandbox Fibre. Hum aapki kya madad kar sakte hain?
            Customer: Hi, Pooja Bansal. WiFi ka password kaise change karte hain?
            Support: App mein Settings kholiye, phir WiFi, phir New password.
            Customer: Ek second. Haan, ho gaya!
            Support: Ab sab phones pe naya password daalna hoga.
            Customer: Theek hai, thanks.
        """),
        summary="The customer wanted to change her WiFi password. She did it in the app during the "
        "call.",
        outcome=("solved", "Ek second. Haan, ho gaya!"),
    ),
    PastCall(
        "+919100000013",
        MEERA,
        2,
        time(18, 5),
        script("""
            Support: Namaste, Sandbox Fibre. Hum aapki kya madad kar sakte hain?
            Customer: Thomas Mathew, Kochi se. Jab bhi baarish hoti hai, net baar baar jata hai.
            Support: Kab se aisa ho raha hai?
            Customer: Do hafte se. Router restart karne se kuch nahi hota.
            Support: Shayad bahar ki cable mein paani jaa raha hai. Technician bhej dete hain.
            Customer: Haan, bhej dijiye, das baje ke baad.
            Support: Theek hai, teen din mein aa jayega.
        """),
        "fault",
        "RQ2102",
        {
            "service": ("IN2013 Fibre 100 Mbps", "net baar baar jata hai"),
            "symptom": ("drops", "net baar baar jata hai"),
            "since": ("For two weeks, whenever it rains", "Do hafte se."),
            "tried": ("Restarted the router", "Router restart karne se kuch nahi hota."),
            "visit_from": ("10:00", "das baje ke baad"),
            "notes": ("Water may be getting into the cable outside.", None),
        },
        "The internet drops whenever it rains, for two weeks now. Water may be getting into the "
        "cable outside, so a technician will check it.",
        ("technician", "Technician bhej dete hain."),
        ("Send a technician", "Theek hai, teen din mein aa jayega."),
        3,
    ),
    PastCall(
        "+919100000003",
        KABIR,
        8,
        time(20, 40),
        script("""
            Support: Namaste, Sandbox Fibre. Hum aapki kya madad kar sakte hain?
            Customer: Ananya Reddy. Raat ko net slow chalta hai.
            Support: Ek baar router restart karke dekhiye. Nahi hua to phir call kijiye.
            Customer: Theek hai, try karti hoon.
        """),
        summary="Said the internet is slow at night. We asked her to restart the router.",
        outcome=("customer", "Theek hai, try karti hoon."),
        log=False,
    ),
    PastCall(
        "+919100000015",
        MEERA,
        4,
        time(12, 10),
        script("""
            Support: Namaste, Sandbox Fibre. Hum aapki kya madad kar sakte hain?
            Customer: Manpreet Singh. Purana plan teen sau ninyanve wala phir se mil sakta hai?
            Support: Sorry sir, woh plan ab band ho gaya hai. Sabse chhota ab pachas Mbps hai.
            Customer: Phir rehne do.
            Support: Sorry sir.
        """),
        summary="The customer would come back for his old plan, but we no longer offer it. He "
        "doesn't want another one.",
        outcome=("unsolved", "Phir rehne do."),
    ),
]
