"""The connection to PostgreSQL.

How it is used elsewhere:

    async with database.session() as session:   # read
    async with database.begin() as session:     # change: saved at the end, undone on an error

Why "async": while one request waits for the database, the server can keep serving others. During a
call, live updates must not stall because something else is waiting.
"""

from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine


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
