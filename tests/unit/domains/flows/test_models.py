from pathlib import Path

import pytest

from src.domains.flows.models import (
    CompletedNode,
    FlowResult,
    FlowVerdict,
    NodeKind,
    NodeResult,
    Page,
    RequestedMode,
    RunContext,
    StepOutcome,
)


@pytest.mark.parametrize(("total", "size", "pages"), [(0, 20, 0), (1, 20, 1), (20, 20, 1), (21, 20, 2)])
def test_page_count(total: int, size: int, pages: int) -> None:
    assert Page[int](items=(), page=1, size=size, total=total).pages == pages


def _completed(node_id: str, kind: NodeKind) -> CompletedNode:
    return CompletedNode(
        node_id=node_id,
        kind=kind,
        outcome=StepOutcome.PASSED,
        result=NodeResult(ok=True),
        node_version="1.0.0",
        node_content_sha256="0" * 64,
        model_name=None,
        weights_sha256=None,
    )


COMPLETED = (
    _completed("inspect", NodeKind.PDF_INSPECT),
    _completed("ocrA", NodeKind.OCR),
    _completed("ocrB", NodeKind.OCR),
)


def test_first_of_in_a_run_context() -> None:
    context = RunContext(
        job_id="job",
        owner="owner",
        input_path=Path("in.pdf"),
        output_path=Path("out.pdf"),
        input_sha256="a" * 64,
        fine_detail=False,
        requested_mode=RequestedMode.AUTO,
        mode=None,
        output_sha256=None,
        completed=COMPLETED,
    )

    first = context.first_of(NodeKind.OCR)
    assert first is not None
    assert first.node_id == "ocrA"
    assert context.first_of(NodeKind.HTR) is None


def test_first_of_in_a_flow_result() -> None:
    result = FlowResult(
        verdict=FlowVerdict.COMPLETED,
        reasons=(),
        flow_id="ocrStandard",
        flow_version="1.0.0",
        mode=None,
        completed=COMPLETED,
        output_sha256=None,
    )

    found = result.first_of(NodeKind.PDF_INSPECT)
    assert found is not None
    assert found.node_id == "inspect"
    assert result.first_of(NodeKind.ANTIVIRUS_SCAN) is None
