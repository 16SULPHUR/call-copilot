"""Answers the copilot's questions from the made-up company's tables."""

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from call_copilot.database import Database
from call_copilot.directory import Contact, Customer, CustomerMatch, Order, ServiceRequest
from call_copilot.sandbox.tables import CustomerRow, OrderRow, RequestRow


class SandboxDirectory:
    """Has every method of `CustomerDirectory`, so it can be used wherever one is expected."""

    def __init__(self, database: Database) -> None:
        self._database = database

    async def find_by_phone(self, phone: str) -> list[CustomerMatch]:
        query = select(CustomerRow).where(CustomerRow.phone == phone).order_by(CustomerRow.name)
        async with self._database.session() as session:
            return [CustomerMatch.model_validate(row) for row in await session.scalars(query)]

    async def find_by_order_number(self, number: str) -> CustomerMatch | None:
        # People read numbers out in groups, so "ha 1002" and "HA-1002" must both work.
        tidy = number.replace(" ", "").replace("-", "").upper()
        query = select(CustomerRow).join(CustomerRow.orders).where(OrderRow.number == tidy)
        async with self._database.session() as session:
            row = await session.scalar(query)
            return CustomerMatch.model_validate(row) if row else None

    async def get(self, customer_id: int) -> Customer | None:
        # selectinload fetches the related rows now, with one extra query per table. Without it, the
        # rows would be fetched one at a time when first used, which async code doesn't allow.
        query = (
            select(CustomerRow)
            .where(CustomerRow.id == customer_id)
            .options(
                selectinload(CustomerRow.orders).selectinload(OrderRow.items),
                selectinload(CustomerRow.requests).selectinload(RequestRow.order),
                selectinload(CustomerRow.contacts),
            )
        )
        async with self._database.session() as session:
            row = await session.scalar(query)
            if row is None:
                return None
            # The fields are listed one by one so that adding a column to the table, such as a birth
            # date, can never send it to the screen by accident.
            return Customer(
                id=row.id,
                name=row.name,
                city=row.city,
                languages=row.languages,
                email_hint=_hint(row.email),
                customer_since=row.customer_since,
                orders=[Order.model_validate(o) for o in row.orders],
                requests=[ServiceRequest.model_validate(r) for r in row.requests],
                contacts=[Contact.model_validate(c) for c in row.contacts],
            )


def _hint(email: str | None) -> str | None:
    """ "sunita@example.com" becomes "s•••@example.com"."""
    if email is None:
        return None
    name, _, domain = email.partition("@")
    return f"{name[:1]}•••@{domain}"
