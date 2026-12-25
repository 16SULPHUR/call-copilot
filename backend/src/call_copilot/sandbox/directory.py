"""Answers the copilot's questions from the made-up company's own tables.

Used when no Shopify store is connected. The one for Shopify is shopify/directory.py.
"""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from call_copilot.database import Database
from call_copilot.directory import (
    Contact,
    Customer,
    CustomerMatch,
    NewRequest,
    Order,
    email_hint,
    tidy_order_number,
)
from call_copilot.sandbox.helpdesk import HelpDesk
from call_copilot.sandbox.tables import CustomerRow, OrderRow


class SandboxDirectory:
    """Has every method of `CustomerDirectory`, so it can be used wherever one is expected."""

    def __init__(self, database: Database) -> None:
        self._database = database
        self._help_desk = HelpDesk(database)

    async def find_by_phone(self, phone: str) -> list[CustomerMatch]:
        query = select(CustomerRow).where(CustomerRow.phone == phone).order_by(CustomerRow.name)
        async with self._database.session() as session:
            return [CustomerMatch.model_validate(row) for row in await session.scalars(query)]

    async def find_by_order_number(self, number: str) -> CustomerMatch | None:
        wanted = tidy_order_number(number)
        query = select(CustomerRow).join(CustomerRow.orders).where(OrderRow.number == wanted)
        async with self._database.session() as session:
            row = await session.scalar(query)
            return CustomerMatch.model_validate(row) if row else None

    async def get(self, customer_id: int) -> Customer | None:
        # selectinload fetches the related rows now, with one extra query per table. Without it, the
        # rows would be fetched one at a time when first used, which async code doesn't allow.
        query = (
            select(CustomerRow)
            .where(CustomerRow.id == customer_id)
            .options(selectinload(CustomerRow.orders).selectinload(OrderRow.items))
        )
        async with self._database.session() as session:
            row = await session.scalar(query)
        if row is None:
            return None
        requests, contacts = await self._help_desk.history(customer_id)
        # The fields are listed one by one so that adding a column to the table, such as a birth
        # date, can never send it to the screen by accident.
        return Customer(
            id=row.id,
            name=row.name,
            city=row.city,
            languages=row.languages,
            email_hint=email_hint(row.email),
            customer_since=row.customer_since,
            orders=[Order.model_validate(o) for o in row.orders],
            requests=requests,
            contacts=contacts,
        )

    async def file_request(self, customer_id: int, request: NewRequest, submission: UUID) -> str:
        return await self._help_desk.file_request(customer_id, request, submission)

    async def log_contact(self, customer_id: int, contact: Contact, submission: UUID) -> None:
        await self._help_desk.log_contact(customer_id, contact, submission)
