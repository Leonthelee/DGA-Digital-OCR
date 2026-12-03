"""E2E tests run against the local stack (`docker compose up -d --wait`), as a client, over HTTP."""

import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

import httpx
import pytest

BASE_URL = "http://localhost:8006"
# The published port of the compose Postgres (local-environment.md); obvious local credentials, never real ones.
POSTGRES_URL = "postgresql+asyncpg://ocr:ocr@localhost:5433/ocr"
ALEMBIC_INI = Path(__file__).resolve().parents[2] / "migrations" / "postgres" / "alembic.ini"


@pytest.fixture(scope="session")
def migrated() -> None:
    """The e2e setup step of local-environment.md: the schema, created by Alembic as in a deployment."""
    subprocess.run(  # noqa: S603  # the project's own migrations with fixed arguments
        [sys.executable, "-m", "alembic", "-c", str(ALEMBIC_INI), "-x", f"url={POSTGRES_URL}", "upgrade", "head"],
        check=True,
        capture_output=True,
    )


@pytest.fixture
def client(migrated: None) -> Iterator[httpx.Client]:
    with httpx.Client(base_url=BASE_URL, timeout=60) as http:
        try:
            http.get("/healthz/liveness")
        except httpx.ConnectError:
            pytest.fail(f"The local stack is not running at {BASE_URL}: run `docker compose up -d --wait` first")
        yield http
