import asyncio
from dataclasses import replace

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncEngine

from src.domains.flows.errors import IdempotencyConflictError, RegistryUnavailableError
from src.domains.flows.models import (
    ContractState,
    Decision,
    DecisionKind,
    FlowFilter,
    FlowState,
    FlowVersion,
    NodeContractVersion,
    NodeFilter,
    NodeKind,
    PageRequest,
)
from src.domains.flows.ports import ContractRegistry, TargetKind
from src.infrastructure.datasources.postgres import create_engine, session_factory
from src.repositories.flows.postgres_registry import PostgresContractRegistry
from tests.unit.domains.flows.fakes import NOW, stored_flow, stored_node

pytestmark = pytest.mark.integration


def _node(version: str, author: str = "alice") -> NodeContractVersion:
    node = stored_node("ocr", NodeKind.OCR, state=ContractState.DRAFT, version=version, author=author)
    return replace(node, params={"language": "spa", "pdfaLevel": "2b"})


def _flow(version: str, state: FlowState = FlowState.DRAFT) -> FlowVersion:
    return stored_flow(version, state)


@pytest.mark.req("REQ-FLOW-013")
async def test_the_bootstrap_flow_is_active_after_the_migrations(registry: PostgresContractRegistry) -> None:
    active = await registry.active_flow("ocrStandard")

    assert active is not None
    assert (active.version, active.author) == ("1.0.0", "migration")
    assert active.decision is not None
    assert active.decision.decided_by == "reviewer"
    assert active.branches.normalized == active.branches.old_handwriting
    nodes = await registry.get_node_versions((*active.head, *active.branches.normalized, *active.tail))
    assert len(nodes) == 7
    assert {node.state for node in nodes.values()} == {ContractState.APPROVED}


@pytest.mark.req("REQ-FLOW-017")
async def test_round_trip_and_semantic_order(registry: PostgresContractRegistry) -> None:
    for version in ("1.9.0", "1.10.0"):
        await registry.add_node_version(_node(version), f"key-{version}", "r" * 64)

    found = await registry.get_node_version("ocr", "1.10.0")
    assert found == _node("1.10.0")
    latest = await registry.latest_node_version("ocr")
    assert latest is not None
    assert latest.version == "1.10.0"
    page = await registry.list_node_versions(NodeFilter(node="ocr"), PageRequest(1, 2))
    assert [node.version for node in page.items] == ["1.10.0", "1.9.0"]
    assert page.total == 3
    drafts = await registry.list_node_versions(
        NodeFilter(kind=NodeKind.OCR, state=ContractState.DRAFT), PageRequest(1, 20)
    )
    assert drafts.total == 2


@pytest.mark.req("REQ-FLOW-017")
async def test_a_decision_changes_only_the_state(registry: PostgresContractRegistry) -> None:
    await registry.add_node_version(_node("1.1.0"), "k", "r" * 64)
    decision = Decision(DecisionKind.APPROVED, "bob", NOW, "ok")

    await registry.decide_node_version("ocr", "1.1.0", decision, ContractState.APPROVED, "dk", "d" * 64)

    decided = await registry.get_node_version("ocr", "1.1.0")
    assert decided == replace(_node("1.1.0"), state=ContractState.APPROVED, decision=decision)
    replay = await registry.find_decision_replay(TargetKind.NODE, ("ocr", "1.1.0"), "bob", "dk")
    assert replay is not None
    assert replay.request_sha256 == "d" * 64
    assert not [name for name in dir(ContractRegistry) if name.startswith(("delete", "remove"))]


@pytest.mark.req("REQ-FLOW-010")
async def test_one_active_version_per_flow(registry: PostgresContractRegistry, engine: AsyncEngine) -> None:
    await registry.add_flow_version(_flow("1.1.0"), "fk", "r" * 64)
    decision = Decision(DecisionKind.APPROVED, "bob", NOW, "ok")

    await registry.decide_flow_version("ocrStandard", "1.1.0", decision, FlowState.ACTIVE, "1.0.0", "dk", "d" * 64)

    page = await registry.list_flow_versions(FlowFilter(flow="ocrStandard"), PageRequest(1, 20))
    assert [(flow.version, flow.state) for flow in page.items] == [
        ("1.1.0", FlowState.ACTIVE),
        ("1.0.0", FlowState.SUPERSEDED),
    ]
    with pytest.raises(IntegrityError):
        async with engine.begin() as connection:
            await connection.exec_driver_sql("UPDATE flow_versions SET state = 'active'")


@pytest.mark.req("REQ-FLOW-004")
async def test_replays_and_concurrent_adds(registry: PostgresContractRegistry) -> None:
    await registry.add_node_version(_node("2.0.0"), "same", "r" * 64)
    replay = await registry.find_node_replay("alice", "same")
    assert replay is not None
    assert (replay.request_sha256, replay.resource) == ("r" * 64, _node("2.0.0"))

    results = await asyncio.gather(
        registry.add_node_version(_node("3.0.0"), "race", "s" * 64),
        registry.add_node_version(_node("3.0.0"), "race", "s" * 64),
        return_exceptions=True,
    )
    assert not [result for result in results if isinstance(result, Exception)]
    page = await registry.list_node_versions(NodeFilter(node="ocr"), PageRequest(1, 20))
    assert [node.version for node in page.items].count("3.0.0") == 1
    with pytest.raises(IdempotencyConflictError):
        await registry.add_node_version(_node("4.0.0"), "race", "t" * 64)


@pytest.mark.req("REQ-FLOW-013")
async def test_the_node_of_the_active_flow_is_referenced(registry: PostgresContractRegistry) -> None:
    assert await registry.active_flows_referencing("ocr", "1.0.0")
    assert not await registry.active_flows_referencing("ocr", "9.0.0")


@pytest.mark.req("REQ-FLOW-017")
async def test_an_unreachable_registry_is_unavailable() -> None:
    engine = create_engine(
        "postgresql+asyncpg://ocr:ocr@127.0.0.1:1/ocr",
        pool_size=1,
        connect_timeout_seconds=1,
        statement_timeout_seconds=1,
    )
    try:
        with pytest.raises(RegistryUnavailableError) as caught:
            await PostgresContractRegistry(session_factory(engine), retry_after_seconds=7).active_flow("ocrStandard")
        assert caught.value.retry_after_seconds == 7
    finally:
        await engine.dispose()
