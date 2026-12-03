import inspect
from dataclasses import replace

import pytest

from src.domains.flows.errors import (
    AuthorCannotDecideError,
    IdempotencyConflictError,
    InvalidFlowError,
    NodeInUseError,
    VersionNotFoundError,
    WeightsNotFoundError,
    WrongStateError,
)
from src.domains.flows.models import (
    ContractState,
    DecisionKind,
    FlowState,
    ModelRef,
    NewDecision,
    NewFlow,
    NodeKind,
)
from src.domains.flows.ports import ContractRegistry
from src.domains.flows.services.create_flow_version import CreateFlowVersion
from src.domains.flows.services.decide_node_contract import DecideNodeContractVersion
from tests.unit.domains.flows.fakes import (
    BOOTSTRAP_BRANCHES,
    BOOTSTRAP_HEAD,
    BOOTSTRAP_TAIL,
    FakeModelStore,
    FakeRegistry,
    clock,
    registry_with_bootstrap_nodes,
    stored_flow,
    stored_node,
)

KEY = "5f2d7c1a-0b3e-4f6a-8d9c-2e1b0a9f8e7d"
WEIGHTS = "d" * 64
PROMPT = "e" * 64
APPROVE = NewDecision(DecisionKind.APPROVED, "Looks right.")
REJECT = NewDecision(DecisionKind.REJECTED, "Not needed.")
RETIRE = NewDecision(DecisionKind.RETIRED, "Replaced.")


def _registry_with(state: ContractState = ContractState.DRAFT, kind: NodeKind = NodeKind.CAPTURE_CHECK) -> FakeRegistry:
    registry = FakeRegistry()
    node = stored_node("node", kind, state=state, author="alice")
    if kind in {NodeKind.VISION_LAYOUT, NodeKind.HTR, NodeKind.AI_ANALYSIS}:
        node = replace(node, model=ModelRef("m", WEIGHTS, "MIT"))
    if kind == NodeKind.AI_ANALYSIS:
        node = replace(node, params={"promptSha256": PROMPT})
    registry.nodes[("node", "1.0.0")] = node
    return registry


async def _decide(
    registry: FakeRegistry, decision: NewDecision, decider: str = "bob", store: FakeModelStore | None = None
):  # noqa: ANN202
    service = DecideNodeContractVersion(registry, store or FakeModelStore(), clock)
    return await service.execute(decider, KEY, "node", "1.0.0", decision)


@pytest.mark.req("REQ-FLOW-009")
async def test_another_identity_approves() -> None:
    registry = _registry_with()
    approved = await _decide(registry, APPROVE)
    assert approved.state == ContractState.APPROVED
    assert approved.decision is not None
    assert (approved.decision.decided_by, approved.decision.comment) == ("bob", "Looks right.")


@pytest.mark.req("REQ-FLOW-009")
async def test_the_author_cannot_decide() -> None:
    with pytest.raises(AuthorCannotDecideError):
        await _decide(_registry_with(), APPROVE, decider="alice")


@pytest.mark.req("REQ-FLOW-009")
async def test_a_decided_version_cannot_be_decided_again() -> None:
    registry = _registry_with()
    await _decide(registry, REJECT)
    with pytest.raises(WrongStateError):
        await DecideNodeContractVersion(registry, FakeModelStore(), clock).execute(
            "carol", KEY, "node", "1.0.0", APPROVE
        )


@pytest.mark.req("REQ-FLOW-009")
async def test_approving_twice_with_another_key_is_a_wrong_state() -> None:
    registry = _registry_with()
    await _decide(registry, APPROVE)
    with pytest.raises(WrongStateError):
        await DecideNodeContractVersion(registry, FakeModelStore(), clock).execute(
            "bob", "other-key", "node", "1.0.0", APPROVE
        )


@pytest.mark.req("REQ-FLOW-015")
async def test_an_unknown_version_is_not_found() -> None:
    with pytest.raises(VersionNotFoundError):
        await _decide(FakeRegistry(), APPROVE)


async def test_a_replay_answers_the_stored_version() -> None:
    registry = _registry_with()
    first = await _decide(registry, APPROVE)
    assert await _decide(registry, APPROVE) == first
    with pytest.raises(IdempotencyConflictError):
        await _decide(registry, NewDecision(DecisionKind.APPROVED, "Other comment."))


@pytest.mark.req("REQ-FLOW-007")
@pytest.mark.parametrize("kind", [NodeKind.VISION_LAYOUT, NodeKind.HTR, NodeKind.AI_ANALYSIS])
async def test_approving_needs_the_weights_file(kind: NodeKind) -> None:
    registry = _registry_with(kind=kind)
    with pytest.raises(WeightsNotFoundError):
        await _decide(registry, APPROVE, store=FakeModelStore(prompts={PROMPT}))
    assert registry.nodes[("node", "1.0.0")].state == ContractState.DRAFT


@pytest.mark.req("REQ-FLOW-007")
async def test_the_language_model_also_needs_its_prompt_file() -> None:
    with pytest.raises(WeightsNotFoundError):
        await _decide(_registry_with(kind=NodeKind.AI_ANALYSIS), APPROVE, store=FakeModelStore(weights={WEIGHTS}))
    approved = await _decide(
        _registry_with(kind=NodeKind.AI_ANALYSIS), APPROVE, store=FakeModelStore({WEIGHTS}, {PROMPT})
    )
    assert approved.state == ContractState.APPROVED


@pytest.mark.req("REQ-FLOW-019")
async def test_retiring_an_approved_version() -> None:
    retired = await _decide(_registry_with(ContractState.APPROVED), RETIRE)
    assert retired.state == ContractState.RETIRED
    assert retired.retirement is not None
    assert retired.retirement.decided_by == "bob"


@pytest.mark.req("REQ-FLOW-019")
async def test_retiring_needs_an_approved_version_and_another_identity() -> None:
    with pytest.raises(WrongStateError):
        await _decide(_registry_with(ContractState.DRAFT), RETIRE)
    with pytest.raises(AuthorCannotDecideError):
        await _decide(_registry_with(ContractState.APPROVED), RETIRE, decider="alice")


@pytest.mark.req("REQ-FLOW-019")
async def test_a_node_of_the_active_flow_cannot_be_retired_and_a_retired_one_cannot_be_used() -> None:
    registry = registry_with_bootstrap_nodes()
    registry.flows[("ocrStandard", "1.0.0")] = stored_flow("1.0.0", FlowState.ACTIVE)
    with pytest.raises(NodeInUseError):
        await DecideNodeContractVersion(registry, FakeModelStore(), clock).execute("bob", KEY, "ocr", "1.0.0", RETIRE)

    registry.flows.clear()
    await DecideNodeContractVersion(registry, FakeModelStore(), clock).execute("bob", KEY, "ocr", "1.0.0", RETIRE)
    new = NewFlow("ocrStandard", "1.1.0", BOOTSTRAP_HEAD, BOOTSTRAP_BRANCHES, BOOTSTRAP_TAIL, "Uses a retired node.")
    with pytest.raises(InvalidFlowError):
        await CreateFlowVersion(registry, clock).execute("alice", KEY, new)


@pytest.mark.req("REQ-FLOW-020")
def test_the_registry_cannot_delete() -> None:
    names = [name for name, _ in inspect.getmembers(ContractRegistry)]
    assert not [name for name in names if name.startswith(("delete", "remove"))]
