"""Composition root: the only place that chooses concrete implementations for each port.

Routers obtain services through FastAPI dependencies that call the factories below. Settings are read here and nowhere
else: services receive plain values.
"""

import asyncio
from datetime import UTC, datetime
from functools import lru_cache
from pathlib import Path
from uuid import uuid4

import anyio
from sqlalchemy.ext.asyncio import AsyncEngine

from src.core.health import ReadinessCheck
from src.core.settings import get_settings
from src.domains.flows.models import NodeKind
from src.domains.flows.nodes.mode_router import ModeRouterNode
from src.domains.flows.ports import NodeRunner
from src.domains.flows.services.create_flow_version import CreateFlowVersion
from src.domains.flows.services.create_node_contract_version import CreateNodeContractVersion
from src.domains.flows.services.decide_flow import DecideFlowVersion
from src.domains.flows.services.decide_node_contract import DecideNodeContractVersion
from src.domains.flows.services.get_flow_run import GetFlowRun
from src.domains.flows.services.get_flow_version import GetFlowVersion
from src.domains.flows.services.get_node_contract_version import GetNodeContractVersion
from src.domains.flows.services.list_flow_versions import ListFlowVersions
from src.domains.flows.services.list_node_contract_versions import ListNodeContractVersions
from src.domains.flows.services.pin_active_flow import PinActiveFlow
from src.domains.flows.services.run_flow import RunFlow
from src.domains.flows.services.start_flow_run import StartFlowRun
from src.domains.ocr.models import OcrLimits
from src.domains.ocr.services.create_ocr_job import CreateOcrJob
from src.domains.ocr.services.get_ocr_job import GetOcrJob
from src.domains.ocr.services.get_ocr_job_result import GetOcrJobResult
from src.domains.ocr.services.housekeeping import ClearWorkFolder, PurgeExpiredResults, RecoverUnfinishedJobs
from src.domains.ocr.services.process_next_job import ProcessNextJob
from src.domains.vision.services.get_vision_annotations import GetVisionAnnotations
from src.infrastructure.datasources import postgres
from src.infrastructure.datasources.clamd import ClamdClient
from src.repositories.flows.disk_file_hasher import DiskFileHasher
from src.repositories.flows.disk_model_store import DiskModelStore
from src.repositories.flows.postgres_registry import PostgresContractRegistry
from src.repositories.flows.postgres_runs import PostgresRunRepository
from src.repositories.ocr.clamav_scanner import ClamavScanner
from src.repositories.ocr.disk_work_files import DiskWorkFiles
from src.repositories.ocr.ocrmypdf_engine import OcrmypdfEngine
from src.repositories.ocr.pikepdf_inspector import PikepdfInspector
from src.repositories.ocr.postgres_jobs import PostgresJobRepository
from src.repositories.ocr.verapdf_validator import VerapdfValidator
from src.repositories.vision.postgres_annotations import PostgresAnnotationRepository


def _now() -> datetime:
    return datetime.now(UTC)


def _new_job_id() -> str:
    return str(uuid4())


@lru_cache
def get_work_signal() -> asyncio.Event:
    """Set when a job is queued, so an idle worker starts at once instead of waiting for the next poll."""
    return asyncio.Event()


def wake_workers() -> None:
    get_work_signal().set()


@lru_cache
def get_limits() -> OcrLimits:
    settings = get_settings()
    return OcrLimits(
        max_file_bytes=settings.ocr_max_file_bytes,
        max_pages=settings.ocr_max_pages,
        job_timeout_seconds=settings.ocr_job_timeout_seconds,
        result_ttl_seconds=settings.ocr_result_ttl_seconds,
        idempotency_ttl_seconds=settings.ocr_idempotency_ttl_seconds,
        retry_after_seconds=settings.retry_after_seconds,
        language=settings.ocr_language,
    )


@lru_cache
def get_engine() -> AsyncEngine:
    settings = get_settings()
    resilience = settings.resilience.postgres
    return postgres.create_engine(
        settings.postgres_url.get_secret_value(),
        pool_size=settings.postgres_pool_size,
        connect_timeout_seconds=resilience.connect_timeout_seconds,
        statement_timeout_seconds=resilience.read_timeout_seconds,
    )


@lru_cache
def get_job_repository() -> PostgresJobRepository:
    return PostgresJobRepository(postgres.session_factory(get_engine()), get_settings().retry_after_seconds)


@lru_cache
def get_work_files() -> DiskWorkFiles:
    return DiskWorkFiles(Path(get_settings().ocr_work_dir))


@lru_cache
def get_inspector() -> PikepdfInspector:
    # Parsing a PDF is CPU work in a thread: one per running job, plus one for the requests that receive files.
    return PikepdfInspector(anyio.CapacityLimiter(get_settings().ocr_max_running_jobs + 1))


@lru_cache
def get_clamd_client() -> ClamdClient | None:
    settings = get_settings()
    if not settings.clamav_enabled or not settings.clamav_host:
        return None  # disabled or not configured: the scanner fails closed
    return ClamdClient(
        host=settings.clamav_host,
        port=settings.clamav_port,
        timeout_seconds=settings.clamav_timeout_seconds,
        total_timeout_seconds=settings.clamav_total_timeout_seconds,
    )


@lru_cache
def get_virus_scanner() -> ClamavScanner:
    return ClamavScanner(get_clamd_client(), get_work_files().blocks)


@lru_cache
def get_ocr_engine() -> OcrmypdfEngine:
    settings = get_settings()
    return OcrmypdfEngine(
        command=settings.ocrmypdf_command,
        language=settings.ocr_language,
        pdfa_level=settings.ocr_pdfa_level,
        threads=settings.ocr_engine_threads,
    )


