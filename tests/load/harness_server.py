"""In-process hexagonal load-test harness for DGA-Digital-OCR.

Runs the real FastAPI application, middleware, JobUploadRoute, DiskWorkFiles,
PikepdfInspector, domain services, and worker pool (`ocr_max_running_jobs=4`),
replacing only the four external infrastructure ports (Postgres, ClamAV,
OCRmyPDF, and veraPDF) in `src.container`.
"""

import sys
from pathlib import Path

import uvicorn
from pydantic import SecretStr

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import src.adapters.ocr.http.route as ocr_route_module  # noqa: E402
import src.container as container  # noqa: E402
import src.core.settings as settings_module  # noqa: E402
import src.infrastructure.http.health as health_module  # noqa: E402
import src.main as main_module  # noqa: E402
from tests.fakes.ocr_harness import (  # noqa: E402
    ConcurrentInMemoryJobs,
    SimulatedOcrEngine,
    SimulatedPdfaValidator,
    SimulatedVirusScanner,
)

WORK_DIR = REPO_ROOT / ".tmp_load_work"


async def _ok_ping() -> None:
    return None


def build_harness_settings(work_dir: Path) -> settings_module.Settings:
    work_dir.mkdir(parents=True, exist_ok=True)
    return settings_module.Settings(
        ocr_work_dir=str(work_dir),
        ocr_max_running_jobs=4,
        ocr_poll_interval_seconds=0.2,
        ocr_engine_threads=2,
        environment="loadtest",
        log_level="WARNING",
        postgres_url=SecretStr("postgresql+asyncpg://stub:stub@localhost:5432/stub"),
        clamav_enabled=False,
    )


def wire_harness(work_dir: Path = WORK_DIR) -> None:
    """Patch settings across all importers and external container ports before creating the FastAPI app."""
    harness_settings = build_harness_settings(work_dir)
    jobs_repo = ConcurrentInMemoryJobs()
    scanner = SimulatedVirusScanner()
    ocr_engine = SimulatedOcrEngine()
    validator = SimulatedPdfaValidator()

    def _get_harness_settings() -> settings_module.Settings:
        return harness_settings

    for module in (settings_module, container, main_module, health_module, ocr_route_module):
        module.get_settings = _get_harness_settings  # type: ignore[attr-defined]

    for member in vars(container).values():
        if callable(member) and hasattr(member, "cache_clear"):
            member.cache_clear()

    container.get_job_repository = lambda: jobs_repo  # type: ignore[assignment]
    container.get_virus_scanner = lambda: scanner  # type: ignore[assignment]
    container.get_ocr_engine = lambda: ocr_engine  # type: ignore[assignment]
    container.get_pdfa_validator = lambda: validator  # type: ignore[assignment]
    container._ping_registry = _ok_ping


def main() -> None:
    wire_harness()
    uvicorn.run(main_module.create_app(), host="127.0.0.1", port=8006, log_level="warning")


if __name__ == "__main__":
    main()
