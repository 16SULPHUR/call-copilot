"""What people say in the sample calls. Written by us; nobody here is real.

They are in Hinglish, the way support calls in India often sound: Hindi written in English letters,
mixed with English words. Each one fits the caller's orders and requests in people.py.

They are also untidy on purpose. People correct themselves, answer half a question or bring up a
second topic. Later functionalities have to cope with that, so our samples should contain it.
"""

from call_copilot.sandbox.samples import Actor, ScriptLine, script

CALLS: dict[str | None, list[ScriptLine]] = {
    # Sunita Rao: a late order. She wants it delivered, not refunded.
    "+919000000001": script("""
        Support: Namaste, Sandbox Home Appliances. Hum aapki kya madad kar sakte hain?
        Customer: Hello, main Sunita Rao bol rahi hoon, Pune se.
        Customer: Mixer grinder mangwaya tha, das din ho gaye, abhi tak nahi aaya.
        Support: Sorry ma'am, hum abhi check kar lete hain. Order website se kiya tha?
        Customer: Haan, website se. Do baar pehle bhi pooch chuki hoon. Koi pakki date nahi batata.
        Support: Samajh sakte hain. Aapko delivery chahiye ya refund?
        Customer: Refund nahi, bas jaldi bhej dijiye. Ghar pe function hai.
        Support: Theek hai. Function kab hai?
        Customer: Sunday ko. Usse pehle chahiye.
        Support: Hum courier se baat karke aapko batate hain. Isi number pe call karein?
        Customer: Haan, isi number pe. Shaam ko paanch baje ke baad.
        Support: Theek hai, paanch baje ke baad call aayega. Dhanyavaad.
    """),
    # Imran Qureshi: his refund is late. He gives a day and time for a callback.
    "+919000000002": script("""
        Support: Namaste, Sandbox Home Appliances. Hum aapki kya madad kar sakte hain?
        Customer: Hi, Imran Qureshi here. Mera refund abhi tak nahi aaya.
        Support: Kis product ka refund hai?
        Customer: Electric kettle ka. Leak kar rahi thi, isliye wapas kar di.
        Support: Ji, kettle humein mil gayi hai. Refund gyarah sau ninyanve rupaye ka hai.
        Customer: To paisa kab aayega? Aapne bola tha ek hafte mein aa jayega.
        Support: Sahi baat hai, refund late ho gaya hai. Uske liye sorry.
        Customer: Same UPI pe bhej do jisse payment kiya tha.
        Support: Theek hai. Hum accounts team se abhi baat karte hain.
        Customer: Kal tak ho jayega na? Nahi to main complaint karunga.
        Support: Hum kal call karke aapko pakka batate hain. Kis time theek rahega?
        Customer: Dopahar do baje ke baad.
        Support: Ji, kal do baje ke baad. Thank you.
    """),
    # Kavita Sharma: wants installation. She changes her mind about the day.
    "+919000000003": script("""
        Support: Namaste, Sandbox Home Appliances. Hum aapki kya madad kar sakte hain?
        Customer: Namaste. Water purifier aa gaya hai, lekin lagane koi nahi aaya.
        Support: Installation ke liye hum visit book kar dete hain. Aapka naam?
        Customer: Kavita Sharma, Jaipur se.
        Support: Kavita ji, visit kab rakhein?
        Customer: Kal subah. Nahi nahi, kal to main ghar pe nahi hoon. Parson rakh dijiye.
        Support: Parson subah ya shaam?
        Customer: Subah, das baje ke baad.
        Customer: Aur ek baat, do pre-filter aaye hain. Dono lagane hain kya?
        Support: Abhi ek hi lagega. Doosra baad mein badalne ke liye hai.
        Customer: Accha. Installation ka paisa lagega kya?
        Support: Yeh hum check karke visit se pehle bata denge.
        Customer: Theek hai, dhanyavaad.
    """),
    # Harpreet Gill: moves the repair visit, corrects the day, and adds a new symptom.
    "+919000000004": script("""
        Support: Namaste, Sandbox Home Appliances. Hum aapki kya madad kar sakte hain?
        Customer: Sat sri akal ji, Harpreet Gill, Ludhiana se. Pankhe ki repair ke liye call kiya.
        Support: Ji, aapki repair visit book hai, das se ek ke beech mein.
        Customer: Us din nahi ho payega, shaadi mein jaana hai. Din badal sakte hain?
        Support: Bilkul. Kaunsa din theek rahega?
        Customer: Friday kar do. Nahi, Friday nahi, Saturday.
        Support: Saturday, wahi time, das se ek?
        Customer: Haan ji. Awaaz ab zyada aa rahi hai, aur speed bhi kam ho gayi hai.
        Support: Theek hai, hum technician ke liye yeh likh lete hain.
        Customer: Warranty khatam hone wali hai na? Repair free hoga?
        Support: Warranty abhi chal rahi hai, to yeh visit warranty mein hi hogi.
        Customer: Badhiya. Shukriya ji.
    """),
    # The Mehta family: Rekha is calling. She also asks about Anil's order, which is not hers.
    "+919000000005": script("""
        Support: Namaste, Sandbox Home Appliances. Kiske saath baat ho rahi hai?
        Customer: Main Rekha Mehta bol rahi hoon, Surat se.
        Support: Ji Rekha ji, bataiye.
        Customer: Jo steam iron store se liya tha, woh theek se garam nahi hota.
        Support: Yeh kab se ho raha hai?
        Customer: Pichhle hafte se. Pehle theek tha.
        Support: Iron warranty mein hai. Repair karwana hai ya replacement chahiye?
        Customer: Replacement mil jaye to accha hai. Roz kaam aata hai.
        Support: Theek hai, hum aaj hi request bana dete hain.
        Customer: Aur Anil ne cooktop order kiya hai, woh kab tak aayega?
        Support: Uske liye Anil ji se hi baat karni hogi. Hum sirf aapke order ki jaankari denge.
        Customer: Accha, koi baat nahi. Thank you.
    """),
    # A new number: Imran again, from another phone. He asks about a suspicious message.
    "+919000000099": script("""
        Support: Namaste, Sandbox Home Appliances. Hum aapki kya madad kar sakte hain?
        Customer: Hello, mujhe apne refund ke baare mein poochna hai.
        Support: Yeh number hamare record mein nahi hai. Order number bata dijiye?
        Customer: Haan, yeh office ka phone hai. Order number hai HA 1002.
        Support: HA 1002. Aur aapka naam?
        Customer: Imran Qureshi. Kettle ka order tha.
        Support: Ji, mil gaya. Bataiye.
        Customer: Mujhe ek message aaya hai, refund ke liye link pe click karo. Aapne bheja hai?
        Support: Nahi, hum refund ke liye link nahi bhejte. Us pe click mat kijiye.
        Customer: Accha hua pooch liya. To refund usi UPI pe aayega?
        Support: Ji, jisse payment hua tha, usi pe aayega.
        Customer: Theek hai, thank you.
    """),
    # A hidden number: Sunita again. She wants a neighbour to take the parcel.
    None: script("""
        Support: Namaste, Sandbox Home Appliances. Aapka number nahi dikh raha. Order number hai?
        Customer: Haan, HA 1001. Sunita Rao ke naam se.
        Support: Dhanyavaad. Confirm karne ke liye, aapne kya order kiya tha?
        Customer: Mixer grinder, saat sau pachas watt wala.
        Support: Ji, mil gaya. Kaise madad karein?
        Customer: Delivery ke waqt main ghar pe nahi rahungi. Padosi ko de sakte hain kya?
        Support: Haan, unka naam aur flat number bata dijiye.
        Customer: Joshi ji, flat number chaudah.
        Support: Theek hai, hum courier ko bata dete hain.
        Customer: Aur delivery se pehle mujhe phone kar dena.
        Support: Zaroor. Kis number pe?
        Customer: Jo order mein hai, usi pe.
    """),
}

# The same person keeps the same voice.
VOICES: dict[str | None, Actor] = {
    "+919000000001": Actor("Kore", "polite but tired of waiting, natural Hinglish, on the phone"),
    "+919000000002": Actor("Puck", "impatient and annoyed, fast casual Hinglish, on the phone"),
    "+919000000003": Actor("Leda", "cheerful, thinking aloud, natural Hinglish, on the phone"),
    "+919000000004": Actor("Algenib", "hearty and friendly Punjabi man, Hinglish, on the phone"),
    "+919000000005": Actor("Vindemiatrix", "calm older Gujarati woman, Hinglish, on the phone"),
    "+919000000099": Actor("Puck", "a little worried, casual Hinglish, on the phone"),
    None: Actor("Kore", "in a hurry but polite, natural Hinglish, on the phone"),
}
