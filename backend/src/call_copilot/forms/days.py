"""Did somebody really name this day?

Why: in our exam the AI kept guessing. Sunita says "in the evening, after five" without a day, and
it filled in tomorrow. Asking it not to guess helped, but not always. A wrong day means that nobody
calls when the customer waits. So this check is code: no day in the conversation, none in the form.

How: look for the words people use for days, in English, in Hindi written with English letters, and
in Hindi letters, because the live transcript uses those.
"""

import re
from datetime import date

from call_copilot.forms.words import words_of

# Days that count from today. "Kal" is also yesterday, and "parson" the day before that. But a form
# only accepts days that are still to come, so here they can only mean these.
_FROM_TODAY = {
    0: "aaj today tonight आज",
    1: "kal tomorrow कल",
    2: "parso parson parsu परसों परसो",
}
_WEEKDAYS = {
    0: "monday mon somvar somwar somvaar somwaar सोमवार मंडे",
    1: "tuesday tue mangalvar mangalwar mangalvaar mangalwaar मंगलवार मंगल ट्यूसडे",
    2: "wednesday wed budhvar budhwar budhvaar budhwaar बुधवार बुध वेडनेसडे",
    3: "thursday thu guruvar guruwar guruvaar guruwaar brihaspativar गुरुवार गुरूवार थर्सडे",
    4: "friday fri shukravar shukrawar shukravaar shukrawaar शुक्रवार फ्राइडे",
    5: "saturday sat shanivar shaniwar shanivaar shaniwaar शनिवार सैटरडे",
    6: "sunday sun ravivar raviwar ravivaar raviwaar itvar itwar itwaar रविवार इतवार संडे",
}
# These speak of a day without saying exactly which. Then we can't check the AI's arithmetic, and
# trust it. The person sees the words next to the value.
_VAGUE = set(
    "ghante ghanta hour hours din dino day days tareekh tarikh date "
    "week weeks hafte hafta weekend month mahine "
    "january february march april may june july august september october november december "
    "jan feb mar apr jun jul aug sep sept oct nov dec "
    "घंटे घंटा दिन दिनों तारीख हफ्ते हफ़्ते हफ्ता सप्ताह महीने".split()
)
_TIME = re.compile(r"\b\d{1,2}( \d{2})? (baje|am|pm|o clock|बजे)\b")
_DAY_NUMBER = re.compile(r"\b(\d{1,2})(?:st|nd|rd|th)?\b")


def names_day(text: str, day: date, today: date) -> bool:
    """Whether these words can mean `day`."""
    plain = words_of(text)
    words = set(plain.split())
    if words & set(_FROM_TODAY.get((day - today).days, "").split()):
        return True
    if words & set(_WEEKDAYS[day.weekday()].split()):
        return True
    # "5 baje" is a time. A number that is left after taking those out may be a date, as in "20 ko".
    numbers = _DAY_NUMBER.findall(_TIME.sub(" ", plain))
    return bool(words & _VAGUE) or str(day.day) in numbers
