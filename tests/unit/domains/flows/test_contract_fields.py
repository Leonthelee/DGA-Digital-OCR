from dataclasses import replace

import pytest

from src.domains.flows.contracts import ON_FAILURE, validate_new_contract
from src.domains.flows.errors import InvalidFieldError
from src.domains.flows.models import Determinism, FailurePolicy, ModelRef, NewNodeContract, NodeKind
from tests.unit.domains.flows.defaults import DEFAULT_PARAMS

MAX_TIMEOUT = 1800
MODEL = ModelRef(name="kraken-spa", weights_sha256="b" * 64, license="Apache-2.0")


def _new(kind: NodeKind = NodeKind.CAPTURE_CHECK, **changes: object) -> NewNodeContract:
    base = NewNodeContract(
        node_id="captureCheck",
        kind=kind,
        version="1.0.0",
        params=DEFAULT_PARAMS[kind],
        model=None,
        determinism=Determinism(seed=0, device="cpu", deterministic=True, raster_dpi=None),
        timeout_seconds=60,
        comment="A version for the tests.",
    )
    return replace(base, **changes)  # type: ignore[arg-type]  # the tests pass the field values of the dataclass


def _pointers(new: NewNodeContract) -> list[str]:
    with pytest.raises(InvalidFieldError) as caught:
        validate_new_contract(new, MAX_TIMEOUT)
    return [issue.field for issue in caught.value.errors]


@pytest.mark.req("REQ-FLOW-001")
def test_a_valid_contract_passes() -> None:
    assert validate_new_contract(_new(), MAX_TIMEOUT) == DEFAULT_PARAMS[NodeKind.CAPTURE_CHECK]


@pytest.mark.req("REQ-FLOW-001")
@pytest.mark.parametrize("version", ["1.0", "01.0.0", "1.0.0-beta", ""])
def test_the_version_is_semantic_without_leading_zeros(version: str) -> None:
    assert _pointers(_new(version=version)) == ["/version"]


@pytest.mark.req("REQ-FLOW-001")
@pytest.mark.parametrize("node_id", ["CaptureCheck", "x", "capture-check"])
def test_the_node_id_pattern(node_id: str) -> None:
    assert _pointers(_new(node_id=node_id)) == ["/nodeId"]


@pytest.mark.req("REQ-FLOW-001")
@pytest.mark.parametrize("comment", ["", "x" * 501])
def test_the_comment_length(comment: str) -> None:
    assert _pointers(_new(comment=comment)) == ["/comment"]


@pytest.mark.req("REQ-FLOW-002")
@pytest.mark.parametrize("timeout", [0, MAX_TIMEOUT + 1])
def test_the_timeout_is_bounded_by_the_job_timeout(timeout: int) -> None:
    assert _pointers(_new(timeout_seconds=timeout)) == ["/timeoutSeconds"]


@pytest.mark.req("REQ-FLOW-001")
def test_determinism_is_mandatory() -> None:
    not_deterministic = Determinism(seed=0, device="cpu", deterministic=False, raster_dpi=None)
    assert _pointers(_new(determinism=not_deterministic)) == ["/determinism/deterministic"]
    bad_seed = Determinism(seed=-1, device="tpu", deterministic=True, raster_dpi=None)
    assert _pointers(_new(determinism=bad_seed)) == ["/determinism/seed", "/determinism/device"]


@pytest.mark.req("REQ-FLOW-002")
def test_the_raster_dpi_belongs_to_the_kinds_that_render_pages() -> None:
    with_dpi = Determinism(seed=0, device="cpu", deterministic=True, raster_dpi=150)
    assert _pointers(_new(determinism=with_dpi)) == ["/determinism/rasterDpi"]
    htr = _new(NodeKind.HTR, node_id="htr", model=MODEL, determinism=replace(with_dpi, raster_dpi=301))
    assert _pointers(htr) == ["/determinism/rasterDpi"]


@pytest.mark.req("REQ-FLOW-002")
def test_the_model_belongs_to_the_kinds_that_use_one() -> None:
    assert _pointers(_new(model=MODEL)) == ["/model"]
    dpi = Determinism(seed=0, device="cpu", deterministic=True, raster_dpi=150)
    assert _pointers(_new(NodeKind.HTR, node_id="htr", determinism=dpi)) == ["/model"]
    bad_hash = replace(MODEL, weights_sha256="xyz")
    assert _pointers(_new(NodeKind.HTR, node_id="htr", determinism=dpi, model=bad_hash)) == ["/model/weightsSha256"]


@pytest.mark.req("REQ-FLOW-002")
def test_the_language_model_temperature_is_zero() -> None:
    params = {**DEFAULT_PARAMS[NodeKind.AI_ANALYSIS], "temperature": 0.1}
    new = _new(NodeKind.AI_ANALYSIS, node_id="aiAnalysis", model=MODEL, params=params)
    assert _pointers(new) == ["/params/temperature"]


@pytest.mark.req("REQ-FLOW-002")
def test_the_failure_policy_is_fixed_by_the_kind() -> None:
    assert ON_FAILURE[NodeKind.CAPTURE_CHECK] == FailurePolicy.REJECT
    assert {ON_FAILURE[kind] for kind in (NodeKind.VISION_LAYOUT, NodeKind.HTR, NodeKind.AI_ANALYSIS)} == {
        FailurePolicy.FLAG
    }
    assert set(ON_FAILURE) == set(NodeKind)
    assert not hasattr(NewNodeContract, "on_failure")  # the body can never set it
