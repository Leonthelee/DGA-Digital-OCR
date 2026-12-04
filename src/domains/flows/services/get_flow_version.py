from src.domains.flows.errors import VersionNotFoundError
from src.domains.flows.models import FlowVersion
from src.domains.flows.ports import ContractRegistry


class GetFlowVersion:
    """One flow version (getFlowVersion)."""

    def __init__(self, registry: ContractRegistry) -> None:
        self._registry = registry

    async def execute(self, flow_id: str, version: str) -> FlowVersion:
        found = await self._registry.get_flow_version(flow_id, version)
        if found is None:
            raise VersionNotFoundError()  # REQ-FLOW-015
        return found
