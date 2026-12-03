import pytest
from testcontainers.postgres import PostgresContainer

from tests.integration.repositories.flows.conftest import alembic

pytestmark = pytest.mark.integration


@pytest.mark.req("REQ-FLOW-013")
def test_the_flows_migrations_go_down_and_up_again_on_an_empty_database() -> None:
    test_password = "ocr"  # noqa: S105  # throwaway local test database
    with PostgresContainer("postgres:16.4", username="ocr", password=test_password, dbname="ocr") as container:
        url = container.get_connection_url(driver="asyncpg")
        alembic(url, "upgrade", "head")
        alembic(url, "downgrade", "202612030000")
        alembic(url, "upgrade", "head")
