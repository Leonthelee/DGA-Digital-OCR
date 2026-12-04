import pytest

from src.domains.flows.errors import NoActiveFlowError, RunNotFoundError
from src.domains.flows.models import FlowState, PinnedFlow, RequestedMode
from src.domains.flows.services.get_flow_run import GetFlowRun
from src.domains.flows.services.pin_active_flow import PinActiveFlow
from src.domains.flows.services.start_flow_run import StartFlowRun
from tests.unit.domains.flows.fakes import FakeRunRepository, clock, registry_with_bootstrap_nodes, stored_flow

JOB = "0f1e2d3c-4b5a-4968-8776-5a4b3c2d1e0f"


@pytest.mark.req("REQ-FLOW-011")
async def test_pinning_needs_an_active_flow() -> None:
    registry = registry_with_bootstrap_nodes()
    registry.flows[("ocrStandard", "1.0.0")] = stored_flow("1.0.0", FlowState.SUPERSEDED)
    with pytest.raises(NoActiveFlowError):
        await PinActiveFlow(registry, "ocrStandard").execute()


@pytest.mark.req("REQ-FLOW-011")
async def test_pinning_loads_the_nodes_of_the_active_flow() -> None:
    registry = registry_with_bootstrap_nodes()
    registry.flows[("ocrStandard", "1.0.0")] = stored_flow("1.0.0", FlowState.SUPERSEDED)
    registry.flows[("ocrStandard", "1.1.0")] = stored_flow("1.1.0", FlowState.ACTIVE)

    pinned = await PinActiveFlow(registry, "ocrStandard").execute()

    assert pinned.flow.version == "1.1.0"
    assert set(pinned.nodes) == {node_id for node_id, _ in registry.nodes}


async def _started_run() -> FakeRunRepository:
    runs = FakeRunRepository()
    pinned = PinnedFlow(stored_flow("1.0.0", FlowState.ACTIVE), {})
    await StartFlowRun(runs, clock).execute(pinned, JOB, "alice", RequestedMode.AUTO, "i" * 64)
    return runs


@pytest.mark.req("REQ-FLOW-015")
async def test_one_reads_only_ones_own_run() -> None:
    runs = await _started_run()
    run = await GetFlowRun(runs).execute("alice", JOB)
    assert (run.flow_id, run.flow_version, run.mode) == ("ocrStandard", "1.0.0", None)


@pytest.mark.req("REQ-FLOW-015")
@pytest.mark.parametrize(
    ("owner", "job_id"),
    [("bob", JOB), ("alice", "1a2b3c4d-0000-4000-8000-000000000000"), ("alice", "not-a-uuid")],
)
async def test_a_stranger_an_unknown_run_and_a_bad_id_get_the_same_answer(owner: str, job_id: str) -> None:
    with pytest.raises(RunNotFoundError):
        await GetFlowRun(await _started_run()).execute(owner, job_id)
