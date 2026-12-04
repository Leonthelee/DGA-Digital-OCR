from dataclasses import replace
from pathlib import Path

import pytest

from src.domains.flows.models import (
    CompletedNode,
    JsonValue,
    Mode,
    ModeDecidedBy,
    NodeKind,
    NodeResult,
    RequestedMode,
    RunContext,
    StepOutcome,
)
from src.domains.flows.nodes.mode_router import ModeRouterNode
from tests.unit.domains.flows.fakes import stored_node

pytestmark = pytest.mark.req("REQ-FLOW-021")

NODE = replace(
    stored_node("modeRouter", NodeKind.MODE_ROUTER),
    params={"oldHandwritingPageShare": 0.5, "defaultMode": "oldHandwriting", "allowCallerMode": True},
)
PAGES: JsonValue = [
    {"page": 1, "regions": [{"class": "oldHandwriting"}]},
    {"page": 2, "regions": [{"class": "oldHandwriting"}, {"class": "stamp"}]},
    {"page": 3, "regions": []},
]


def _context(requested: RequestedMode, vision: StepOutcome | None) -> RunContext:
    completed = ()
    if vision is not None:
        completed = (
            CompletedNode(
                "visionLayout",
                NodeKind.VISION_LAYOUT,
                vision,
                NodeResult(ok=True, payload=PAGES),
                "1.0.0",
                "v",
                "y",
                "w",
            ),
        )
    return RunContext("job", "alice", Path("i"), Path("o"), "h", False, requested, None, None, completed)


async def test_the_caller_mode() -> None:
    result = await ModeRouterNode().run(NODE, _context(RequestedMode.NORMALIZED, StepOutcome.PASSED))
    assert (result.mode, result.mode_decided_by) == (Mode.NORMALIZED, ModeDecidedBy.CALLER)
    assert result.payload == {
        "requestedMode": "normalized",
        "mode": "normalized",
        "modeDecidedBy": "caller",
        "oldHandwritingPageShare": None,
    }


async def test_the_router_with_vision_passed() -> None:
    result = await ModeRouterNode().run(NODE, _context(RequestedMode.AUTO, StepOutcome.PASSED))
    assert (result.mode, result.mode_decided_by, result.old_handwriting_page_share) == (
        Mode.OLD_HANDWRITING,
        ModeDecidedBy.ROUTER,
        0.6667,
    )


@pytest.mark.parametrize("vision", [StepOutcome.FLAGGED, None])
async def test_the_default_when_vision_is_flagged_or_absent(vision: StepOutcome | None) -> None:
    result = await ModeRouterNode().run(NODE, _context(RequestedMode.AUTO, vision))
    assert (result.mode, result.mode_decided_by) == (Mode.OLD_HANDWRITING, ModeDecidedBy.DEFAULT)
