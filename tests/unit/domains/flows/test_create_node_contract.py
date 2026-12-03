from dataclasses import replace

import pytest
from structlog.testing import capture_logs

from src.domains.flows.contracts import node_content_sha256
from src.domains.flows.errors import IdempotencyConflictError, InvalidFieldError, VersionNotNewerError
from src.domains.flows.models import ContractState, Determinism, FailurePolicy, NewNodeContract, NodeKind
from src.domains.flows.services.create_node_contract_version import CreateNodeContractVersion
from tests.unit.domains.flows.defaults import DEFAULT_PARAMS
from tests.unit.domains.flows.fakes import FakeRegistry, clock, stored_node

KEY = "3f0c2b9e-6a51-4c55-9d43-1f8a7b8c2d10"
NEW = NewNodeContract(
    node_id="captureCheck",
    kind=NodeKind.CAPTURE_CHECK,
    version="1.1.0",
    params=DEFAULT_PARAMS[NodeKind.CAPTURE_CHECK],
    model=None,
    determinism=Determinism(seed=0, device="cpu", deterministic=True, raster_dpi=None),
    timeout_seconds=600,
    comment="Stricter capture.",
)


def _service(registry: FakeRegistry) -> CreateNodeContractVersion:
    return CreateNodeContractVersion(registry, max_timeout_seconds=1800, clock=clock)


@pytest.mark.req("REQ-FLOW-001", "REQ-FLOW-017")
async def test_a_valid_body_creates_a_draft() -> None:
    registry = FakeRegistry()
    with capture_logs() as logs:
        created = await _service(registry).execute("alice", KEY, NEW)

    assert (created.state, created.on_failure, created.author) == (ContractState.DRAFT, FailurePolicy.REJECT, "alice")
    assert created.content_sha256 == node_content_sha256(
        NEW.node_id, NEW.kind, NEW.version, NEW.params, None, NEW.determinism, 600, FailurePolicy.REJECT
    )
    assert registry.nodes[("captureCheck", "1.1.0")] == created
    assert [log["event"] for log in logs] == ["node_contract_created"]
    assert logs[0]["content_sha256"] == created.content_sha256


@pytest.mark.req("REQ-FLOW-003")
@pytest.mark.parametrize("version", ["1.1.0", "1.0.9"])
async def test_a_version_not_newer_is_refused(version: str) -> None:
    registry = FakeRegistry()
    registry.nodes[("captureCheck", "1.1.0")] = stored_node("captureCheck", NodeKind.CAPTURE_CHECK, version="1.1.0")

    with pytest.raises(VersionNotNewerError):
        await _service(registry).execute("alice", KEY, replace(NEW, version=version))
    assert len(registry.nodes) == 1


@pytest.mark.req("REQ-FLOW-001")
async def test_another_kind_for_an_existing_node_id_is_refused() -> None:
    registry = FakeRegistry()
    registry.nodes[("captureCheck", "1.0.0")] = stored_node("captureCheck", NodeKind.OCR)

    with pytest.raises(InvalidFieldError) as caught:
        await _service(registry).execute("alice", KEY, NEW)
    assert [issue.field for issue in caught.value.errors] == ["/kind"]


@pytest.mark.req("REQ-FLOW-003")
async def test_versions_compare_as_numbers() -> None:
    registry = FakeRegistry()
    registry.nodes[("captureCheck", "1.9.0")] = stored_node("captureCheck", NodeKind.CAPTURE_CHECK, version="1.9.0")

    created = await _service(registry).execute("alice", KEY, replace(NEW, version="1.10.0"))
    assert created.version == "1.10.0"


@pytest.mark.req("REQ-FLOW-004")
async def test_a_replay_answers_the_stored_version() -> None:
    registry = FakeRegistry()
    first = await _service(registry).execute("alice", KEY, NEW)

    again = await _service(registry).execute("alice", KEY, NEW)
    assert again == first
    assert len(registry.nodes) == 1
    with pytest.raises(IdempotencyConflictError):
        await _service(registry).execute("alice", KEY, replace(NEW, comment="Another body."))
