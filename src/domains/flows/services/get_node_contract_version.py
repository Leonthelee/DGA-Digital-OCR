from src.domains.flows.errors import VersionNotFoundError
from src.domains.flows.models import NodeContractVersion
from src.domains.flows.ports import ContractRegistry


class GetNodeContractVersion:
    """One node contract version (getNodeContractVersion)."""

    def __init__(self, registry: ContractRegistry) -> None:
        self._registry = registry

    async def execute(self, node_id: str, version: str) -> NodeContractVersion:
        found = await self._registry.get_node_version(node_id, version)
        if found is None:
            raise VersionNotFoundError()  # REQ-FLOW-015
        return found
