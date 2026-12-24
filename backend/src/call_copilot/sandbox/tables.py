"""The made-up company's database tables. Each class is a table, and each object is one row.

They live in their own area of the database, a PostgreSQL "schema" called `company`. The copilot's
own tables live in another one called `copilot`. Only files in sandbox/ may use the classes below.

"""

from datetime import date
from uuid import UUID

from sqlalchemy import ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from call_copilot.database import Table, choice
from call_copilot.directory import OrderStatus, RequestKind, RequestStatus


class CompanyTable(Table):
    __abstract__ = True  # not a table itself, only a shared starting point
    __table_args__ = {"schema": "company"}  # noqa: RUF012 (SQLAlchemy defines this name)


class CustomerRow(CompanyTable):
    __tablename__ = "customers"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    # Indexed because every call searches by it. Not unique, because families share phones.
    phone: Mapped[str] = mapped_column(String(16), index=True)
    email: Mapped[str | None] = mapped_column(String(254))
    street_address: Mapped[str] = mapped_column(Text)
    city: Mapped[str] = mapped_column(String(80))
    languages: Mapped[str] = mapped_column(String(80))
    customer_since: Mapped[date]

    # Not columns: these fetch the rows of other tables that point here, newest first.
    orders: Mapped[list["OrderRow"]] = relationship(order_by="OrderRow.placed_on.desc()")
    requests: Mapped[list["RequestRow"]] = relationship(order_by="RequestRow.opened_on.desc()")
    contacts: Mapped[list["ContactRow"]] = relationship(order_by="ContactRow.happened_on.desc()")


class OrderRow(CompanyTable):
    __tablename__ = "orders"

    id: Mapped[int] = mapped_column(primary_key=True)
    number: Mapped[str] = mapped_column(String(20), unique=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("company.customers.id"), index=True)
    bought_through: Mapped[str] = mapped_column(String(40))
    status: Mapped[OrderStatus] = mapped_column(choice(OrderStatus, "status"))
    placed_on: Mapped[date]
    promised_on: Mapped[date]
    delivered_on: Mapped[date | None]

    items: Mapped[list["ItemRow"]] = relationship(order_by="ItemRow.id")


class ItemRow(CompanyTable):
    __tablename__ = "order_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("company.orders.id"), index=True)
    title: Mapped[str] = mapped_column(String(200))
    quantity: Mapped[int]
    # Money is counted in whole paise. Computers can't store 0.1 exactly, so rupees with decimals
    # would slowly drift.
    price_paise: Mapped[int]
    warranty_until: Mapped[date | None]


class RequestRow(CompanyTable):
    __tablename__ = "requests"

    id: Mapped[int] = mapped_column(primary_key=True)
    reference: Mapped[str] = mapped_column(String(20), unique=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("company.customers.id"), index=True)
    order_id: Mapped[int | None] = mapped_column(ForeignKey("company.orders.id"))
    kind: Mapped[RequestKind] = mapped_column(choice(RequestKind, "kind"))
    status: Mapped[RequestStatus] = mapped_column(choice(RequestStatus, "status"))
    subject: Mapped[str] = mapped_column(String(200))
    notes: Mapped[str] = mapped_column(Text)
    opened_on: Mapped[date]
    due_on: Mapped[date | None]
    # Filled in when the copilot files a request. Unique, so the same form can't be filed twice.
    submission: Mapped[UUID | None] = mapped_column(unique=True)

    order: Mapped[OrderRow | None] = relationship()

    @property
    def order_number(self) -> str | None:
        return self.order.number if self.order else None


class ContactRow(CompanyTable):
    __tablename__ = "contacts"

    id: Mapped[int] = mapped_column(primary_key=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("company.customers.id"), index=True)
    channel: Mapped[str] = mapped_column(String(40))
    summary: Mapped[str] = mapped_column(Text)
    happened_on: Mapped[date]
