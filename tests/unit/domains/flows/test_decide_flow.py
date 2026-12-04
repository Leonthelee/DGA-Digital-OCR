import pytest

from src.domains.flows.errors import (
    AuthorCannotDecideError,
    FlowReferencesUnapprovedNodeError,
    InvalidFieldError,
    WrongStateError,
)
from src.domains.flows.models import ContractState, DecisionKind, FlowState, NewDecision, NodeKind
from src.domains.flows.services.decide_flow import DecideFlowVersion
from tests.unit.domains.flows.fakes import FakeRegistry, clock, registry_with_bootstrap_nodes, stored_flow, stored_node

KEY = "0c9a8b7d-6e5f-4a3b-9c2d-1e0f9a8b7c6d"
APPROVE = NewDecision(DecisionKind.APPROVED, "Ready.")
REJECT = NewDecision(DecisionKind.REJECTED, "Not now.")


def _registry() -> FakeRegistry:
    registry = registry_with_bootstrap_nodes()
    registry.flows[("ocrStandard", "1.0.0")] = stored_flow("1.0.0", FlowState.ACTIVE, author="migration")
    registry.flows[("ocrStandard", "1.1.0")] = stored_flow("1.1.0", FlowState.DRAFT)
    return registry


async def _decide(registry: FakeRegistry, decision: NewDecision, decider: str = "bob"):  # noqa: ANN202
    return await DecideFlowVersion(registry, clock).execute(decider, KEY, "ocrStandard", "1.1.0", decision)


@pytest.mark.req("REQ-FLOW-010")
async def test_approving_activates_and_supersedes_the_previous_one_in_one_call() -> None:
    registry = _registry()
    activated = await _decide(registry, APPROVE)

    assert activated.state == FlowState.ACTIVE
    assert registry.flows[("ocrStandard", "1.0.0")].state == FlowState.SUPERSEDED
    assert registry.flow_decisions == [("ocrStandard", "1.1.0", FlowState.ACTIVE, "1.0.0")]


@pytest.mark.req("REQ-FLOW-010")
async def test_rejecting_keeps_the_active_one() -> None:
    registry = _registry()
    rejected = await _decide(registry, REJECT)
    assert rejected.state == FlowState.REJECTED
    assert registry.flows[("ocrStandard", "1.0.0")].state == FlowState.ACTIVE


@pytest.mark.req("REQ-FLOW-009")
async def test_a_node_not_approved_blocks_the_approval() -> None:
    registry = _registry()
    registry.nodes[("ocr", "1.0.0")] = stored_node("ocr", NodeKind.OCR, state=ContractState.DRAFT)
    with pytest.raises(FlowReferencesUnapprovedNodeError):
        await _decide(registry, APPROVE)


@pytest.mark.req("REQ-FLOW-009")
async def test_a_flow_is_never_retired() -> None:
    with pytest.raises(InvalidFieldError):
        await _decide(_registry(), NewDecision(DecisionKind.RETIRED, "No."))


@pytest.mark.req("REQ-FLOW-009")
async def test_the_author_cannot_decide_and_a_decided_flow_stays_decided() -> None:
    registry = _registry()
    with pytest.raises(AuthorCannotDecideError):
        await _decide(registry, APPROVE, decider="alice")
    await _decide(registry, REJECT)
    with pytest.raises(WrongStateError):
        await DecideFlowVersion(registry, clock).execute("carol", "k2", "ocrStandard", "1.1.0", APPROVE)
