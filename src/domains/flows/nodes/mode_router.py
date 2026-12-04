"""The `modeRouter` node: chooses the branch of the run (REQ-FLOW-021) and records the requested mode (REQ-FLOW-022)."""

from collections.abc import Mapping, Sequence

from src.domains.flows.mode import choose_mode
from src.domains.flows.models import (
    JsonValue,
    Mode,
    NodeContractVersion,
    NodeKind,
    NodeResult,
    RunContext,
    StepOutcome,
)


def _vision_pages(context: RunContext) -> Sequence[Mapping[str, JsonValue]] | None:
    """The annotated pages, only when vision passed; a flagged or absent vision gives None."""
    vision = context.first_of(NodeKind.VISION_LAYOUT)
    if vision is None or vision.outcome != StepOutcome.PASSED or not isinstance(vision.result.payload, list):
        return None
    return [page for page in vision.result.payload if isinstance(page, dict)]


def _number(value: JsonValue) -> float:
    return float(value) if isinstance(value, int | float) and not isinstance(value, bool) else 0.0


class ModeRouterNode:
    async def run(self, node: NodeContractVersion, context: RunContext) -> NodeResult:
        params = node.params
        choice = choose_mode(
            context.requested_mode,
            params.get("allowCallerMode") is True,
            Mode(str(params.get("defaultMode"))),
            _number(params.get("oldHandwritingPageShare")),
            _vision_pages(context),
        )
        return NodeResult(
            ok=True,
            mode=choice.mode,
            mode_decided_by=choice.decided_by,
            old_handwriting_page_share=choice.share,
            payload={
                "requestedMode": context.requested_mode.value,
                "mode": choice.mode.value,
                "modeDecidedBy": choice.decided_by.value,
                "oldHandwritingPageShare": choice.share,
            },
        )
