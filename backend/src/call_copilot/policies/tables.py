"""Which policies the AI put in front of the support person during a call."""

from uuid import UUID

from sqlalchemy import ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from call_copilot.database import Table


class PolicyRow(Table):
    __tablename__ = "call_policies"
    __table_args__ = ({"schema": "copilot"},)

    call_id: Mapped[UUID] = mapped_column(
        ForeignKey("copilot.calls.id", ondelete="CASCADE"), primary_key=True
    )
    name: Mapped[str] = mapped_column(String(40), primary_key=True)
    # The customer's words that made it matter, and the line they are in.
    quote: Mapped[str] = mapped_column(Text)
    line: Mapped[int]
