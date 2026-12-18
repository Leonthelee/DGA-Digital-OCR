from collections.abc import AsyncIterator, Iterator

import pytest
from sqlalchemy.ext.asyncio import AsyncEngine
from testcontainers.postgres import PostgresContainer

from src.infrastructure.datasources.postgres import create_engine, session_factory
from src.repositories.vision.postgres_annotations import PostgresAnnotationRepository
from tests.integration.repositories.flows.conftest import alembic


@pytest.fixture(scope="module")
def postgres_url() -> Iterator[str]:
    test_password = "ocr"  # noqa: S105  # throwaway local test database
    with PostgresContainer("postgres:16.4", username="ocr", password=test_password, dbname="ocr") as container:
        url = container.get_connection_url(driver="asyncpg")
        alembic(url, "upgrade", "head")
        yield url


@pytest.fixture
async def engine(postgres_url: str) -> AsyncIterator[AsyncEngine]:
    engine = create_engine(postgres_url, pool_size=5, connect_timeout_seconds=10, statement_timeout_seconds=30)
    async with engine.begin() as connection:
        await connection.exec_driver_sql("TRUNCATE vision_annotations CASCADE")
    yield engine
    await engine.dispose()


@pytest.fixture
def repository(engine: AsyncEngine) -> PostgresAnnotationRepository:
    return PostgresAnnotationRepository(session_factory(engine), retry_after_seconds=7)
