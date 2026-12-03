from src.domains.flows.models import NodeContractVersion, NodeFilter, Page, PageRequest
from src.domains.flows.ports import ContractRegistry


class ListNodeContractVersions:
    """Node contract versions, by node id then version descending (listNodeContractVersions)."""

    def __init__(self, registry: ContractRegistry) -> None:
        self._registry = registry

    async def execute(self, filter: NodeFilter, page: PageRequest) -> Page[NodeContractVersion]:
        return await self._registry.list_node_versions(filter, page)
