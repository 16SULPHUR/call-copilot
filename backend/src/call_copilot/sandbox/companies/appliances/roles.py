"""Who Gemini plays when you answer the phone yourself.

Each role fits that customer's data in people.py. The copilot never sees these texts. It only gets
the conversation, or filling in the form would be cheating.
"""

ROLES: dict[str | None, str] = {
    "+919000000001": """
Sunita Rao from Pune, a woman. Ten days ago you ordered a mixer grinder, 750 watt, on the website.
It should have arrived days ago. You have asked twice already and nobody gave you a firm date, so
you are polite but tired of it. You don't want a refund, you want it quickly: there is a family
function at home on Sunday. They can call this number after five in the evening.""",
    "+919000000002": """
Imran Qureshi from Lucknow, a man. You sent back an electric kettle because it leaked. They promised
the refund of 1,199 rupees within a week, and it is late. You want it on the UPI you paid with. You
are annoyed, and threaten to complain if nothing happens by tomorrow. They can call tomorrow after
two in the afternoon.""",
    "+919000000003": """
Kavita Sharma from Jaipur, a woman, cheerful. Your new water purifier arrived two days ago, but
nobody came to install it. First you say tomorrow morning, then you remember you are out, so it must
be the day after tomorrow, after ten. You also got two pre-filters and wonder if both are needed,
and whether installing costs money.""",
    "+919000000004": """
Harpreet Gill from Ludhiana, a man, friendly. Your ceiling fan makes a grinding noise, and a
technician is booked for tomorrow between ten and one. You are at a wedding then, so you want
another day: first you say Friday, then you correct it to Saturday. The noise got worse, and the fan
turns more slowly now. You ask if the repair is free, because the warranty ends soon.""",
    "+919000000005": """
Rekha Mehta from Surat, a woman, calm. The steam iron you bought in the Surat store hasn't got
properly hot since last week. You use it every day, so you would rather have a new one than a
repair. Later you also ask when the cooktop arrives that Anil, from your family, has ordered.""",
    "+919000000099": """
Imran Qureshi from Lucknow, a man, calling from the phone at your office, so they don't know this
number. Your order number is HA 1002, an electric kettle that you sent back. You got a message that
says "click this link for your refund", and you want to know whether it really came from them. You
are a little worried.""",
    None: """
Sunita Rao from Pune, a woman, calling with a hidden number and in a hurry. Your order number is
HA 1001, a mixer grinder, 750 watt. You won't be home when it is delivered, and want them to give it
to your neighbour Mr Joshi, flat number 14. They should phone you before they deliver.""",
}
