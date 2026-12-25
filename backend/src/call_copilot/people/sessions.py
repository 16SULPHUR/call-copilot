"""Signing in and out, and finding out who is asking.

How it works: after signing in, the browser gets a cookie with a long random secret. It sends the
cookie along with every request, and we look up whose it is. So the password travels only once.

Why not a "JWT", a signed ticket that needs no lookup: it stays valid until it runs out. Here an
admin can switch somebody off, and the next click already fails.
"""

import hashlib
import logging
import secrets
from datetime import UTC, datetime, timedelta

from pydantic import BaseModel, ConfigDict
from sqlalchemy import delete, func, select

from call_copilot.database import Database
from call_copilot.errors import BadValueError, ConflictError
from call_copilot.people.passwords import LONGEST, SHORTEST, hash_password, is_right
from call_copilot.people.tables import PersonRow, Role, SessionRow, WorkspaceRow
from call_copilot.people.throttle import Throttle

log = logging.getLogger(__name__)

TEAM_SESSION = timedelta(days=7)
WRONG = "That email and password don't belong together. Check both and try again."
SLOW_DOWN = "Too many tries. Wait 15 minutes, or ask an admin for a new password."


class Person(BaseModel):
    """Whoever is signed in. Never contains the password's hash."""

    model_config = ConfigDict(from_attributes=True, frozen=True)

    id: int
    workspace_id: int
    name: str
    email: str | None
    role: Role
    must_change_password: bool
    company: str = "appliances"  # which sample company their workspace started as

    @property
    def is_visitor(self) -> bool:
        return self.role is Role.VISITOR

    @property
    def sees_everyone(self) -> bool:
        """A visitor's workspace is all theirs, so there they may look at everything, too."""
        return self.role is not Role.SUPPORT


class NotSignedInError(Exception):
    """The secret is missing, wrong or too old."""


class Sessions:
    def __init__(self, database: Database) -> None:
        self._database = database
        # Two limits. The first protects one account. The second stops somebody who tries one common
        # password on many accounts. Neither locks an account for its owner, who is somewhere else.
        self._per_account = Throttle(5, 15, SLOW_DOWN)
        self._per_address = Throttle(30, 15, SLOW_DOWN)

    async def sign_in(self, email: str, password: str, address: str) -> str:
        """Returns the secret for the cookie. `address` is where the request came from."""
        email = email.strip().lower()
        account = f"{address} {email}"
        self._per_account.check(account)
        self._per_address.check(address)
        # Count before checking. Otherwise a hundred tries at the same moment would all get through.
        self._per_account.count(account)
        self._per_address.count(address)
        async with self._database.session() as session:
            row = await session.scalar(select(PersonRow).where(PersonRow.email == email))
        # The same message for every reason. Which emails have an account is nobody's business.
        if not await is_right(password, row.password_hash if row else None):
            log.info("sign-in refused: wrong email or password")
            raise BadValueError(WRONG)
        if row is None or not row.active:
            log.info("sign-in refused: person %s is switched off", row and row.id)
            raise BadValueError(WRONG)
        self._per_account.forget(account)
        log.info("person %s signed in", row.id)
        return await self.open(row.id, TEAM_SESSION)

    async def open(self, person_id: int, length: timedelta) -> str:
        secret = secrets.token_urlsafe(32)
        async with self._database.begin() as session:
            session.add(
                SessionRow(
                    fingerprint=_fingerprint(secret),
                    person_id=person_id,
                    expires_at=datetime.now(UTC) + length,
                )
            )
        return secret

    async def who(self, secret: str | None) -> Person:
        """Runs for every request, so an account that is switched off stops working at once."""
        query = (
            select(PersonRow, WorkspaceRow.company)
            .join(SessionRow, SessionRow.person_id == PersonRow.id)
            .join(WorkspaceRow, WorkspaceRow.id == PersonRow.workspace_id)
            .where(
                SessionRow.fingerprint == _fingerprint(secret or ""),
                SessionRow.expires_at > func.now(),
                PersonRow.active,
                WorkspaceRow.expires_at.is_(None) | (WorkspaceRow.expires_at > func.now()),
            )
        )
        async with self._database.session() as session:
            found = (await session.execute(query)).first() if secret else None
        if found is None:
            raise NotSignedInError
        row, company = found
        return Person.model_validate(row).model_copy(update={"company": company})

    async def close(self, secret: str) -> None:
        async with self._database.begin() as session:
            row = await session.get(SessionRow, _fingerprint(secret))
            if row is None:
                return
            person = await session.get_one(PersonRow, row.person_id)
            await session.delete(row)
            if person.role is Role.VISITOR:
                # Nobody can come back to this demo. It is thrown away soon, see visitors.py.
                workspace = await session.get_one(WorkspaceRow, person.workspace_id)
                workspace.expires_at = datetime.now(UTC)

    async def change_password(self, person: Person, current: str, new: str) -> str:
        """Ends every session of this person, and returns the secret for a new one.

        If somebody else knew the old password, they are out now.
        """
        key = f"password {person.id}"
        self._per_account.check(key)
        self._per_account.count(key)
        async with self._database.session() as session:
            row = await session.get_one(PersonRow, person.id)
        if row.password_hash is None:
            raise ConflictError("The demo has no password.")
        if not await is_right(current, row.password_hash):
            raise BadValueError("The current password isn't right.")
        if new == current:
            raise BadValueError("Choose a password that is different from the current one.")
        await self.set_password(person.id, check_new(new), temporary=False)
        self._per_account.forget(key)
        log.info("person %s changed their password", person.id)
        return await self.open(person.id, TEAM_SESSION)

    async def set_password(self, person_id: int, password: str, temporary: bool) -> None:
        hashed = await hash_password(password)
        async with self._database.begin() as session:
            row = await session.get_one(PersonRow, person_id)
            row.password_hash, row.must_change_password = hashed, temporary
            await session.execute(delete(SessionRow).where(SessionRow.person_id == person_id))


def check_new(password: str) -> str:
    if not SHORTEST <= len(password) <= LONGEST:
        raise BadValueError(f"A password needs at least {SHORTEST} characters.")
    if len(set(password)) < 5:
        raise BadValueError("That password is too easy to guess. Three random words work well.")
    return password


def _fingerprint(secret: str) -> str:
    # A fast hash is enough here. The secret is random and long, so nobody can guess it.
    return hashlib.sha256(secret.encode()).hexdigest()
