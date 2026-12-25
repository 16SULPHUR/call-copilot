"""What people say in the sample calls of Sandbox Fibre. Written by us; nobody here is real.

In Hinglish, like the calls of the appliance shop, and untidy on purpose.
"""

from call_copilot.sandbox.samples import Actor, ScriptLine, script

CALLS: dict[str | None, list[ScriptLine]] = {
    # Neha Kulkarni: no internet. She turns down today and picks tomorrow.
    "+919100000001": script("""
        Support: Namaste, Sandbox Fibre. Hum aapki kya madad kar sakte hain?
        Customer: Hello, Neha Kulkarni, Pune se. Kal shaam se internet bilkul band hai.
        Support: Sorry ma'am. Router pe kaunsi light jal rahi hai?
        Customer: Laal wali. Do baar restart bhi kar chuki hoon, kuch nahi hua.
        Support: Ji, humein bhi line mein signal nahi dikh raha. Technician bhejna padega.
        Customer: Jaldi bhejiye na, main ghar se kaam karti hoon.
        Support: Aaj shaam ko chalega?
        Customer: Aaj nahi, meetings hain. Kal subah gyarah baje ke baad.
        Support: Theek hai, kal gyarah baje ke baad technician aayega.
        Customer: Aur aane se pehle phone kar de, gate band rehta hai.
        Support: Ji, note kar liya. Dhanyavaad.
    """),
    # Rohit Banerjee: moves house. His things move a day before the internet does.
    "+919100000002": script("""
        Support: Namaste, Sandbox Fibre. Hum aapki kya madad kar sakte hain?
        Customer: Hi, main Rohit Banerjee, Kolkata se. Hum ghar shift kar rahe hain.
        Support: Ji sir. To internet bhi naye ghar mein chahiye?
        Customer: Haan. Saamaan Saturday ko jayega, internet Sunday ko laga dijiye.
        Support: Theek hai, Sunday. Naya address bata dijiye?
        Customer: Flat five B, Lake View Apartments, Salt Lake.
        Support: Dhanyavaad. Plan wahi rakhna hai?
        Customer: Haan, wahi plan. TV box bhi saath mein shift hoga na?
        Support: Ji, dono shift ho jayenge. Sunday ko technician aayega.
        Customer: Shifting ka paisa lagta hai kya?
        Support: Yeh hum check karke aapko message kar denge.
        Customer: Theek hai, thank you.
    """),
    # Ananya Reddy: slow internet turns out to be a small plan. She considers the biggest one.
    "+919100000003": script("""
        Support: Namaste, Sandbox Fibre. Hum aapki kya madad kar sakte hain?
        Customer: Hello, Ananya Reddy, Hyderabad se. Raat ko internet bahut slow ho jata hai.
        Support: Ji. Ghar mein kitne log use karte hain?
        Customer: Paanch log hain, sab video dekhte hain. Shayad plan hi chhota hai.
        Support: Abhi pachas Mbps ka plan hai. Teen sau Mbps nau sau ninyanve rupaye mein hai.
        Customer: Aur ek Gbps wala?
        Support: Woh unnees sau ninyanve rupaye ka hai.
        Customer: Nahi, woh mehenga hai. Teen sau wala kar dijiye.
        Support: Theek hai. Kab se shuru karein?
        Customer: Monday se kar dijiye.
        Support: Ji, Monday se teen sau Mbps. Router wahi chalega.
        Customer: Perfect, thank you.
    """),
    # Vikram Chauhan: paid, but still switched off. He is driving, so he can't look anything up.
    "+919100000004": script("""
        Support: Namaste, Sandbox Fibre. Hum aapki kya madad kar sakte hain?
        Customer: Vikram Chauhan, Jaipur se. Bill bhar diya hai, phir bhi internet band hai.
        Support: Sorry sir. Payment kab kiya tha?
        Customer: Kal raat ko, UPI se.
        Support: Humein payment abhi dikh nahi raha. Transaction number hai aapke paas?
        Customer: Abhi nahi, main gaadi chala raha hoon. Ghar jaake bhej dunga.
        Support: Theek hai. Hum billing team se check karte hain.
        Customer: Aaj hi chalu karwa do, bachchon ki online class hai.
        Support: Ji, hum aaj aapko call karke batate hain. Kis time theek rahega?
        Customer: Shaam ko chhe baje ke baad.
        Support: Theek hai, aaj chhe baje ke baad call karenge.
    """),
    # A new number: Farida Sheikh on her son's phone. It may be solved without a technician.
    "+919100000099": script("""
        Support: Namaste, Sandbox Fibre. Yeh number record mein nahi hai. Connection number hai?
        Customer: Haan, IN 2005. Farida Sheikh ke naam se. Yeh mere bete ka phone hai.
        Support: Ji, mil gaya. Bataiye.
        Customer: WiFi hall mein theek chalta hai, lekin bedroom mein aata hi nahi.
        Support: Router kahan rakha hai?
        Customer: Hall mein, TV ke peeche.
        Support: Usko TV ke peeche se nikaal ke upar rakhiye. Usse signal better hoga.
        Customer: Accha, aaj karti hoon. Usse nahi hua to?
        Support: To hum ek repeater laga denge. Kal call karke poochh lein?
        Customer: Haan, kal dopahar baarah baje ke baad.
        Support: Ji, kal baarah baje ke baad. Dhanyavaad.
    """),
}

VOICES: dict[str | None, Actor] = {
    "+919100000001": Actor("Aoede", "stressed but polite, fast natural Hinglish, on the phone"),
    "+919100000002": Actor("Fenrir", "relaxed and organised, natural Hinglish, on the phone"),
    "+919100000003": Actor("Zephyr", "bright and curious, natural Hinglish, on the phone"),
    "+919100000004": Actor("Orus", "annoyed, driving a car, casual Hinglish, on the phone"),
    "+919100000099": Actor("Gacrux", "friendly older woman, slow Hinglish, on the phone"),
}
