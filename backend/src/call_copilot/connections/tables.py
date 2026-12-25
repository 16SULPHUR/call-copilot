"""Which systems a company has connected. For what a "table class" is, see sandbox/tables.py."""

from datetime import datetime
from enum import StrEnum

from sqlalchemy import DateTime, ForeignKey, LargeBinary, String
from sqlalchemy.orm import Mapped, mapped_column

from call_copilot.database import Table, choice


class Kind(StrEnum):
    STORE = "store"  # customers and what they have
    HELP_DESK = "help_desk"  # requests and earlier contact


class ConnectionRow(Table):
    __tablename__ = "connections"
    __table_args__ = ({"schema": "copilot"},)

    # Both together identify a row, so a company has at most one store and one help desk.
    workspace_id: Mapped[int] = mapped_column(
        ForeignKey("copilot.workspaces.id", ondelete="CASCADE"), primary_key=True
    )
    kind: Mapped[Kind] = mapped_column(choice(Kind, "kind"), primary_key=True)
    service: Mapped[str] = mapped_column(String(40))  # such as "hubspot"
    account: Mapped[str] = mapped_column(String(200))  # what the service calls the account
    keys: Mapped[bytes] = mapped_column(LargeBinary)  # encrypted, see safe.py
    connected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    connected_by: Mapped[int | None] = mapped_column(
        ForeignKey("copilot.people.id", ondelete="SET NULL")
    )
