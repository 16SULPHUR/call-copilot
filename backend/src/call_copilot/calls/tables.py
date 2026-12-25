"""The copilot's own tables. For what a "table class" is, see sandbox/tables.py."""

from datetime import datetime
from enum import StrEnum
from uuid import UUID, uuid4

from sqlalchemy import BigInteger, DateTime, ForeignKey, Index, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from call_copilot.database import Table, choice


class CallStatus(StrEnum):
    RINGING = "ringing"
    ACTIVE = "active"  # answered, and still going on
    ENDED = "ended"


class Speaker(StrEnum):
    CUSTOMER = "customer"
    SUPPORT = "support"  # the person using our screen


class CallRow(Table):
    __tablename__ = "calls"
    __table_args__ = (
        # Allows only one call at a time that hasn't ended. Checking this in Python alone isn't
        # enough: two calls arriving together could both see "no call yet". The database can't be
        # fooled like that. It indexes the same value, `true`, for every open call, and "unique"
        # means it accepts that value once.
        Index(
            "uq_calls_one_open",
            text("(true)"),
            unique=True,
            postgresql_where=text("status <> 'ended'"),
        ),
        {"schema": "copilot"},
    )

    # A random id. Counting 1, 2, 3 would let anyone guess the address of another call.
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    phone: Mapped[str | None] = mapped_column(String(16))  # None when the caller hides it
    # Not linked to a customers table, because the customers live in the company's own system.
    customer_id: Mapped[int | None] = mapped_column(BigInteger)
    status: Mapped[CallStatus] = mapped_column(choice(CallStatus, "status"))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    answered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class LineRow(Table):
    """One thing somebody said during a call."""

    __tablename__ = "transcript_lines"
    __table_args__ = ({"schema": "copilot"},)

    # The call and the number together identify a line, so the database refuses a second "line 3".
    # CASCADE: when a call is deleted, what was said in it goes too. Nothing private stays behind.
    call_id: Mapped[UUID] = mapped_column(
        ForeignKey("copilot.calls.id", ondelete="CASCADE"), primary_key=True
    )
    number: Mapped[int] = mapped_column(primary_key=True)  # 1, 2, 3… within the call
    speaker: Mapped[Speaker] = mapped_column(choice(Speaker, "speaker"))
    text: Mapped[str] = mapped_column(Text)
    said_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
