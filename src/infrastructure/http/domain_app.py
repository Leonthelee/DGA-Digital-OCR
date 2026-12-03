"""One FastAPI sub-application per domain.

A repository can hold one or several domains. Each domain is mounted at `/<name>/v1` as its own FastAPI app, so it
has its own OpenAPI document and Swagger UI (`/<name>/v1/docs`), its own error prefix and its own contract.
"""

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from fastapi import APIRouter, FastAPI

from src.core.health import ReadinessCheck
from src.infrastructure.http.errors import register_error_handlers
from src.infrastructure.http.health import router as health_router


@dataclass(frozen=True, slots=True)
class DomainRoute:
    name: str  # one lowercase word: defines the /<name>/v1 prefix
    error_prefix: str  # prefix of the domain's error codes; unique across the whole ecosystem
    router: APIRouter  # the domain's routes, relative to the prefix
    title: str | None = None  # `info.title` of the contract; by default `<name> API`
    api_version: str | None = None  # `info.version` of the contract; by default the version of the service

    def __post_init__(self) -> None:
        if not re.fullmatch(r"[a-z]+", self.name):
            raise ValueError(f"Domain name '{self.name}' must be one lowercase word, no hyphens (api-design.md)")
        if not re.fullmatch(r"[A-Z]{2,5}", self.error_prefix):
            raise ValueError(f"Error prefix '{self.error_prefix}' must be 2 to 5 uppercase letters (errors.md)")

    @property
    def prefix(self) -> str:
        return f"/{self.name}/v1"


def validate_domains(domains: Sequence[DomainRoute]) -> None:
    """Names and error prefixes must be unique among the domains of a repository."""
    for label, values in (("name", [d.name for d in domains]), ("error prefix", [d.error_prefix for d in domains])):
        duplicated = sorted({v for v in values if values.count(v) > 1})
        if duplicated:
            raise ValueError(f"Domain {label} must be unique; repeated: {', '.join(duplicated)}")


def create_domain_app(domain: DomainRoute, *, version: str, readiness_checks: Mapping[str, ReadinessCheck]) -> FastAPI:
    app = FastAPI(
        title=domain.title or f"{domain.name} API",
        version=domain.api_version or version,
        docs_url="/docs",
        openapi_url="/openapi.json",
        redoc_url=None,
    )
    app.state.error_prefix = domain.error_prefix
    app.state.readiness_checks = readiness_checks
    register_error_handlers(app)
    # /<name>/v1/healthz/* answer, but they are not part of the contract, so they stay out of its OpenAPI document.
    app.include_router(health_router, include_in_schema=False)
    app.include_router(domain.router)
    return app
