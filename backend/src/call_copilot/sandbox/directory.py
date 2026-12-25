"""Answers the copilot's questions from the made-up company's own tables.

Used when no Shopify store is connected. The one for Shopify is shopify/directory.py.
"""

from sqlalchemy import or_, select
from sqlalchemy.orm import selectinload

from call_copilot.database import Database
from call_copilot.directory import (
    Customer,
    CustomerMatch,
    HelpDesk,
    Identity,
    Order,
    WithHelpDesk,
    email_hint,
    tidy_order_number,
)
from call_copilot.sandbox.helpdesk import SandboxHelpDesk
from call_copilot.sandbox.tables import CustomerRow, OrderRow

SHOW_AT_MOST = 50


class SandboxDirectory(WithHelpDesk):
    """Has every method of `CompanyDirectory`, so it can be used wherever one is expected."""

    def __init__(
        self, database: Database, workspace_id: int, help_desk: HelpDesk | None = None
    ) -> None:
        super().__init__(help_desk or SandboxHelpDesk(database, workspace_id))
        self._database = database
        # Everything starts from here, so no query can reach the customers of another workspace.
        self._customers = select(CustomerRow).where(CustomerRow.workspace_id == workspace_id)

    async def find_by_phone(self, phone: str) -> list[CustomerMatch]:
        query = self._customers.where(CustomerRow.phone == phone).order_by(CustomerRow.name)
        async with self._database.session() as session:
            return [CustomerMatch.model_validate(row) for row in await session.scalars(query)]

    async def find_by_order_number(self, number: str) -> CustomerMatch | None:
        wanted = tidy_order_number(number)
        query = self._customers.join(CustomerRow.orders).where(OrderRow.number == wanted)
        async with self._database.session() as session:
            row = await session.scalar(query)
            return CustomerMatch.model_validate(row) if row else None

    async def get(self, customer_id: int) -> Customer | None:
        # selectinload fetches the related rows now, with one extra query per table. Without it, the
        # rows would be fetched one at a time when first used, which async code doesn't allow.
        query = self._customers.where(CustomerRow.id == customer_id).options(
            selectinload(CustomerRow.orders).selectinload(OrderRow.items)
        )
        async with self._database.session() as session:
            row = await session.scalar(query)
        if row is None:
            return None
        # The fields are listed one by one so that adding a column to the table, such as a birth
        # date, can never send it to the screen by accident.
        customer = Customer(
            id=row.id,
            name=row.name,
            city=row.city,
            languages=row.languages,
            email_hint=email_hint(row.email),
            customer_since=row.customer_since,
            orders=[Order.model_validate(o) for o in row.orders],
            requests=[],
            contacts=[],
        )
        return await self.add_history(customer, _identity(row))

    async def who(self, customer_id: int) -> Identity | None:
        query = self._customers.where(CustomerRow.id == customer_id)
        async with self._database.session() as session:
            row = await session.scalar(query)
            return _identity(row) if row else None

    async def search(self, text: str) -> list[CustomerMatch]:
        text = text.strip()
        # autoescape: a % typed by a person means a %, and not "anything", as it does in SQL.
        matching = [
            CustomerRow.name.icontains(text, autoescape=True),
            CustomerRow.city.icontains(text, autoescape=True),
            CustomerRow.orders.any(OrderRow.number == tidy_order_number(text)),
        ]
        digits = "".join(letter for letter in text if letter.isdigit())
        if len(digits) >= 4:  # fewer would match half of all customers
            matching.append(CustomerRow.phone.endswith(digits[-10:]))
        query = self._customers.where(or_(*matching)).order_by(CustomerRow.name)
        async with self._database.session() as session:
            rows = await session.scalars(query.limit(SHOW_AT_MOST))
            return [CustomerMatch.model_validate(row) for row in rows]

    async def names(self, customer_ids: set[int]) -> dict[int, str]:
        query = self._customers.where(CustomerRow.id.in_(customer_ids))
        async with self._database.session() as session:
            return {row.id: row.name for row in await session.scalars(query)}


def _identity(row: CustomerRow) -> Identity:
    return Identity(customer_id=row.id, name=row.name, phone=row.phone, email=row.email)
