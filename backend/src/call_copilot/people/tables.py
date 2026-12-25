"""Who may use the copilot. For what a "table class" is, see sandbox/tables.py.

A workspace is one company with everything in it: people, customers, calls and its own forms. The
first one belongs to the team that looks after this backend. Every visitor who tries the demo gets a
small one of their own, which is thrown away after a day. So visitors can click whatever they like,
and never see each other or a team.
"""

from datetime import date, datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from call_copilot.database import Table, choice

# Migration 0007 creates these two.
TEAM = 1  # the id of the first team's workspace
BEFORE_LOGIN = 1  # the person who owns the calls from before there was a login


class Role(StrEnum):
    ADMIN = "admin"  # also manages the team, and sees everyone's calls
    SUPPORT = "support"  # takes calls, and sees their own
    VISITOR = "visitor"  # tries the demo, without an account


class WorkspaceRow(Table):
    __tablename__ = "workspaces"
    __table_args__ = ({"schema": "copilot"},)

    id: Mapped[int] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # None: the team's
    # Which sample company it started as, see sandbox/companies/.
    company: Mapped[str] = mapped_column(String(40), default="appliances")
    # What an admin has changed about it. None: nothing, so it works like the sample company.
    profile: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    version: Mapped[int] = mapped_column(default=0)  # of the profile
    ai_questions: Mapped[int] = mapped_column(default=0)  # how many a visitor has used up


class PersonRow(Table):
    __tablename__ = "people"
    __table_args__ = (
        # Two accounts can't share an email. People type it with and without capitals, so it is
        # saved in small letters, and the database refuses anything else.
        Index("uq_people_email", "email", unique=True),
        CheckConstraint("email = lower(email)", name="small_letters"),
        {"schema": "copilot"},
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    workspace_id: Mapped[int] = mapped_column(
        ForeignKey("copilot.workspaces.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(80))
    email: Mapped[str | None] = mapped_column(String(254))  # None for visitors
    password_hash: Mapped[str | None] = mapped_column(String(200))  # see passwords.py
    must_change_password: Mapped[bool] = mapped_column(default=False)
    role: Mapped[Role] = mapped_column(choice(Role, "role"))
    # People who leave are switched off, not deleted. Their old calls still need a name.
    active: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class SessionRow(Table):
    """Someone who is signed in, in one browser."""

    __tablename__ = "sessions"
    __table_args__ = ({"schema": "copilot"},)

    # Not the secret itself, only its fingerprint. Whoever steals this table can't sign in with it.
    fingerprint: Mapped[str] = mapped_column(String(64), primary_key=True)
    person_id: Mapped[int] = mapped_column(
        ForeignKey("copilot.people.id", ondelete="CASCADE"), index=True
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class DemoDayRow(Table):
    """How many questions all visitors together asked the AI on one day."""

    __tablename__ = "demo_days"
    __table_args__ = ({"schema": "copilot"},)

    day: Mapped[date] = mapped_column(primary_key=True)
    ai_questions: Mapped[int]
