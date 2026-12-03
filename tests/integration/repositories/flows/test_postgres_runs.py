from uuid import uuid4

import pytest

from src.domains.flows.models import (
    Decision,
    DecisionKind,
    FlowRun,
    FlowState,
    Mode,
    ModeDecidedBy,
    NodeKind,
    RequestedMode,
    RunStep,
    Section,
    StepOutcome,
)
from src.repositories.flows.postgres_registry import PostgresContractRegistry
from src.repositories.flows.postgres_runs import PostgresRunRepository
from tests.unit.domains.flows.fakes import NOW, stored_flow

pytestmark = pytest.mark.integration


def _run(job_id: str) -> FlowRun:
    return FlowRun(
        job_id=job_id,
        owner="alice",
        flow_id="ocrStandard",
        flow_version="1.0.0",
        flow_content_sha256="f" * 64,
        requested_mode=RequestedMode.OLD_HANDWRITING,
        mode=None,
        mode_decided_by=None,
        old_handwriting_page_share=None,
        input_sha256="i" * 64,
        output_sha256=None,
        steps=(),
    )


def _step(position: int, outcome: StepOutcome = StepOutcome.PASSED) -> RunStep:
    ran = outcome != StepOutcome.SKIPPED
    return RunStep(
        node_id=f"node{position}",
        kind=NodeKind.PDF_INSPECT,
        node_version="1.0.0",
        node_content_sha256="c" * 64,
        section=Section.HEAD,
        position=position,
        outcome=outcome,
        input_sha256="i" * 64 if ran else None,
        output_sha256=None,
        result_sha256="r" * 64 if ran else None,
        started_at=NOW if ran else None,
        ended_at=NOW if ran else None,
    )


@pytest.mark.req("REQ-FLOW-012")
async def test_a_run_with_its_steps_mode_and_output(runs: PostgresRunRepository) -> None:
    job_id = str(uuid4())
    await runs.create(_run(job_id))
    await runs.create(_run(job_id))  # a repeated job id is ignored
    for position, outcome in ((2, StepOutcome.SKIPPED), (0, StepOutcome.PASSED), (1, StepOutcome.FLAGGED)):
        await runs.add_step(job_id, _step(position, outcome))
    await runs.save_mode(job_id, Mode.NORMALIZED, ModeDecidedBy.ROUTER, 0.25)
    await runs.finish(job_id, "o" * 64)

    run = await runs.get(job_id)

    assert run is not None
    assert [step.position for step in run.steps] == [0, 1, 2]
    assert run.steps[2] == _step(2, StepOutcome.SKIPPED)
    assert (run.requested_mode, run.mode, run.mode_decided_by, run.old_handwriting_page_share) == (
        RequestedMode.OLD_HANDWRITING,
        Mode.NORMALIZED,
        ModeDecidedBy.ROUTER,
        0.25,
    )
    assert run.output_sha256 == "o" * 64
    assert await runs.get(str(uuid4())) is None


@pytest.mark.req("REQ-FLOW-011")
async def test_the_pinned_flow_survives_a_newer_active_version(
    runs: PostgresRunRepository, registry: PostgresContractRegistry
) -> None:
    job_id = str(uuid4())
    await runs.create(_run(job_id))
    await registry.add_flow_version(stored_flow("1.2.0", FlowState.DRAFT), "nk", "r" * 64)
    decision = Decision(DecisionKind.APPROVED, "bob", NOW, "ok")
    await registry.decide_flow_version("ocrStandard", "1.2.0", decision, FlowState.ACTIVE, "1.0.0", "dk2", "d" * 64)

    run = await runs.get(job_id)
    assert run is not None
    assert (run.flow_id, run.flow_version) == ("ocrStandard", "1.0.0")
    pinned = await registry.get_flow_version(run.flow_id, run.flow_version)
    assert pinned is not None
    assert pinned.state == FlowState.SUPERSEDED