@lru_cache
def get_pdfa_validator() -> VerapdfValidator:
    settings = get_settings()
    return VerapdfValidator(
        command=settings.verapdf_command,
        pdfa_level=settings.ocr_pdfa_level,
        timeout_seconds=settings.verapdf_timeout_seconds,
    )


@lru_cache
def get_create_ocr_job() -> CreateOcrJob:
    return CreateOcrJob(
        jobs=get_job_repository(),
        files=get_work_files(),
        inspector=get_inspector(),
        scanner=get_virus_scanner(),
        limits=get_limits(),
        clock=_now,
        new_job_id=_new_job_id,
        wake_workers=wake_workers,
    )


@lru_cache
def get_get_ocr_job() -> GetOcrJob:
    return GetOcrJob(jobs=get_job_repository())


@lru_cache
def get_get_ocr_job_result() -> GetOcrJobResult:
    return GetOcrJobResult(get_job=get_get_ocr_job(), files=get_work_files())


@lru_cache
def get_process_next_job() -> ProcessNextJob:
    return ProcessNextJob(
        jobs=get_job_repository(),
        files=get_work_files(),
        inspector=get_inspector(),
        engine=get_ocr_engine(),
        validator=get_pdfa_validator(),
        scanner=get_virus_scanner(),
        limits=get_limits(),
        clock=_now,
    )


@lru_cache
def get_clear_work_folder() -> ClearWorkFolder:
    return ClearWorkFolder(files=get_work_files())


@lru_cache
def get_recover_unfinished_jobs() -> RecoverUnfinishedJobs:
    return RecoverUnfinishedJobs(jobs=get_job_repository(), clock=_now)


def now() -> datetime:
    """The current UTC time, for the application entry point."""
    return _now()


@lru_cache
def get_purge_expired_results() -> PurgeExpiredResults:
    return PurgeExpiredResults(jobs=get_job_repository(), files=get_work_files(), limits=get_limits(), clock=_now)


# ---- flows ---------------------------------------------------------------------------------------------------------
@lru_cache
def get_contract_registry() -> PostgresContractRegistry:
    return PostgresContractRegistry(postgres.session_factory(get_engine()), get_settings().retry_after_seconds)


@lru_cache
def get_run_repository() -> PostgresRunRepository:
    return PostgresRunRepository(postgres.session_factory(get_engine()), get_settings().retry_after_seconds, _now)


@lru_cache
def get_model_store() -> DiskModelStore:
    return DiskModelStore(Path(get_settings().model_dir))


@lru_cache
def get_file_hasher() -> DiskFileHasher:
    return DiskFileHasher()


@lru_cache
def get_create_node_contract_version() -> CreateNodeContractVersion:
    return CreateNodeContractVersion(get_contract_registry(), int(get_settings().ocr_job_timeout_seconds), _now)


@lru_cache
def get_get_node_contract_version() -> GetNodeContractVersion:
    return GetNodeContractVersion(get_contract_registry())


@lru_cache
def get_list_node_contract_versions() -> ListNodeContractVersions:
    return ListNodeContractVersions(get_contract_registry())


@lru_cache
def get_decide_node_contract_version() -> DecideNodeContractVersion:
    return DecideNodeContractVersion(get_contract_registry(), get_model_store(), _now)


@lru_cache
def get_create_flow_version() -> CreateFlowVersion:
    return CreateFlowVersion(get_contract_registry(), _now)


@lru_cache
def get_get_flow_version() -> GetFlowVersion:
    return GetFlowVersion(get_contract_registry())


@lru_cache
def get_list_flow_versions() -> ListFlowVersions:
    return ListFlowVersions(get_contract_registry())


@lru_cache
def get_decide_flow_version() -> DecideFlowVersion:
    return DecideFlowVersion(get_contract_registry(), _now)


@lru_cache
def get_get_flow_run() -> GetFlowRun:
    return GetFlowRun(get_run_repository())


@lru_cache
def get_pin_active_flow() -> PinActiveFlow:
    return PinActiveFlow(get_contract_registry(), get_settings().flows_ocr_flow_id)


@lru_cache
def get_start_flow_run() -> StartFlowRun:
    return StartFlowRun(get_run_repository(), _now)


@lru_cache
def get_node_runners() -> dict[NodeKind, NodeRunner]:
    """The runner of each node kind. `ocr`, `vision` and `extraction` add the runners of their kinds here."""
    return {NodeKind.MODE_ROUTER: ModeRouterNode()}


@lru_cache
def get_run_flow() -> RunFlow:
    return RunFlow(
        runs=get_run_repository(),
        registry=get_contract_registry(),
        hasher=get_file_hasher(),
        runners=get_node_runners(),
        clock=_now,
        grace_seconds=get_settings().flows_node_grace_seconds,
    )


# ---- vision --------------------------------------------------------------------------------------------------------
@lru_cache
def get_annotation_repository() -> PostgresAnnotationRepository:
    return PostgresAnnotationRepository(postgres.session_factory(get_engine()), get_settings().retry_after_seconds)


@lru_cache
def get_get_vision_annotations() -> GetVisionAnnotations:
    return GetVisionAnnotations(
        runs=get_run_repository(), registry=get_contract_registry(), annotations=get_annotation_repository()
    )


async def _ping_registry() -> None:
    await postgres.ping(get_engine())


@lru_cache
def get_readiness_checks() -> dict[str, ReadinessCheck]:
    """Pings of the service's own critical dependencies.

    ClamAV is never here: its failure is answered on each request with its own Problem and `Retry-After`, never by
    taking the pod out of rotation.
    """
    return {"work_folder": get_work_files().check_writable, "job_registry": _ping_registry}


async def shutdown() -> None:
    """Closes what the factories opened. Called when the application stops."""
    if get_engine.cache_info().currsize:
        await get_engine().dispose()
