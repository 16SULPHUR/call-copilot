"""Where a summary is kept until it is saved in the company's system."""

from enum import StrEnum
from uuid import UUID

from sqlalchemy import ForeignKey
from sqlalchemy.orm import Mapped, attribute_keyed_dict, mapped_column, relationship

from call_copilot.database import Table, choice
from call_copilot.forms.tables import FilledField


class SummaryStatus(StrEnum):
    OPEN = "open"
    SAVED = "saved"
    SKIPPED = "skipped"


class SummaryRow(Table):
    """The summary of one call. The call's id is also its own id, so a call can't have two."""

    __tablename__ = "summaries"
    __table_args__ = ({"schema": "copilot"},)

    call_id: Mapped[UUID] = mapped_column(
        ForeignKey("copilot.calls.id", ondelete="CASCADE"), primary_key=True
    )
    status: Mapped[SummaryStatus] = mapped_column(choice(SummaryStatus, "status"))
    # The AI writes it once. Kept here and not in memory, so a restart doesn't make it write again.
    written: Mapped[bool]

    fields: Mapped[dict[str, "SummaryFieldRow"]] = relationship(  # see DraftRow in forms/tables.py
        collection_class=attribute_keyed_dict("name"),
        cascade="all, delete-orphan",
        passive_deletes=True,
        lazy="selectin",
    )


class SummaryFieldRow(FilledField):
    __tablename__ = "summary_fields"
    __table_args__ = ({"schema": "copilot"},)

    call_id: Mapped[UUID] = mapped_column(
        ForeignKey("copilot.summaries.call_id", ondelete="CASCADE"), primary_key=True
    )
