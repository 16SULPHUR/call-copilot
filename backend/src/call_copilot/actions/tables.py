"""What support people did in the company's systems with one click."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import DateTime, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from call_copilot.database import Table


class ActionRow(Table):
    __tablename__ = "actions"
    __table_args__ = ({"schema": "copilot"},)

    # The three together are the key. So in one call, the same thing can't be done to the same order
    # twice, however often somebody clicks.
    call_id: Mapped[UUID] = mapped_column(
        ForeignKey("copilot.calls.id", ondelete="CASCADE"), primary_key=True
    )
    name: Mapped[str] = mapped_column(String(40), primary_key=True)
    order_number: Mapped[str] = mapped_column(String(40), primary_key=True)
    # Written down in full, because an admin may change or remove the action later.
    label: Mapped[str] = mapped_column(String(60))
    result: Mapped[str] = mapped_column(Text)  # "Order HA1006 is cancelled."
    done_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
