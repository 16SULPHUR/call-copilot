"""Encrypts the keys that companies give us for their own systems.

Why: with such a key you can read a company's customers. If they were in the database as plain text,
then everybody with a copy of the database would have them all, for example from an old backup.

How: what we save can only be read with one more key, `COPILOT_SECRET_KEY`, and that is never in the
database. A thief would need both. The method is AES-GCM. It is a standard one, and it also notices
if somebody changed what was saved.
"""

import base64
import json
import os

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

type Keys = dict[str, str]

KEY_BYTES = 32
ONCE_BYTES = 12


class UnreadableError(Exception):
    """Saved with another key, or changed since."""


def new_secret_key() -> str:
    """As text, so that it fits on one line of a settings file."""
    return base64.urlsafe_b64encode(os.urandom(KEY_BYTES)).decode()


class Safe:
    def __init__(self, secret_key: str) -> None:
        self._cipher = AESGCM(base64.urlsafe_b64decode(secret_key))

    def lock(self, keys: Keys, whose: str) -> bytes:
        """`whose` is a label, and `unlock` only works with the same one.

        It stops somebody who can write to our database from copying one company's row to another
        company, to use its keys there.
        """
        # The same content must never look the same twice, so a random number goes in as well. It
        # is no secret, and it is saved in front.
        once = os.urandom(ONCE_BYTES)
        return once + self._cipher.encrypt(once, json.dumps(keys).encode(), whose.encode())

    def unlock(self, locked: bytes, whose: str) -> Keys:
        once, content = locked[:ONCE_BYTES], locked[ONCE_BYTES:]
        try:
            keys: Keys = json.loads(self._cipher.decrypt(once, content, whose.encode()))
        except (InvalidTag, ValueError):
            raise UnreadableError from None
        return keys
