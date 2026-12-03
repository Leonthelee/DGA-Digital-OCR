"""Alembic environment of the job registry. The database URL arrives as `-x url=...`, never from the application."""

import asyncio

from alembic import context
from sqlalchemy.ext.asyncio import create_async_engine

URL = context.get_x_argument(as_dictionary=True).get("url") or context.config.get_main_option("sqlalchemy.url")


def _run(connection: object) -> None:
    context.configure(connection=connection, target_metadata=None, transaction_per_migration=True)
    with context.begin_transaction():
        context.run_migrations()


async def _online() -> None:
    if not URL:
        raise SystemExit("Pass the database URL: alembic -x url=postgresql+asyncpg://... upgrade head")
    engine = create_async_engine(URL)
    async with engine.connect() as connection:
        await connection.run_sync(_run)
        await connection.commit()
    await engine.dispose()


asyncio.run(_online())
