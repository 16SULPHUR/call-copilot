"""The made-up company's database tables. Each class is a table, and each object is one row.

They live in their own area of the database, a PostgreSQL "schema" called `company`. The copilot's
own tables live in another one called `copilot`. Only files in sandbox/ may use the classes below.

`workspace_id` says whose copy of the company a row belongs to: the team's, or that of one visitor
who tries the demo. See people/tables.py. CASCADE deletes the whole copy together with its owner.
"""

from datetime import date
from typing import Any
from uuid import UUID

from sqlalchemy import BigInteger, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from call_copilot.database import Table, choice
from call_copilot.directory import OrderStatus, Outcome, RequestKind, RequestStatus


class CompanyTable(Table):
    __abstract__ = True  # not a table itself, only a shared starting point
    __table_args__: Any = {"schema": "company"}  # noqa: RUF012 (SQLAlchemy's own name)


def _workspace() -> Mapped[int]:
    return mapped_column(ForeignKey("copilot.workspaces.id", ondelete="CASCADE"), index=True)


class CustomerRow(CompanyTable):
    __tablename__ = "customers"

    id: Mapped[int] = mapped_column(primary_key=True)
    workspace_id: Mapped[int] = _workspace()
    name: Mapped[str] = mapped_column(String(120))
    # Indexed because every call searches by it. Not unique, because families share phones.
    phone: Mapped[str] = mapped_column(String(16), index=True)
    email: Mapped[str | None] = mapped_column(String(254))
    street_address: Mapped[str] = mapped_column(Text)
    city: Mapped[str] = mapped_column(String(80))
    languages: Mapped[str] = mapped_column(String(80))
    customer_since: Mapped[date]

    # Not a column: this fetches the rows of the orders table that point here, newest first.
    orders: Mapped[list["OrderRow"]] = relationship(order_by="OrderRow.placed_on.desc()")


class OrderRow(CompanyTable):
    __tablename__ = "orders"

    id: Mapped[int] = mapped_column(primary_key=True)
    number: Mapped[str] = mapped_column(String(20), index=True)
    customer_id: Mapped[int] = mapped_column(
        ForeignKey("company.customers.id", ondelete="CASCADE"), index=True
    )
    bought_through: Mapped[str] = mapped_column(String(40))
    status: Mapped[OrderStatus] = mapped_column(choice(OrderStatus, "status"))
    placed_on: Mapped[date]
    promised_on: Mapped[date]
    delivered_on: Mapped[date | None]

    items: Mapped[list["ItemRow"]] = relationship(order_by="ItemRow.id")


class ItemRow(CompanyTable):
    __tablename__ = "order_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(
        ForeignKey("company.orders.id", ondelete="CASCADE"), index=True
    )
    title: Mapped[str] = mapped_column(String(200))
    quantity: Mapped[int]
    # Money is counted in whole paise. Computers can't store 0.1 exactly, so rupees with decimals
    # would slowly drift.
    price_paise: Mapped[int]
    warranty_until: Mapped[date | None]


# The two tables below are the help desk (helpdesk.py). They don't point at the tables above,
# because the customer may live in a Shopify store. Its ids need the bigger kind of number.


class RequestRow(CompanyTable):
    __tablename__ = "requests"
    # The same reference may exist once in every workspace.
    __table_args__ = (UniqueConstraint("workspace_id", "reference"), {"schema": "company"})

    id: Mapped[int] = mapped_column(primary_key=True)
    workspace_id: Mapped[int] = _workspace()
    reference: Mapped[str] = mapped_column(String(20))
    customer_id: Mapped[int] = mapped_column(BigInteger, index=True)
    order_number: Mapped[str | None] = mapped_column(String(20))
    kind: Mapped[RequestKind] = mapped_column(choice(RequestKind, "kind"))
    status: Mapped[RequestStatus] = mapped_column(choice(RequestStatus, "status"))
    subject: Mapped[str] = mapped_column(String(200))
    notes: Mapped[str] = mapped_column(Text)
    opened_on: Mapped[date]
    due_on: Mapped[date | None]
    # Filled in when the copilot files a request. Unique, so the same form can't be filed twice.
    submission: Mapped[UUID | None] = mapped_column(unique=True)


class ContactRow(CompanyTable):
    __tablename__ = "contacts"

    id: Mapped[int] = mapped_column(primary_key=True)
    workspace_id: Mapped[int] = _workspace()
    customer_id: Mapped[int] = mapped_column(BigInteger, index=True)
    channel: Mapped[str] = mapped_column(String(40))
    summary: Mapped[str] = mapped_column(Text)
    happened_on: Mapped[date]
    # Only known for calls that were summed up in the copilot.
    outcome: Mapped[Outcome | None] = mapped_column(choice(Outcome, "outcome"))
    promise: Mapped[str | None] = mapped_column(Text)
    promise_on: Mapped[date | None]
    promise_kept_on: Mapped[date | None]
    submission: Mapped[UUID | None] = mapped_column(unique=True)  # as in RequestRow
