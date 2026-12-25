"""Makes phone numbers comparable.

Why: the same phone can arrive as "+91 90000 00001", "09000000001" or "9000000001". Compared as text
they are all different, and we would fail to recognise the caller.

How: every number is turned into one standard form, called E.164: a plus sign, the country, then the
number, with nothing in between. For example +919000000001. The company's data uses it too.
"""

import phonenumbers


def standard(raw: str | None, country: str) -> str | None:
    """The E.164 form, or None if there is no usable number.

    `country` is only used when the number doesn't start with a country code itself.
    """
    if not raw:
        return None
    try:
        number = phonenumbers.parse(raw, country)
    except phonenumbers.NumberParseException:
        return None  # not a phone number at all, such as "anonymous"
    if not phonenumbers.is_possible_number(number):
        return None  # too short or too long
    return phonenumbers.format_number(number, phonenumbers.PhoneNumberFormat.E164)


def national(e164: str) -> str:
    """Without the country: "+919000000001" becomes "9000000001"."""
    return phonenumbers.national_significant_number(phonenumbers.parse(e164, None))


def readable(e164: str) -> str:
    """The same number with spaces, so it is easy to read aloud."""
    number = phonenumbers.parse(e164, None)
    return phonenumbers.format_number(number, phonenumbers.PhoneNumberFormat.INTERNATIONAL)
