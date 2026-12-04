from src.domains.flows.models import FlowFilter, FlowVersion, Page, PageRequest
from src.domains.flows.ports import ContractRegistry


class ListFlowVersions:
    """Flow versions, by flow id then version descending (listFlowVersions)."""

    def __init__(self, registry: ContractRegistry) -> None:
        self._registry = registry

    async def execute(self, filter: FlowFilter, page: PageRequest) -> Page[FlowVersion]:
        return await self._registry.list_flow_versions(filter, page)
