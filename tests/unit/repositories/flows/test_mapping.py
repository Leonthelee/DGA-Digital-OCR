from dataclasses import replace
from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

import pytest

from src.domains.flows.models import (
    ContractState,
    DecisionKind,
    FlowState,
    Mode,
    ModeDecidedBy,
    NodeKind,
    NodeRef,
    RequestedMode,
    Section,
    StepOutcome,
)
from src.repositories.flows.mapping import (
    flow_node_rows,
    flow_rows_to_model,
    node_row_to_model,
    run_rows_to_model,
    to_camel,
    to_snake,
)
from src.repositories.flows.orm_models import (
    ContractDecisionRow,
    FlowRunRow,
    FlowRunStepRow,
    FlowVersionRow,
    NodeContractVersionRow,
)

AT = datetime(2026, 12, 3, tzinfo=UTC)


@pytest.mark.parametrize(
    ("camel", "snake"),
    [
        ("pdfInspect", "pdf_inspect"),
        ("oldHandwriting", "old_handwriting"),
        ("ocr", "ocr"),
        ("aiAnalysis", "ai_analysis"),
    ],
)
def test_names_round_trip(camel: str, snake: str) -> None:
    assert (to_snake(camel), to_camel(snake)) == (snake, camel)


def _decision(kind: str, target: int) -> ContractDecisionRow:
    return ContractDecisionRow(
        node_contract_version_id=target, decision=kind, decided_by="bob", comment="ok", decided_at=AT
    )


def test_a_node_row_with_its_decisions() -> None:
    row = NodeContractVersionRow(
        id=1,
        node_id="htr",
        kind="htr",
        version="1.0.0",
        state="retired",
        params={"language": "spa"},
        model_name="kraken",
        model_weights_sha256="a" * 64,
        model_license="Apache-2.0",
        seed=7,
        device="cpu",
        is_deterministic=True,
        raster_dpi=150,
        timeout_seconds=60,
        on_failure="flag",
        content_sha256="c" * 64,
        author="alice",
        comment="first",
        created_at=AT,
    )
    node = node_row_to_model(row, [_decision("approved", 1), _decision("retired", 1)])

    assert (node.kind, node.state, node.determinism.raster_dpi if node.determinism else None) == (
        NodeKind.HTR,
        ContractState.RETIRED,
        150,
    )
    assert node.model is not None
    assert node.decision is not None
    assert node.retirement is not None
    assert (node.decision.decision, node.retirement.decision) == (DecisionKind.APPROVED, DecisionKind.RETIRED)


def test_a_flow_round_trips_through_its_node_rows() -> None:
    row = FlowVersionRow(
        id=3, flow_id="ocrStandard", version="1.0.0", state="active", content_sha256="f" * 64, author="a", created_at=AT
    )
    refs = (NodeRef("pdfInspect", "1.0.0"), NodeRef("modeRouter", "1.0.0"))
    flow = replace(flow_rows_to_model(row, [], []), head=refs)
    built = flow_rows_to_model(row, flow_node_rows(flow), [])
    assert (built.state, built.head) == (FlowState.ACTIVE, refs)


def test_a_run_with_steps_out_of_order() -> None:
    job_id = uuid4()
    run = FlowRunRow(
        id=1,
        job_id=job_id,
        owner="alice",
        flow_id="ocrStandard",
        flow_version="1.0.0",
        flow_content_sha256="f" * 64,
        requested_mode="old_handwriting",
        mode="normalized",
        mode_decided_by="router",
        old_handwriting_page_share=Decimal("0.2500"),
        input_sha256="i" * 64,
        created_at=AT,
    )

    def step(position: int) -> FlowRunStepRow:
        return FlowRunStepRow(
            flow_run_id=1,
            position=position,
            node_id="n",
            kind="pdf_inspect",
            node_version="1.0.0",
            node_content_sha256="c" * 64,
            section="head",
            outcome="passed",
        )

    model = run_rows_to_model(run, [step(2), step(0), step(1)])

    assert (model.job_id, model.requested_mode, model.mode, model.mode_decided_by) == (
        str(job_id),
        RequestedMode.OLD_HANDWRITING,
        Mode.NORMALIZED,
        ModeDecidedBy.ROUTER,
    )
    assert model.old_handwriting_page_share == 0.25
    assert [s.position for s in model.steps] == [0, 1, 2]
    assert (model.steps[0].kind, model.steps[0].section, model.steps[0].outcome) == (
        NodeKind.PDF_INSPECT,
        Section.HEAD,
        StepOutcome.PASSED,
    )
