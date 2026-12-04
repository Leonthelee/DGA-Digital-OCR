from uuid import UUID

from src.domains.flows.errors import RunNotFoundError
from src.domains.flows.models import FlowRun
from src.domains.flows.ports import RunRepository


def _is_uuid(value: str) -> bool:
    try:
        UUID(value)
    except ValueError:
        return False
    return True


class GetFlowRun:
    """The manifest of the run of one's own job (getFlowRun)."""

    def __init__(self, runs: RunRepository) -> None:
        self._runs = runs

    async def execute(self, owner: str, job_id: str) -> FlowRun:
        run = await self._runs.get(job_id) if _is_uuid(job_id) else None
        if run is None or run.owner != owner:
            raise RunNotFoundError()  # the three cases share the answer on purpose (REQ-FLOW-015)
        return run
