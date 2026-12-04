"""How `modeRouter` chooses the branch of a run (REQ-FLOW-021; specs/design/flows/model.md, "Choosing the mode")."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from src.domains.flows.models import JsonValue, Mode, ModeDecidedBy, RequestedMode

OLD_HANDWRITING_CLASS = "oldHandwriting"


@dataclass(frozen=True, slots=True)
class ModeChoice:
    mode: Mode
    decided_by: ModeDecidedBy
    share: float | None


def _has_old_handwriting(page: Mapping[str, JsonValue]) -> bool:
    regions = page.get("regions")
    if not isinstance(regions, list):
        return False
    return any(isinstance(region, dict) and region.get("class") == OLD_HANDWRITING_CLASS for region in regions)


def choose_mode(
    requested: RequestedMode,
    allow_caller_mode: bool,
    default_mode: Mode,
    share_threshold: float,
    annotations_pages: Sequence[Mapping[str, JsonValue]] | None,
) -> ModeChoice:
    """`annotations_pages` is None when vision did not complete (absent from the flow, or failed)."""
    if requested != RequestedMode.AUTO and allow_caller_mode:
        return ModeChoice(Mode(requested.value), ModeDecidedBy.CALLER, None)
    if annotations_pages is not None:
        pages = len(annotations_pages)
        marked = sum(1 for page in annotations_pages if _has_old_handwriting(page))
        share = round(marked / pages, 4) if pages else 0.0
        mode = Mode.OLD_HANDWRITING if share >= share_threshold else Mode.NORMALIZED
        return ModeChoice(mode, ModeDecidedBy.ROUTER, share)
    return ModeChoice(default_mode, ModeDecidedBy.DEFAULT, None)
