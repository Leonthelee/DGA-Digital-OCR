import subprocess
import sys
from collections.abc import AsyncIterator, Iterator
from pathlib import Path

import pytest
from sqlalchemy.ext.asyncio import AsyncEngine
from testcontainers.postgres import PostgresContainer

from src.infrastructure.datasources.postgres import create_engine, session_factory
from src.repositories.ocr.postgres_jobs import PostgresJobRepository

ALEMBIC_INI = Path(__file__).resolve().parents[4] / "migrations" / "postgres" / "alembic.ini"


def _alembic(url: str, *command: str) -> None:
    subprocess.run(  # noqa: S603  # fixed arguments: the test runs the project's own migrations
        [sys.executable, "-m", "alembic", "-c", str(ALEMBIC_INI), "-x", f"url={url}", *command],
        check=True,
        capture_output=True,
    )


@pytest.fixture(scope="module")
def postgres_url() -> Iterator[str]:
    test_password = "ocr"  # noqa: S105  # throwaway local test database
    with PostgresContainer("postgres:16.4", username="ocr", password=test_password, dbname="ocr") as container:
        url = container.get_connection_url(driver="asyncpg")
        _alembic(url, "upgrade", "head")
        yield url


@pytest.fixture
async def engine(postgres_url: str) -> AsyncIterator[AsyncEngine]:
    engine = create_engine(postgres_url, pool_size=5, connect_timeout_seconds=10, statement_timeout_seconds=30)
    async with engine.begin() as connection:
        await connection.exec_driver_sql("TRUNCATE ocr_jobs CASCADE")
    yield engine
    await engine.dispose()


@pytest.fixture
def repository(engine: AsyncEngine) -> PostgresJobRepository:
    return PostgresJobRepository(session_factory(engine), retry_after_seconds=7)
