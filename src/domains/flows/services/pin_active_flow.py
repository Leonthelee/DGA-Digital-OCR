from src.domains.flows.errors import NoActiveFlowError
from src.domains.flows.models import PinnedFlow
from src.domains.flows.ports import ContractRegistry


class PinActiveFlow:
    """The active version of a flow with its node versions, pinned to a job when it is created (REQ-FLOW-011)."""

    def __init__(self, registry: ContractRegistry, flow_id: str) -> None:
        self._registry = registry
        self._flow_id = flow_id

    async def execute(self) -> PinnedFlow:
        flow = await self._registry.active_flow(self._flow_id)
        if flow is None:
            raise NoActiveFlowError(self._flow_id)
        refs = (*flow.head, *flow.branches.normalized, *flow.branches.old_handwriting, *flow.tail)
        return PinnedFlow(flow=flow, nodes=await self._registry.get_node_versions(refs))
