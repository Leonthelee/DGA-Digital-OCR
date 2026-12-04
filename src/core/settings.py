"""Typed configuration. Every sensitive value arrives through the environment (.env, Secret or ConfigMap)."""

import tempfile
from functools import lru_cache
from pathlib import Path
from typing import Self

from pydantic import BaseModel, Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class DependencyResilience(BaseModel):
    """Timeouts, retries, circuit breaker and concurrency for ONE dependency. See .claude/rules/resilience.md.

    Every value has a default and can be overridden per environment, per dependency, through nested variables:
    `APP_RESILIENCE__SQLSERVER__READ_TIMEOUT_SECONDS=90`. These are the defaults of an HTTP dependency; the
    subclasses below change only what differs, so a partial override keeps the dependency's other defaults.
    """

    connect_timeout_seconds: float = Field(default=5, gt=0)
    read_timeout_seconds: float = Field(default=30, gt=0)  # for databases: the query / statement timeout
    total_timeout_seconds: float = Field(default=60, gt=0)

    retry_max_attempts: int = Field(default=3, ge=1)  # 1 = no retries
    retry_initial_wait_seconds: float = Field(default=0.5, gt=0)
    retry_wait_multiplier: float = Field(default=2, ge=1)
    retry_max_wait_seconds: float = Field(default=30, gt=0)

    breaker_failure_threshold: int = Field(default=5, ge=1)
    breaker_reset_seconds: float = Field(default=30, gt=0)

    max_concurrency: int = Field(default=20, ge=1)

    @model_validator(mode="after")
    def _check_ordering(self) -> Self:
        if self.total_timeout_seconds < self.connect_timeout_seconds:
            raise ValueError("total_timeout_seconds must be >= connect_timeout_seconds")
        if self.retry_max_wait_seconds < self.retry_initial_wait_seconds:
            raise ValueError("retry_max_wait_seconds must be >= retry_initial_wait_seconds")
        return self


class MongoResilience(DependencyResilience):
    connect_timeout_seconds: float = Field(default=10, gt=0)


class PostgresResilience(DependencyResilience):
    connect_timeout_seconds: float = Field(default=10, gt=0)


class SqlServerResilience(DependencyResilience):
    """Legacy and slow: longer timeouts."""

    connect_timeout_seconds: float = Field(default=15, gt=0)
    read_timeout_seconds: float = Field(default=60, gt=0)
    total_timeout_seconds: float = Field(default=90, gt=0)


class RedisResilience(DependencyResilience):
    """A cache must never slow the request down: very short timeouts and no retries."""

    connect_timeout_seconds: float = Field(default=1, gt=0)
    read_timeout_seconds: float = Field(default=0.25, gt=0)
    total_timeout_seconds: float = Field(default=1, gt=0)
    retry_max_attempts: int = Field(default=1, ge=1)


class ResilienceSettings(BaseModel):
    # Total time a request may take. Keep it BELOW the KrakenD timeout so the API can answer with its own error.
    request_deadline_seconds: float = Field(default=55, gt=0)

    http: DependencyResilience = Field(default_factory=DependencyResilience)
    mongo: MongoResilience = Field(default_factory=MongoResilience)
    postgres: PostgresResilience = Field(default_factory=PostgresResilience)
    sqlserver: SqlServerResilience = Field(default_factory=SqlServerResilience)
    redis: RedisResilience = Field(default_factory=RedisResilience)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="APP_", env_nested_delimiter="__", extra="ignore")

    # Service identity. The repository serves the `ocr` domain, registered in `src/main.py` with its own error prefix.
    service_name: str = "ocr"
    error_prefix: str = "OCR"  # only for errors that belong to no domain (for example an unknown path at the root)
    version: str = "0.1.0"
    environment: str = "local"
    log_level: str = "INFO"
    readiness_timeout_seconds: float = Field(default=5.0, gt=0)  # per dependency check

    resilience: ResilienceSettings = Field(default_factory=ResilienceSettings)

    # Job registry (Postgres, decision 10). Filled in through the environment, never in code.
    postgres_url: SecretStr = SecretStr("")
    postgres_pool_size: int = Field(default=10, ge=1)

    # ClamAV. The scan fails closed: disabled or not configured means "unavailable", never "clean".
    clamav_enabled: bool = True
    clamav_host: str = ""
    clamav_port: int = Field(default=3310, ge=1, le=65535)  # standard port of clamd
    clamav_timeout_seconds: float = Field(default=30, gt=0)  # each network wait (connect, each block sent)
    clamav_total_timeout_seconds: float = Field(default=240, gt=0)  # the whole scan, verdict included
    retry_after_seconds: int = Field(default=10, gt=0)  # value of Retry-After on 503

    # OCR jobs: defaults of specs/design/ocr/dependencies.md, decisions 12 and 13.
    ocr_work_dir: str = str(Path(tempfile.gettempdir()) / "ocr")  # input and output PDFs, one folder per job
    ocr_language: str = "spa"
    ocr_pdfa_level: str = Field(default="2b", pattern=r"^[123]b$")
    ocr_max_file_bytes: int = Field(default=536_870_912, gt=0)  # 512 MiB
    ocr_max_pages: int = Field(default=1000, ge=1)
    ocr_max_running_jobs: int = Field(default=4, ge=1)
    ocr_job_timeout_seconds: float = Field(default=1800, gt=0)  # 30 minutes, the whole job
    ocr_result_ttl_seconds: int = Field(default=86_400, gt=0)  # 24 hours
    ocr_idempotency_ttl_seconds: int = Field(default=86_400, gt=0)  # 24 hours
    ocr_poll_interval_seconds: float = Field(default=1.0, gt=0)  # idle workers look for queued jobs this often
    ocr_sweep_interval_seconds: float = Field(default=300, gt=0)  # how often expired results are purged
    ocr_engine_threads: int = Field(default=2, ge=1)  # CPU threads of one OCR run (`ocrmypdf --jobs`)
    ocrmypdf_command: str = "ocrmypdf"
    verapdf_command: str = "verapdf"
    verapdf_timeout_seconds: float = Field(default=300, gt=0)

    # Flows: the flow pinned to new OCR jobs, the read-only store of weights and prompts, and the time the engine
    # waits beyond a node's own `timeoutSeconds` before it cuts the node (specs/implementation/flows/index.md).
    flows_ocr_flow_id: str = Field(default="ocrStandard", pattern=r"^[a-z][a-zA-Z0-9]{1,39}$")
    model_dir: str = "/models"
    flows_node_grace_seconds: float = Field(default=5.0, gt=0)

    # Vision: when true, the detector node logs the device it runs on at startup (cpu or cuda).
    vision_device_check: bool = False

    # Network and observability.
    cors_origins: str = ""  # comma separated list of allowed origins
    cors_origin_regex: str = ""
    sentry_dsn: SecretStr = SecretStr("")

    otel_exporter_otlp_endpoint: str = ""

    @model_validator(mode="after")
    def _check_clamav_timeouts(self) -> Self:
        if self.clamav_total_timeout_seconds < self.clamav_timeout_seconds:
            raise ValueError("clamav_total_timeout_seconds must be >= clamav_timeout_seconds")
        return self

    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
