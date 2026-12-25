"""Where drafts are kept while people talk. For what a "table class" is, see sandbox/tables.py."""

from datetime import datetime
from enum import StrEnum
from uuid import UUID, uuid4

from sqlalchemy import DateTime, ForeignKey, Index, String, Text, text
from sqlalchemy.orm import Mapped, attribute_keyed_dict, mapped_column, relationship

from call_copilot.database import Table, choice
from call_copilot.directory import RequestKind


class DraftStatus(StrEnum):
    OPEN = "open"
    APPROVED = "approved"
    DISCARDED = "discarded"


class Source(StrEnum):
    """Who filled something in. The AI may never replace what a person did."""

    AI = "ai"
    PERSON = "person"


class DraftRow(Table):
    """One form that is being filled in, or was."""

    __tablename__ = "drafts"
    __table_args__ = (
        # One open form per call. As in calls/tables.py, only the database can really promise that.
        Index(
            "uq_drafts_one_open",
            "call_id",
            unique=True,
            postgresql_where=text("status = 'open'"),
        ),
        {"schema": "copilot"},
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    call_id: Mapped[UUID] = mapped_column(
        ForeignKey("copilot.calls.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[RequestKind] = mapped_column(choice(RequestKind, "kind"))
    chosen_by: Mapped[Source] = mapped_column(choice(Source, "chosen_by"))  # who picked the kind
    status: Mapped[DraftStatus] = mapped_column(choice(DraftStatus, "status"))
    # The request it became, such as "RQ3004". None until it is approved.
    reference: Mapped[str | None] = mapped_column(String(20))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    # Not a column: the filled fields, as a dictionary by name. "selectin" fetches them together
    # with the draft, because async code can't fetch them later when they are first used.
    fields: Mapped[dict[str, "DraftFieldRow"]] = relationship(
        collection_class=attribute_keyed_dict("name"),
        cascade="all, delete-orphan",
        passive_deletes=True,
        lazy="selectin",
    )


class FilledField(Table):
    """One field somebody filled in. A field nobody touched has no row.

    Not a table itself. Forms and summaries each have their own table with these columns.
    """

    __abstract__ = True

    name: Mapped[str] = mapped_column(String(40), primary_key=True)
    # None means a person emptied the field on purpose. The row stays, so the AI knows to leave it.
    value: Mapped[str | None] = mapped_column(Text)
    source: Mapped[Source] = mapped_column(choice(Source, "source"))
    # The evidence, only for what the AI filled in: the words, and the transcript line they are in.
    quote: Mapped[str | None] = mapped_column(Text)
    line: Mapped[int | None]


class DraftFieldRow(FilledField):
    __tablename__ = "draft_fields"
    __table_args__ = ({"schema": "copilot"},)

    draft_id: Mapped[UUID] = mapped_column(
        ForeignKey("copilot.drafts.id", ondelete="CASCADE"), primary_key=True
    )
