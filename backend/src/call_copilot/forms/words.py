"""Makes two pieces of text comparable, so that capitals and punctuation don't matter."""

import unicodedata


def words_of(text: str) -> str:
    """Only the words, with one space between them. Works for Hindi letters as well.

    The usual pattern for a word, \\w+, drops the vowel signs of Hindi: "नहीं" would become "नह".
    So keep every letter (L), mark (M) and number (N), and turn anything else into a space.
    """
    letters = (c if unicodedata.category(c)[0] in "LMN" else " " for c in text.casefold())
    return " ".join("".join(letters).split())
