"""Which store and which help desk each company works with, and how an admin changes that.

Everybody of one company shares the same open connections. They are opened when the first of them
arrives, and replaced when an admin connects something else.
"""

import asyncio
import logging
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime

from pydantic import BaseModel
from sqlalchemy import delete, select

from call_copilot.calls.tables import CallRow, CallStatus
from call_copilot.company.store import Companies
from call_copilot.connections.safe import Safe, UnreadableError
from call_copilot.connections.service import HelpDeskLink, Input, Link, Service, StoreLink
from call_copilot.connections.tables import ConnectionRow, Kind
from call_copilot.database import Database
from call_copilot.directory import CompanyDirectory, CompanyDownError, HelpDesk, KeysRefusedError
from call_copilot.errors import BadValueError, ConflictError, NotFoundError
from call_copilot.people.sessions import Person
from call_copilot.people.tables import TEAM, PersonRow
from call_copilot.sandbox.directory import SandboxDirectory
from call_copilot.sandbox.helpdesk import SandboxHelpDesk

log = logging.getLogger(__name__)

NOWHERE_TO_SAVE = (
    "Keys can't be saved yet. The person who runs the backend has to make a secret key."
)
UNREADABLE = "The saved keys can't be read. The person who runs the backend has to look at this."


@dataclass(frozen=True)
class FromSettings:
    """A connection of the first team that was set up in backend/.env and not on the page."""

    service: type[Service]
    link: Link


@dataclass
class Opened:
    links: dict[Kind, Link]
    directory: CompanyDirectory


class Now(BaseModel):
    """What is connected. Never the keys, not even a part of them."""

    service: str
    name: str
    account: str | None  # None: set up in backend/.env, so nobody has asked yet
    since: datetime | None
    by: str | None


class Offer(BaseModel):
    """A service in the words of the Connections page. See `Service`."""

    key: str
    name: str
    about: str
    address: str
    steps: list[str]
    allow: str
    inputs: list[Input]
    why_not: str | None  # why this company can't use it


class Choice(BaseModel):
    kind: Kind
    now: Now | None  # None: our own tables
    falls_back_to: str | None  # what is used after disconnecting, if that isn't our own tables
    offers: list[Offer]


class ConnectionsPage(BaseModel):
    can_save: bool
    choices: list[Choice]


class Check(BaseModel):
    works: bool
    message: str


