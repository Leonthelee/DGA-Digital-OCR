import pytest

from src.domains.flows.errors import VersionNotFoundError
from src.domains.flows.models import FlowFilter, FlowState, NodeFilter, NodeKind, PageRequest
from src.domains.flows.services.get_flow_version import GetFlowVersion
from src.domains.flows.services.get_node_contract_version import GetNodeContractVersion
from src.domains.flows.services.list_flow_versions import ListFlowVersions
from src.domains.flows.services.list_node_contract_versions import ListNodeContractVersions
from tests.unit.domains.flows.fakes import registry_with_bootstrap_nodes, stored_flow


@pytest.mark.req("REQ-FLOW-005", "REQ-FLOW-015")
async def test_get_node_version() -> None:
    registry = registry_with_bootstrap_nodes()
    found = await GetNodeContractVersion(registry).execute("ocr", "1.0.0")
    assert found.kind == NodeKind.OCR
    with pytest.raises(VersionNotFoundError):
        await GetNodeContractVersion(registry).execute("ocr", "9.9.9")


@pytest.mark.req("REQ-FLOW-005")
async def test_list_node_versions_passes_filter_and_page() -> None:
    registry = registry_with_bootstrap_nodes()
    page = await ListNodeContractVersions(registry).execute(NodeFilter(kind=NodeKind.OCR), PageRequest(2, 5))
    assert {node.node_id for node in page.items} == {"ocr", "ocrOld"}
    assert (page.page, page.size, page.total) == (2, 5, 2)


@pytest.mark.req("REQ-FLOW-008", "REQ-FLOW-015")
async def test_get_and_list_flow_versions() -> None:
    registry = registry_with_bootstrap_nodes()
    registry.flows[("ocrStandard", "1.0.0")] = stored_flow("1.0.0", FlowState.ACTIVE)
    registry.flows[("ocrStandard", "1.1.0")] = stored_flow("1.1.0", FlowState.DRAFT)

    assert (await GetFlowVersion(registry).execute("ocrStandard", "1.0.0")).state == FlowState.ACTIVE
    with pytest.raises(VersionNotFoundError):
        await GetFlowVersion(registry).execute("other", "1.0.0")
    page = await ListFlowVersions(registry).execute(FlowFilter(state=FlowState.DRAFT), PageRequest(1, 20))
    assert [flow.version for flow in page.items] == ["1.1.0"]
