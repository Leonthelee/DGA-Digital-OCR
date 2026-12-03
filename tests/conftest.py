from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta

import jwt
import pytest
from fastapi.testclient import TestClient

from src import container
from src.core.settings import get_settings
from src.main import create_app

# The API does not verify signatures (KrakenD does), so any key works for test tokens.
_TEST_KEY = "test-key-0123456789-0123456789-0123456789"


@pytest.fixture
def settings():
    return get_settings()


@pytest.fixture
def client() -> TestClient:
    return TestClient(create_app())


@pytest.fixture
def make_token() -> Callable[..., str]:
    def _make(*scopes: str, subject: str = "user-1", expires_in: int = 3600) -> str:
        payload = {
            "sub": subject,
            "scope": " ".join(scopes),
            "exp": datetime.now(UTC) + timedelta(seconds=expires_in),
        }
        return jwt.encode(payload, _TEST_KEY, algorithm="HS256")

    return _make


@pytest.fixture
def auth(make_token: Callable[..., str]) -> Callable[..., dict[str, str]]:
    def _headers(*scopes: str) -> dict[str, str]:
        return {"Authorization": f"Bearer {make_token(*scopes)}"}

    return _headers


def _clear_container_caches() -> None:
    get_settings.cache_clear()
    for member in vars(container).values():
        if callable(member) and hasattr(member, "cache_clear"):
            member.cache_clear()


@pytest.fixture
def fresh_container() -> Iterator[None]:
    """Forget the settings and every wired instance, so a test can change `APP_*` variables and start clean."""
    _clear_container_caches()
    yield
    _clear_container_caches()
