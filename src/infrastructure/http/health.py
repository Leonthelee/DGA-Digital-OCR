"""Health checks: public (no token) and not part of the design contract.

- Liveness: the process is up. It never touches dependencies.
- Readiness: every registered critical dependency answers within the configured timeout.
"""

import asyncio

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from src.core.health import ReadinessCheck
from src.core.logging import get_logger
from src.core.settings import get_settings

router = APIRouter(tags=["health"])
_log = get_logger("health")


@router.get("/healthz/liveness", operation_id="getLiveness")
def liveness() -> dict[str, str]:
    return {"status": "ok"}


async def _run_check(name: str, check: ReadinessCheck, limit_seconds: float) -> tuple[str, bool]:
    try:
        async with asyncio.timeout(limit_seconds):
            await check()
    except Exception:  # noqa: BLE001  # boundary: any failure of a dependency means "not ready"
        _log.warning("readiness_check_failed", check=name, exc_info=True)
        return name, False
    return name, True


@router.get("/healthz/readiness", operation_id="getReadiness")
async def readiness(request: Request) -> JSONResponse:
    # Checks are registered in the composition root (src/container.py) and attached to `app.state` by
    # `create_app`, so this module never imports the container (infrastructure does not know the domain).
    checks: dict[str, ReadinessCheck] = request.app.state.readiness_checks
    timeout = get_settings().readiness_timeout_seconds
    results = dict(await asyncio.gather(*(_run_check(n, c, timeout) for n, c in checks.items())))
    ready = all(results.values())
    # Only names and ok/failed: never connection details or error messages.
    checks_report = {name: "ok" if ok else "failed" for name, ok in results.items()}
    body = {"status": "ok" if ready else "unavailable", "checks": checks_report}
    return JSONResponse(status_code=200 if ready else 503, content=body)
