"""What we remember about the tickets that we file in Zoho Desk.

In HubSpot, we can add fields of our own to a ticket, so everything is in one place. Zoho's free
edition doesn't allow that. So what Zoho has no field for is here, next to the ticket's number:
which form it was, which order it is about, and which of our customers it belongs to.
"""

from datetime import date, datetime
from uuid import UUID

from sqlalchemy import BigInteger, DateTime, ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from call_copilot.database import Table


class ZohoTicketRow(Table):
    __tablename__ = "zoho_tickets"
    __table_args__ = (
        Index("ix_zoho_tickets_workspace_id_customer_id", "workspace_id", "customer_id"),
        {"schema": "copilot"},
    )

    # The approved form. One form can't have two tickets, because the database allows it once.
    submission: Mapped[UUID] = mapped_column(primary_key=True)
    workspace_id: Mapped[int] = mapped_column(
        ForeignKey("copilot.workspaces.id", ondelete="CASCADE")
    )
    # Which Zoho account. After connecting another one, the old numbers mean nothing there.
    account: Mapped[str] = mapped_column(String(40))
    customer_id: Mapped[int] = mapped_column(BigInteger)
    contact_id: Mapped[str | None] = mapped_column(String(40))  # the customer, in Zoho
    # These two are None until Zoho has told us that the ticket exists.
    ticket_id: Mapped[str | None] = mapped_column(String(40))
    reference: Mapped[str | None] = mapped_column(String(40))  # the number that people see
    kind: Mapped[str] = mapped_column(String(40))
    order_number: Mapped[str | None] = mapped_column(String(40))
    subject: Mapped[str] = mapped_column(Text)
    notes: Mapped[str] = mapped_column(Text)
    opened_on: Mapped[date]
    due_on: Mapped[date | None]
    closed: Mapped[bool] = mapped_column(default=False)  # as far as we know
    changed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))  # by us
