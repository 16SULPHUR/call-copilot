"""Turns passwords into something that is safe to store.

Why: if somebody ever steals the database, they must not get the passwords. So we only store a
"hash", a result that can't be turned back. To check a password, we calculate it again and compare.

How: Argon2 is made for exactly this. It needs a lot of memory on purpose. For one person signing in
it takes a tenth of a second. For somebody who tries a billion passwords, it takes years. It also
adds a random "salt" to each password. So two people with the same password have different hashes,
and nobody can calculate the hashes of common passwords in advance.
"""

import asyncio
import secrets
from concurrent.futures import ThreadPoolExecutor

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError

SHORTEST = 10  # length beats rules like "one capital and one symbol", which lead to "Password1!"
LONGEST = 200  # so nobody keeps us busy with a novel

# 46 MB of memory, once over. OWASP, which publishes security advice for the web, recommends this.
_argon2 = PasswordHasher(memory_cost=47104, time_cost=1, parallelism=1)
# Somebody else's, for an email that has no account. No password fits, because nobody knows it.
_NOBODY = _argon2.hash(secrets.token_urlsafe())
# The work is done beside everything else, or every call would stutter while someone signs in. At
# most four at once: a crowd at the sign-in page may have to wait, but can't fill the memory.
_workers = ThreadPoolExecutor(max_workers=4, thread_name_prefix="passwords")


async def hash_password(password: str) -> str:
    return await asyncio.get_running_loop().run_in_executor(_workers, _argon2.hash, password)


async def is_right(password: str, saved: str | None) -> bool:
    """Compare with a saved hash. Takes equally long when there is none.

    Otherwise a quick "no" would tell a stranger that there is no account with that email.
    """

    def compare() -> bool:
        try:
            return _argon2.verify(saved or _NOBODY, password) and saved is not None
        except VerifyMismatchError:
            return False

    return await asyncio.get_running_loop().run_in_executor(_workers, compare)


def temporary_password() -> str:
    """For a new colleague, who has to replace it. No letters that look alike, such as l and 1."""
    letters = "abcdefghjkmnpqrstuvwxyz23456789"
    return "-".join("".join(secrets.choice(letters) for _ in range(4)) for _ in range(4))
