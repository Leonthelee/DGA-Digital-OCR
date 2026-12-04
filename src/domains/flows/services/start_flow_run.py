from collections.abc import Callable
from datetime import datetime

from src.domains.flows.models import FlowRun, PinnedFlow, RequestedMode
from src.domains.flows.ports import RunRepository


class StartFlowRun:
    """Records the run of a job on the flow version it pinned, before anything runs."""

    def __init__(self, runs: RunRepository, clock: Callable[[], datetime]) -> None:
        self._runs = runs
        self._clock = clock

    async def execute(
        self, pinned: PinnedFlow, job_id: str, owner: str, requested_mode: RequestedMode, input_sha256: str
    ) -> None:
        await self._runs.create(
            FlowRun(
                job_id=job_id,
                owner=owner,
                flow_id=pinned.flow.flow_id,
                flow_version=pinned.flow.version,
                flow_content_sha256=pinned.flow.content_sha256,
                requested_mode=requested_mode,
                mode=None,
                mode_decided_by=None,
                old_handwriting_page_share=None,
                input_sha256=input_sha256,
                output_sha256=None,
                steps=(),
            )
        )
