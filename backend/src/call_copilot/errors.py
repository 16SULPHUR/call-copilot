"""What can go wrong in a way that a person can do something about.

The message of each is written for the person at the screen. app.py turns them into web replies, so
everything else can simply raise them.
"""


class NotFoundError(Exception):
    """There is no such thing, or it isn't yours to see."""


class ConflictError(Exception):
    """That can't be done right now, for example ending a call that has already ended."""


class BadValueError(Exception):
    """What somebody entered can't be used."""
