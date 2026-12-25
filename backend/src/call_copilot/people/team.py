"""The team: what an admin can do, and how the very first account is made."""

import logging
import re
from datetime import UTC, datetime

from pydantic import BaseModel, ConfigDict
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError

from call_copilot.calls.tables import CallRow, CallStatus
from call_copilot.database import Database
from call_copilot.errors import BadValueError, ConflictError, NotFoundError
from call_copilot.people.passwords import hash_password, temporary_password
from call_copilot.people.sessions import Person, Sessions, check_new
from call_copilot.people.tables import PersonRow, Role, SessionRow, WorkspaceRow

log = logging.getLogger(__name__)


class Colleague(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    email: str | None
    role: Role
    active: bool
    must_change_password: bool  # hasn't signed in with their own password yet
    created_at: datetime
    calls: int = 0  # answered so far


class NewPassword(BaseModel):
    """Shown to the admin once. We only keep the hash, so nobody can look it up later."""

    person_id: int
    password: str


class Team:
    def __init__(self, database: Database, sessions: Sessions) -> None:
        self._database = database
        self._sessions = sessions

    async def everyone(self, admin: Person) -> list[Colleague]:
        answered = (
            select(func.count())
            .where(CallRow.person_id == PersonRow.id, CallRow.answered_at.is_not(None))
            .scalar_subquery()
        )
        query = (
            select(PersonRow, answered)
            .where(PersonRow.workspace_id == admin.workspace_id, PersonRow.email.is_not(None))
            .order_by(PersonRow.active.desc(), PersonRow.name)
        )
        async with self._database.session() as session:
            return [
                Colleague.model_validate(row).model_copy(update={"calls": calls})
                for row, calls in await session.execute(query)
            ]

    async def has_admin(self) -> bool:
        admin = select(PersonRow.id).where(PersonRow.role == Role.ADMIN, PersonRow.active).limit(1)
        async with self._database.session() as session:
            return await session.scalar(admin) is not None

    async def invite(self, admin: Person, name: str, email: str, role: Role) -> NewPassword:
        """There is no invitation by email. The admin passes the temporary password on."""
        person_id = await self.add(admin.workspace_id, name, email, role)
        return await self._new_password(admin.workspace_id, person_id)

    async def add(
        self, workspace_id: int, name: str, email: str, role: Role, password: str | None = None
    ) -> int:
        name, email = " ".join(name.split()), email.strip().lower()
        if not name:
            raise BadValueError("Fill in a name.")
        # Only a sanity check. Whether an address really exists, only sending something can tell.
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
            raise BadValueError("That doesn't look like an email address.")
        if role is Role.VISITOR:
            raise BadValueError("Choose admin or support person.")
        row = PersonRow(
            workspace_id=workspace_id,
            name=name,
            email=email,
            password_hash=await hash_password(password) if password else None,
            role=role,
            created_at=datetime.now(UTC),
        )
        try:
            async with self._database.begin() as session:
                session.add(row)
        except IntegrityError:
            raise ConflictError("Someone with this email already has an account.") from None
        log.info("person %s was added as %s", row.id, role)
        return row.id

    async def workspace_of(self, company: str) -> int | None:
        """The id of the team that looks after this company, if there is one."""
        first = (
            select(WorkspaceRow.id)
            .where(WorkspaceRow.company == company, WorkspaceRow.expires_at.is_(None))
            .order_by(WorkspaceRow.id)
            .limit(1)
        )
        async with self._database.session() as session:
            return await session.scalar(first)

    async def make_admin(self, workspace_id: int, name: str, email: str, password: str) -> None:
        """For the command `add-admin`. It also helps an admin who forgot their password."""
        check_new(password)
        with_email = select(PersonRow).where(PersonRow.email == email.strip().lower())
        async with self._database.session() as session:
            known = await session.scalar(with_email)
        if known is None:
            await self.add(workspace_id, name, email, Role.ADMIN, password)
            return
        if known.workspace_id != workspace_id:
            raise ConflictError("This email already belongs to an account at another company.")
        await self._sessions.set_password(known.id, password, temporary=False)
        async with self._database.begin() as session:
            row = await session.get_one(PersonRow, known.id)
            row.role, row.active = Role.ADMIN, True

    async def reset_password(self, admin: Person, person_id: int) -> NewPassword:
        """Also ends the person's sessions. They choose their own password at the next sign-in."""
        if person_id == admin.id:
            raise ConflictError("Change your own password on the account page.")
        return await self._new_password(admin.workspace_id, person_id)

    async def _new_password(self, workspace_id: int, person_id: int) -> NewPassword:
        await self._find(workspace_id, person_id)
        password = temporary_password()
        await self._sessions.set_password(person_id, password, temporary=True)
        log.info("person %s got a temporary password", person_id)
        return NewPassword(person_id=person_id, password=password)

    async def change(self, admin: Person, person_id: int, role: Role, active: bool) -> None:
        if person_id == admin.id:
            # This also means there is always at least one admin left.
            raise ConflictError("You can't change your own role or switch yourself off.")
        if role is Role.VISITOR:
            raise BadValueError("Choose admin or support person.")
        await self._find(admin.workspace_id, person_id)
        async with self._database.begin() as session:
            row = await session.get_one(PersonRow, person_id)
            row.role, row.active = role, active
            if not active:
                await session.execute(delete(SessionRow).where(SessionRow.person_id == person_id))
                # Nobody is left to hang up.
                open_call = select(CallRow).where(
                    CallRow.person_id == person_id, CallRow.status != CallStatus.ENDED
                )
                if call := await session.scalar(open_call):
                    call.status, call.ended_at = CallStatus.ENDED, datetime.now(UTC)
        log.info("person %s is now %s, active: %s", person_id, role, active)

    async def _find(self, workspace_id: int, person_id: int) -> None:
        async with self._database.session() as session:
            row = await session.get(PersonRow, person_id)
        if row is None or row.workspace_id != workspace_id:
            raise NotFoundError("There is no such person in the team.")
