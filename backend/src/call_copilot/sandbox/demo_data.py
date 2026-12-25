"""Fills the sandbox with the sample companies."""

from datetime import UTC, date, datetime
from typing import Protocol

from sqlalchemy import delete, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from call_copilot.connections.tables import ConnectionRow
from call_copilot.database import Database, Table
from call_copilot.people.tables import TEAM, PersonRow, SessionRow, WorkspaceRow
from call_copilot.sandbox.companies import COMPANIES
from call_copilot.sandbox.samples import DemoPerson
from call_copilot.sandbox.tables import ContactRow, CustomerRow, RequestRow


class DemoStore(Protocol):
    """A store that can be filled with the demo customers, such as shopify/demo_store.py."""

    async def refill(self, customers: list[CustomerRow]) -> list[int]:
        """Replace the demo customers in the store. Returns their new ids, in the same order."""
        ...


# Who may sign in, and what they have connected. Rebuilding the made-up company doesn't touch that.
KEEP = {table.__tablename__ for table in (WorkspaceRow, PersonRow, SessionRow, ConnectionRow)}


async def rebuild(database: Database, today: date, store: DemoStore | None = None) -> None:
    """Start again with fresh demo customers: in `store`, or else in our own tables.

    The store belongs to the first team. Any other team's company is always in our own tables.

    Calls, requests and earlier contact are deleted. The accounts of the team stay.
    """
    async with database.session() as session:
        found = select(WorkspaceRow.id, WorkspaceRow.company).where(
            WorkspaceRow.expires_at.is_(None)
        )
        teams = {row.id: row.company for row in await session.execute(found)}
    everyone = COMPANIES[teams.pop(TEAM)].people(today)
    people = [person for person in everyone if not (store and person.extra)]
    customers = [person.customer for person in people]
    # The store goes first. If it can't be reached, nothing has been deleted here yet.
    ids = await store.refill(customers) if store else []
    # The names come from our own table classes, never from a user, so building the text is safe.
    tables = ", ".join(
        table.fullname for table in Table.metadata.sorted_tables if table.name not in KEEP
    )
    async with database.begin() as session:
        await session.execute(text(f"TRUNCATE {tables} RESTART IDENTITY"))
        await session.execute(delete(WorkspaceRow).where(WorkspaceRow.expires_at.is_not(None)))
        await add_people(session, TEAM, people, ids)
        for workspace_id, company in teams.items():
            await add_people(session, workspace_id, COMPANIES[company].people(today))


async def open_company(database: Database, company: str, today: date) -> int:
    """A lasting workspace for another team, with this sample company in it. Returns its id."""
    async with database.begin() as session:
        workspace = WorkspaceRow(company=company, created_at=datetime.now(UTC))
        session.add(workspace)
        await session.flush()
        await add_people(session, workspace.id, COMPANIES[company].people(today))
        return workspace.id


async def add_people(
    session: AsyncSession, workspace_id: int, people: list[DemoPerson], ids: list[int] | None = None
) -> None:
    """`ids` are the customers' ids in a store. Without a store, they go into our own table."""
    if not ids:
        for person in people:
            person.customer.workspace_id = workspace_id
            session.add(person.customer)
        await session.flush()  # sends them to the database, which gives each one an id
        ids = [person.customer.id for person in people]
    for person, customer_id in zip(people, ids, strict=True):
        entries: list[RequestRow | ContactRow] = [*person.requests, *person.contacts]
        for entry in entries:
            entry.workspace_id = workspace_id
            entry.customer_id = customer_id
            session.add(entry)
