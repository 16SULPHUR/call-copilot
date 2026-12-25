"""Alembic runs this file whenever it does something with migrations. It opens the connection."""

import asyncio

from alembic import context
from sqlalchemy import Connection, text
from sqlalchemy.ext.asyncio import create_async_engine

# The "tables" imports look unused, but keep them: importing a tables file is what adds its
# tables to Table.metadata. Without them Alembic would believe we want no tables at all, and would
# write a migration that deletes everything.
from call_copilot.actions import tables as actions_tables  # noqa: F401
from call_copilot.calls import tables as calls_tables  # noqa: F401
from call_copilot.config import Settings
from call_copilot.connections import tables as connections_tables  # noqa: F401
from call_copilot.database import Table
from call_copilot.forms import tables as forms_tables  # noqa: F401
from call_copilot.people import tables as people_tables  # noqa: F401
from call_copilot.policies import tables as policies_tables  # noqa: F401
from call_copilot.sandbox import tables as company_tables  # noqa: F401
from call_copilot.wrapup import tables as summary_tables  # noqa: F401
from call_copilot.zoho import tables as zoho_tables  # noqa: F401

OUR_SCHEMAS = {"company", "copilot"}


def ours(name: str | None, type_: str, parent_names: object) -> bool:
    """Look only at our own areas of the database when comparing it with the table classes."""
    return type_ != "schema" or name in OUR_SCHEMAS


def run(connection: Connection) -> None:
    # Alembic remembers which migrations have run in a table of its own. That table needs a place
    # to live before the first migration, so this schema is created here.
    connection.execute(text("CREATE SCHEMA IF NOT EXISTS copilot"))
    connection.commit()
    context.configure(
        connection=connection,
        target_metadata=Table.metadata,
        include_schemas=True,
        include_name=ours,
        version_table_schema="copilot",
    )
    with context.begin_transaction():
        context.run_migrations()


async def main() -> None:
    # `migrate()` in database.py passes the address. The alembic command on its own does not.
    url = context.config.attributes.get("url") or Settings().database_url
    engine = create_async_engine(url, hide_parameters=True)
    async with engine.connect() as connection:
        await connection.run_sync(run)
    await engine.dispose()


asyncio.run(main())
