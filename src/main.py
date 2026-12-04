import asyncio
import contextlib
from collections.abc import AsyncIterator, Awaitable, Callable, Sequence
from contextlib import asynccontextmanager
from datetime import datetime

import sentry_sdk
from fastapi import FastAPI
from starlette.middleware.cors import CORSMiddleware

from src.adapters.flows.http.router import router as flows_router
from src.adapters.ocr.http.router import router as ocr_router
from src.container import (
    get_clear_work_folder,
    get_process_next_job,
    get_purge_expired_results,
    get_readiness_checks,
    get_recover_unfinished_jobs,
    get_work_signal,
    now,
    shutdown,
)
from src.core.logging import configure_logging, get_logger
from src.core.settings import get_settings
from src.domains.flows.errors import ERROR_PREFIX as FLOW_ERROR_PREFIX
from src.domains.ocr.errors import ERROR_PREFIX as OCR_ERROR_PREFIX
from src.infrastructure.background import run_periodically
from src.infrastructure.http.domain_app import DomainRoute, create_domain_app, validate_domains
from src.infrastructure.http.errors import register_error_handlers
from src.infrastructure.http.health import router as health_router
from src.infrastructure.http.metrics import MetricsMiddleware
from src.infrastructure.http.metrics import router as metrics_router
from src.infrastructure.http.middleware import CorrelationAndAccessLogMiddleware

# The domains this repository serves. Each is mounted at /<name>/v1 with its own OpenAPI document, Swagger UI and
# error prefix.
DOMAINS: list[DomainRoute] = [
    DomainRoute(
        name="ocr",
        error_prefix=OCR_ERROR_PREFIX,
        router=ocr_router,
        title="OCR API",  # info.title and info.version of specs/design/ocr/openapi.yaml
        api_version="1.0.0",
    ),
    DomainRoute(
        name="flows",
        error_prefix=FLOW_ERROR_PREFIX,
        router=flows_router,
        title="Flows API",  # info.title and info.version of specs/design/flows/openapi.yaml
        api_version="1.0.0",
    ),
]

RECOVERY_RETRY_SECONDS = 5
_log = get_logger("lifespan")


async def _work(process: Callable[[], Awaitable[bool]], signal: asyncio.Event, poll_seconds: float) -> None:
    """One worker: runs jobs while there are queued ones, then waits for a new job or the next poll."""
    while True:
        try:
            processed = await process()
        except Exception:  # noqa: BLE001  # boundary: a failing job must not stop the worker
            _log.error("ocr_worker_failed", exc_info=True)
            processed = False
        if processed:
            continue
        with contextlib.suppress(TimeoutError):
            async with asyncio.timeout(poll_seconds):
                await signal.wait()
        signal.clear()


async def _run_jobs(started_at: datetime) -> None:
    """Ends what a previous process left unfinished, then keeps the workers and the purge running."""
    settings = get_settings()
    while True:
        try:
            await get_recover_unfinished_jobs().execute(started_at)
            break
        except Exception:  # noqa: BLE001  # boundary: the registry may still be starting; readiness reports it
            _log.warning("ocr_recovery_postponed", exc_info=True)
            await asyncio.sleep(RECOVERY_RETRY_SECONDS)
    process = get_process_next_job().execute
    signal = get_work_signal()
    async with asyncio.TaskGroup() as group:
        for _ in range(settings.ocr_max_running_jobs):  # bounds the jobs running at once (REQ-OCR-025)
            group.create_task(_work(process, signal, settings.ocr_poll_interval_seconds))
        group.create_task(
            run_periodically(get_purge_expired_results().execute, every_seconds=settings.ocr_sweep_interval_seconds)
        )


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Runs the OCR workers while the application is up; stops them and closes clients on shutdown."""
    started_at = now()
    await get_clear_work_folder().execute()  # before any request: files of this process are never deleted
    jobs = asyncio.create_task(_run_jobs(started_at))
    try:
        yield
    finally:
        jobs.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await jobs
        await shutdown()


def create_app(domains: Sequence[DomainRoute] | None = None) -> FastAPI:
    settings = get_settings()
    selected = DOMAINS if domains is None else domains
    validate_domains(selected)

    configure_logging(
        level=settings.log_level,
        service=settings.service_name,
        version=settings.version,
        environment=settings.environment,
    )
    if settings.sentry_dsn.get_secret_value():
        sentry_sdk.init(
            dsn=settings.sentry_dsn.get_secret_value(), environment=settings.environment, send_default_pii=False
        )

    # The root application only holds what belongs to no domain: health, metrics and the shared middleware.
    app = FastAPI(
        title=settings.service_name,
        version=settings.version,
        docs_url=None,
        openapi_url=None,
        redoc_url=None,
        lifespan=lifespan,
    )
    readiness_checks = get_readiness_checks()
    app.state.error_prefix = settings.error_prefix
    app.state.readiness_checks = readiness_checks
    # The last middleware added is the outermost: the correlation id must exist before metrics run.
    app.add_middleware(MetricsMiddleware)
    app.add_middleware(CorrelationAndAccessLogMiddleware)
    if settings.cors_origin_list() or settings.cors_origin_regex:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors_origin_list(),
            allow_origin_regex=settings.cors_origin_regex or None,
            allow_methods=["GET", "POST", "OPTIONS"],
            allow_headers=["*"],
            allow_credentials=False,
        )
    register_error_handlers(app)

    app.include_router(health_router)  # /healthz/* : Kubernetes probes
    # /metrics is for Prometheus scraping inside the cluster: not in any contract, not routed by KrakenD.
    app.include_router(metrics_router)

    app.state.domain_apps = {}  # name -> the domain's sub-application (handy for tests and tooling)
    for domain in selected:
        sub_app = create_domain_app(domain, version=settings.version, readiness_checks=readiness_checks)
        app.mount(domain.prefix, sub_app)
        app.state.domain_apps[domain.name] = sub_app
    return app


app = create_app()
