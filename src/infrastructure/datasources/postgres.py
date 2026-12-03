"""Postgres connection: one async engine per process, created by the container and disposed on shutdown."""

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker, create_async_engine
from sqlalchemy.ext.asyncio import AsyncSession as AsyncSession

MILLISECONDS = 1000


def create_engine(
    url: str, *, pool_size: int, connect_timeout_seconds: float, statement_timeout_seconds: float
) -> AsyncEngine:
    """asyncpg engine with a connect timeout and a server-side statement timeout (resilience.md)."""
    return create_async_engine(
        url,
        pool_size=pool_size,
        pool_pre_ping=True,
        connect_args={
            "timeout": connect_timeout_seconds,
            "server_settings": {"statement_timeout": str(int(statement_timeout_seconds * MILLISECONDS))},
        },
    )


def session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(engine, expire_on_commit=False)


async def ping(engine: AsyncEngine) -> None:
    async with engine.connect() as connection:
        await connection.execute(text("SELECT 1"))
