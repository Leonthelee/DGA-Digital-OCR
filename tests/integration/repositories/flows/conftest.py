import subprocess
import sys
from collections.abc import AsyncIterator, Iterator
from pathlib import Path

import pytest
from sqlalchemy.ext.asyncio import AsyncEngine
from testcontainers.postgres import PostgresContainer

from src.infrastructure.datasources.postgres import create_engine, session_factory
from src.repositories.flows.postgres_registry import PostgresContractRegistry
from src.repositories.flows.postgres_runs import PostgresRunRepository
from tests.unit.domains.flows.fakes import clock

ALEMBIC_INI = Path(__file__).resolve().parents[4] / "migrations" / "postgres" / "alembic.ini"
FLOWS_TABLES = (
    "flow_run_steps, flow_runs, contract_decisions, flow_version_nodes, flow_versions, node_contract_versions"
)


def alembic(url: str, *command: str) -> None:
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
        alembic(url, "upgrade", "head")
        yield url


@pytest.fixture
async def engine(postgres_url: str) -> AsyncIterator[AsyncEngine]:
    engine = create_engine(postgres_url, pool_size=5, connect_timeout_seconds=10, statement_timeout_seconds=30)
    async with engine.begin() as connection:  # keep the bootstrap rows, remove what the tests wrote
        await connection.exec_driver_sql("TRUNCATE flow_run_steps, flow_runs CASCADE")
        await connection.exec_driver_sql("DELETE FROM contract_decisions WHERE decided_by <> 'reviewer'")
        await connection.exec_driver_sql(
            "DELETE FROM flow_version_nodes "
            "WHERE flow_version_id IN (SELECT id FROM flow_versions WHERE author <> 'migration')"
        )
        await connection.exec_driver_sql("DELETE FROM flow_versions WHERE author <> 'migration'")
        await connection.exec_driver_sql("UPDATE flow_versions SET state = 'active'")
        await connection.exec_driver_sql("DELETE FROM node_contract_versions WHERE author <> 'migration'")
        await connection.exec_driver_sql("UPDATE node_contract_versions SET state = 'approved'")
    yield engine
    await engine.dispose()


@pytest.fixture
def registry(engine: AsyncEngine) -> PostgresContractRegistry:
    return PostgresContractRegistry(session_factory(engine), retry_after_seconds=7)


@pytest.fixture
def runs(engine: AsyncEngine) -> PostgresRunRepository:
    return PostgresRunRepository(session_factory(engine), retry_after_seconds=7, clock=clock)
