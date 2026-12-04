from dataclasses import replace

import pytest

from src.domains.flows.composition import RULE_HTR
from src.domains.flows.errors import IdempotencyConflictError, InvalidFlowError, VersionNotNewerError
from src.domains.flows.models import ContractState, FlowBranches, FlowState, NewFlow, NodeKind
from src.domains.flows.services.create_flow_version import CreateFlowVersion
from tests.unit.domains.flows.fakes import (
    BOOTSTRAP_BRANCHES,
    BOOTSTRAP_HEAD,
    BOOTSTRAP_TAIL,
    FakeRegistry,
    clock,
    refs,
    registry_with_bootstrap_nodes,
    stored_flow,
    stored_node,
)

KEY = "8a3b9b8e-2a0e-4b7e-9a9c-6d2f1c0e5b11"
NEW = NewFlow("ocrStandard", "1.1.0", BOOTSTRAP_HEAD, BOOTSTRAP_BRANCHES, BOOTSTRAP_TAIL, "Second version.")


async def _create(registry: FakeRegistry, new: NewFlow = NEW) -> object:
    return await CreateFlowVersion(registry, clock).execute("alice", KEY, new)


@pytest.mark.req("REQ-FLOW-006")
async def test_a_valid_flow_is_created_in_draft() -> None:
    registry = registry_with_bootstrap_nodes()
    created = await CreateFlowVersion(registry, clock).execute("alice", KEY, NEW)
    assert (created.state, created.author) == (FlowState.DRAFT, "alice")


@pytest.mark.req("REQ-FLOW-006")
async def test_a_missing_node_version_breaks_the_flow() -> None:
    registry = registry_with_bootstrap_nodes()
    del registry.nodes[("ocr", "1.0.0")]
    with pytest.raises(InvalidFlowError) as caught:
        await _create(registry)
    assert caught.value.detail == "node ocr version 1.0.0 does not exist"


@pytest.mark.req("REQ-FLOW-019")
async def test_a_retired_node_version_breaks_the_flow() -> None:
    registry = registry_with_bootstrap_nodes()
    registry.nodes[("ocr", "1.0.0")] = stored_node("ocr", NodeKind.OCR, state=ContractState.RETIRED)
    with pytest.raises(InvalidFlowError) as caught:
        await _create(registry)
    assert caught.value.detail == "node ocr version 1.0.0 is retired"


@pytest.mark.req("REQ-FLOW-006")
async def test_a_composition_break_names_the_rule() -> None:
    registry = registry_with_bootstrap_nodes()
    registry.nodes[("htr", "1.0.0")] = stored_node("htr", NodeKind.HTR)
    branches = FlowBranches(refs("captureCheck", "ocr", "htr"), BOOTSTRAP_BRANCHES.old_handwriting)
    with pytest.raises(InvalidFlowError) as caught:
        await _create(registry, replace(NEW, branches=branches))
    assert caught.value.detail == RULE_HTR


@pytest.mark.req("REQ-FLOW-003")
async def test_a_version_not_newer_is_refused() -> None:
    registry = registry_with_bootstrap_nodes()
    registry.flows[("ocrStandard", "1.1.0")] = stored_flow("1.1.0", FlowState.ACTIVE)
    with pytest.raises(VersionNotNewerError):
        await _create(registry)


@pytest.mark.req("REQ-FLOW-004")
async def test_a_replay_answers_the_stored_version() -> None:
    registry = registry_with_bootstrap_nodes()
    first = await _create(registry)
    assert await _create(registry) == first
    assert len(registry.flows) == 1
    with pytest.raises(IdempotencyConflictError):
        await _create(registry, replace(NEW, comment="Other."))
