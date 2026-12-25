"""Calls that two made-up colleagues have already handled. Everything here is invented."""

from datetime import time

from call_copilot.sandbox.samples import PastCall, script

PRIYA, ARJUN = "Priya Nair", "Arjun Das"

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
        "complaint",
        "RQ2011",
        {
            "topic": ("billing", "Cooker ka payment do baar kat gaya."),
            "product": ("HA1104 Pressure cooker 5 L", "Cooker ka payment do baar kat gaya."),
            "wish": ("One payment back", "Ek wapas chahiye."),
        },
        "The customer paid twice for a pressure cooker by UPI. We can see both payments and will "
        "return one today.",
        ("follow_up", "Aaj shaam tak ek wapas kar dete hain."),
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
        outcome=("solved", "Perfect, website se kar lungi."),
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
        outcome=("follow_up", "Hum kal aapko uska video bhej denge."),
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
        "repair",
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
        ("follow_up", "Theek hai, visit book ho gayi."),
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
        outcome=("customer", "Do din aur lagenge."),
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
        "repair",
        "RQ2002",
        {
            "product": ("HA0612 Ceiling fan 1200 mm", "Pankhe se ghis ghis ki awaaz aa rahi hai."),
            "work": ("repair", "Technician bhej dete hain."),
            "problem": ("Makes a grinding noise", "Pankhe se ghis ghis ki awaaz aa rahi hai."),
            "visit_from": ("10:00", "Das se ek ke beech theek rahega?"),
        },
        "Reported a noisy fan. Repair visit booked.",
        ("follow_up", "Technician bhej dete hain."),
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
        outcome=("solved", "Haan, ekdum badhiya."),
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
        outcome=("unsolved", "Sorry ma'am, woh model ab band ho gaya hai."),
    ),
]
