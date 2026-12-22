"""The connection to PostgreSQL, and what all our tables have in common.

How it is used elsewhere:

    async with database.session() as session:   # read
    async with database.begin() as session:     # change: saved at the end, undone on an error

Why "async": while one request waits for the database, the server can keep serving others. During a
call, live updates must not stall because something else is waiting.
"""

import io
from enum import StrEnum

from alembic import command
from alembic.config import Config
from alembic.util import CommandError
from sqlalchemy import Enum, MetaData
from sqlalchemy.exc import InterfaceError, OperationalError
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from call_copilot.config import BACKEND_DIR


class Database:
    def __init__(self, url: str) -> None:
        self._engine = create_async_engine(
            url,
            # Test a saved connection before using it, so restarting PostgreSQL doesn't break us.
            pool_pre_ping=True,
            # Database errors normally quote the values involved, such as a phone number.
            # Hide them, so customer details don't end up in the logs.
            hide_parameters=True,
        )
        # Keep loaded rows readable after saving. Otherwise each one would be fetched again.
        self.session = async_sessionmaker(self._engine, expire_on_commit=False)
        self.begin = self.session.begin

    async def close(self) -> None:
        await self._engine.dispose()


# What "the database can't be used" looks like. It depends on where the connection failed.
DATABASE_DOWN = (OSError, OperationalError, InterfaceError)


class Table(DeclarativeBase):
    """Every table class is built on this one, which is how SQLAlchemy keeps a list of them all."""

    # Rules for naming indexes and constraints. PostgreSQL would pick names by itself, but then a
    # later migration couldn't be sure what to call the one it wants to change.
    metadata = MetaData(
        naming_convention={
            "pk": "pk_%(table_name)s",
            "fk": "fk_%(table_name)s_%(column_0_name)s",
            "ix": "ix_%(table_name)s_%(column_0_name)s",
            "uq": "uq_%(table_name)s_%(column_0_name)s",
            "ck": "ck_%(table_name)s_%(constraint_name)s",
        }
    )


def choice(options: type[StrEnum], name: str) -> Enum:
    """A text column that only accepts the values of `options`.

    PostgreSQL has a special type for this, but changing its list later is awkward. Plain text with
    a check does the same job and is easy to change.
    """
    return Enum(
        options,
        name=name,
        native_enum=False,
        create_constraint=True,
        length=20,
        values_callable=lambda enum: [option.value for option in enum],
    )


def migrate(url: str) -> None:
    """Bring the tables up to date by running every file in migrations/ that hasn't run yet.

    Why not just create the tables from the classes? That works once. Later the tables hold data,
    and a change has to be made step by step without losing it. Each migration is one such step.

    """
    command.upgrade(alembic_config(url), "head")


def is_up_to_date(url: str) -> bool:
    """Whether every migration has run."""
    try:
        command.current(alembic_config(url), check_heads=True)
    except CommandError:
        return False
    return True


def alembic_config(url: str) -> Config:
    # Alembic prints its progress. We only want its answer, so the printing goes nowhere.
    config = Config(BACKEND_DIR / "alembic.ini", stdout=io.StringIO())
    config.attributes["url"] = url  # read in migrations/env.py
    return config