class Connections:
    def __init__(
        self,
        database: Database,
        companies: Companies,
        safe: Safe | None,
        services: Sequence[Service],
        ours: Sequence[FromSettings] = (),
    ) -> None:
        """`safe` is None when there is no secret key. Then nothing can be saved here."""
        self._database = database
        self._companies = companies
        self._safe = safe
        self._services = {service.key: service for service in services}
        self._ours = {its.service.kind: its for its in ours}
        self._opened: dict[int, Opened] = {}
        self._replaced: list[Link] = []
        # Only one at a time reads or changes what is connected. Otherwise somebody who arrives
        # during a change could open the old connection again, and everybody would go on using it.
        self._changing = asyncio.Lock()

    # ---------- For the people who take calls ----------

    async def directory(self, workspace_id: int) -> CompanyDirectory:
        return (await self._open(workspace_id)).directory

    async def link(self, workspace_id: int, kind: Kind) -> Link | None:
        return (await self._open(workspace_id)).links.get(kind)

    @property
    def services(self) -> list[Service]:
        return list(self._services.values())

    async def used_by(self, workspace_id: int) -> list[Service]:
        """The systems that this company has connected."""
        choices = (await self.page(workspace_id)).choices
        return [self._services[choice.now.service] for choice in choices if choice.now]

    async def any_link(self, service: Service) -> Link | None:
        """An open connection to any account at this service. See previews.py for what it is for."""
        for its in self._ours.values():
            if its.service.key == service.key:
                return its.link
        query = select(ConnectionRow.workspace_id).where(ConnectionRow.service == service.key)
        async with self._database.session() as session:
            workspace_id = await session.scalar(query.order_by(ConnectionRow.workspace_id).limit(1))
        return await self.link(workspace_id, service.kind) if workspace_id else None

    async def close(self) -> None:
        links = [link for opened in self._opened.values() for link in opened.links.values()]
        for link in {*links, *self._replaced, *(its.link for its in self._ours.values())}:
            await link.close()
        self._opened.clear()
        self._replaced.clear()

    async def _open(self, workspace_id: int) -> Opened:
        async with self._changing:
            if workspace_id not in self._opened:
                self._opened[workspace_id] = await self._open_all(workspace_id)
            return self._opened[workspace_id]

    async def _open_all(self, workspace_id: int) -> Opened:
        links = {its.service.kind: its.link for its in self._of_settings(workspace_id)}
        rows = select(ConnectionRow).where(ConnectionRow.workspace_id == workspace_id)
        async with self._database.session() as session:
            for row in await session.scalars(rows):
                try:
                    links[row.kind] = self._open_one(row)
                except UnreadableError:
                    # Our own made-up customers instead would be worse than an error: somebody
                    # could believe that they are real. `serve` looks for this before it starts.
                    log.error("the saved keys of workspace %s can't be read", workspace_id)
                    raise CompanyDownError(UNREADABLE) from None
        store, desk = links.get(Kind.STORE), links.get(Kind.HELP_DESK)
        help_desk: HelpDesk = SandboxHelpDesk(self._database, workspace_id)
        if isinstance(desk, HelpDeskLink):
            help_desk = desk.help_desk
        if isinstance(store, StoreLink):
            return Opened(links, store.directory(help_desk))
        return Opened(links, SandboxDirectory(self._database, workspace_id, help_desk))

    def _open_one(self, row: ConnectionRow) -> Link:
        service = self._services.get(row.service)
        if self._safe is None or service is None:
            raise UnreadableError
        return service.open(self._safe.unlock(row.keys, _label(row)), row.workspace_id)

    def _of_settings(self, workspace_id: int) -> list[FromSettings]:
        return list(self._ours.values()) if workspace_id == TEAM else []

    # ---------- For the admin ----------

    async def page(self, workspace_id: int) -> ConnectionsPage:
        profile = (await self._companies.of(workspace_id).saved()).profile
        query = (
            select(ConnectionRow, PersonRow.name)
            .outerjoin(PersonRow, PersonRow.id == ConnectionRow.connected_by)
            .where(ConnectionRow.workspace_id == workspace_id)
        )
        async with self._database.session() as session:
            saved = {row.kind: (row, by) for row, by in await session.execute(query)}
        ours = {its.service.kind: its.service for its in self._of_settings(workspace_id)}

        def now(kind: Kind) -> Now | None:
            if kind in saved:
                row, by = saved[kind]
                return Now(
                    service=row.service,
                    name=self._services[row.service].name,
                    account=row.account,
                    since=row.connected_at,
                    by=by,
                )
            if kind in ours:
                service = ours[kind]
                return Now(
                    service=service.key, name=service.name, account=None, since=None, by=None
                )
            return None

        return ConnectionsPage(
            can_save=self._safe is not None,
            choices=[
                Choice(
                    kind=kind,
                    now=now(kind),
                    falls_back_to=ours[kind].name if kind in ours else None,
                    offers=[
                        Offer(
                            key=service.key,
                            name=service.name,
                            about=service.about,
                            address=service.address,
                            steps=list(service.steps),
                            allow=service.allow,
                            inputs=list(service.inputs),
                            why_not=None if service.fits(profile) else service.not_for_you,
                        )
                        for service in self._services.values()
                        if service.kind is kind
                    ],
                )
                for kind in Kind
            ],
        )

    async def connect(self, admin: Person, key: str, typed: dict[str, str]) -> None:
        service = self._services.get(key)
        if service is None:
            raise NotFoundError("There is no such service.")
        if self._safe is None:
            raise ConflictError(NOWHERE_TO_SAVE)
        workspace = admin.workspace_id
        if not service.fits((await self._companies.of(workspace).saved()).profile):
            raise ConflictError(f"{service.name} doesn't fit what your company does.")
        await self._nobody_is_on_the_phone(workspace)
        try:
            connected = await service.connect(service.read(typed))
        except KeysRefusedError:
            raise BadValueError(
                f"{service.name} doesn't accept this. Check that you copied all of it."
            ) from None
        row = ConnectionRow(
            workspace_id=workspace,
            kind=service.kind,
            service=service.key,
            account=connected.account[:200],
            connected_at=datetime.now(UTC),
            connected_by=admin.id,
        )
        row.keys = self._safe.lock(connected.keys, _label(row))
        async with self._changing:
            await self._nobody_is_on_the_phone(workspace)  # asking the service took a moment
            async with self._database.begin() as session:
                await session.merge(row)  # adds it, or replaces the one of the same kind
            self._let_go(workspace)
        log.info("workspace %s connected %s", workspace, service.key)

    async def disconnect(self, admin: Person, kind: Kind) -> None:
        workspace = admin.workspace_id
        async with self._changing:
            await self._nobody_is_on_the_phone(workspace)
            gone = (
                delete(ConnectionRow)
                .where(ConnectionRow.workspace_id == workspace, ConnectionRow.kind == kind)
                .returning(ConnectionRow.service)
            )
            async with self._database.begin() as session:
                service = await session.scalar(gone)
            if service is None:
                raise NotFoundError("Nothing is connected here that you could disconnect.")
            self._let_go(workspace)
        log.info("workspace %s disconnected %s", workspace, service)

    async def check(self, workspace_id: int, kind: Kind) -> Check:
        link = await self.link(workspace_id, kind)
        if link is None:
            raise NotFoundError("Nothing is connected here.")
        try:
            return Check(works=True, message=f"It works: {await link.account()}.")
        except CompanyDownError as error:
            return Check(works=False, message=str(error))

    async def _nobody_is_on_the_phone(self, workspace_id: int) -> None:
        """During a call, the screen, the AI and the form all work with the same customer. If the
        system behind them changed, the form could end up with somebody else."""
        busy = (
            select(PersonRow.name)
            .join(CallRow, CallRow.person_id == PersonRow.id)
            .where(PersonRow.workspace_id == workspace_id, CallRow.status != CallStatus.ENDED)
            .limit(1)
        )
        async with self._database.session() as session:
            if name := await session.scalar(busy):
                raise ConflictError(f"{name} is on the phone. Do this when the call is over.")

    def _let_go(self, workspace_id: int) -> None:
        """The next person to arrive opens the new connections.

        The old ones stay open for now, because somebody's page may still be waiting for an answer
        from them. An unused one costs next to nothing.
        """
        ours = {id(its.link) for its in self._ours.values()}
        if opened := self._opened.pop(workspace_id, None):
            self._replaced += [link for link in opened.links.values() if id(link) not in ours]


async def unreadable(database: Database, safe: Safe | None) -> list[tuple[int, Kind]]:
    """The connections whose keys can't be read, because the secret key is gone or another one."""
    found: list[tuple[int, Kind]] = []
    async with database.session() as session:
        for row in await session.scalars(select(ConnectionRow)):
            try:
                if safe is None:
                    raise UnreadableError
                safe.unlock(row.keys, _label(row))
            except UnreadableError:
                found.append((row.workspace_id, row.kind))
    return found


async def forget(database: Database, connections: list[tuple[int, Kind]]) -> None:
    async with database.begin() as session:
        for workspace_id, kind in connections:
            await session.execute(
                delete(ConnectionRow).where(
                    ConnectionRow.workspace_id == workspace_id, ConnectionRow.kind == kind
                )
            )


def _label(row: ConnectionRow) -> str:
    """See `Safe.lock`."""
    return f"{row.workspace_id} {row.kind.value} {row.service}"
