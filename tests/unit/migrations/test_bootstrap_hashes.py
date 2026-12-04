"""The bootstrap rows of the flows migration hash exactly as the code does (index decision 6)."""

import importlib.util
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from src.domains.flows.composition import check_composition
from src.domains.flows.contracts import ON_FAILURE, flow_content_sha256, node_content_sha256, validate_params
from src.domains.flows.models import Determinism, FlowBranches, NewFlow, NodeKind, NodeRef

pytestmark = pytest.mark.req("REQ-FLOW-013")

MIGRATION = (
    Path(__file__).resolve().parents[3] / "migrations" / "postgres" / "versions" / "202612030100_create_flows.py"
)


def _migration() -> ModuleType:
    spec = importlib.util.spec_from_file_location("create_flows", MIGRATION)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


ROWS: dict[str, Any] = _migration().bootstrap_rows()


@pytest.mark.parametrize("node", ROWS["nodes"], ids=[node["node_id"] for node in ROWS["nodes"]])
def test_every_node_hash_matches_the_code(node: dict[str, Any]) -> None:
    kind = NodeKind(node["node_id"])
    assert validate_params(kind, node["params"]) == node["params"]
    assert node["on_failure"] == ON_FAILURE[kind].value
    determinism = Determinism(seed=0, device="cpu", deterministic=True, raster_dpi=None)
    expected = node_content_sha256(
        node["node_id"], kind, "1.0.0", node["params"], None, determinism, 1800, ON_FAILURE[kind]
    )
    assert node["content_sha256"] == expected


def _flow() -> NewFlow:
    sections = ROWS["flow"]["sections"]

    def refs(section: str) -> tuple[NodeRef, ...]:
        return tuple(NodeRef(node_id, "1.0.0") for node_id in sections[section])

    branches = FlowBranches(refs("branch_normalized"), refs("branch_old_handwriting"))
    return NewFlow("ocrStandard", "1.0.0", refs("head"), branches, refs("tail"), "bootstrap")


def test_the_flow_hash_matches_the_code_and_the_flow_is_well_composed() -> None:
    flow = _flow()
    assert ROWS["flow"]["content_sha256"] == flow_content_sha256(
        flow.flow_id, flow.version, flow.head, flow.branches, flow.tail
    )
    kinds = {node["node_id"]: NodeKind(node["node_id"]) for node in ROWS["nodes"]}
    assert check_composition(flow, kinds) is None


def test_the_shape_of_the_bootstrap() -> None:
    assert {node["node_id"] for node in ROWS["nodes"]} == {
        "pdfInspect",
        "modeRouter",
        "captureCheck",
        "ocr",
        "imageFingerprint",
        "pdfaValidate",
        "antivirusScan",
    }
    sections = ROWS["flow"]["sections"]
    assert sections["branch_normalized"] == sections["branch_old_handwriting"] == ["captureCheck", "ocr"]
    migration = _migration()
    assert (migration.AUTHOR, migration.DECIDER, migration.VERSION) == ("migration", "reviewer", "1.0.0")
