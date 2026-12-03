import pytest

from src.domains.flows.mode import ModeChoice, choose_mode
from src.domains.flows.models import JsonValue, Mode, ModeDecidedBy, RequestedMode

pytestmark = pytest.mark.req("REQ-FLOW-021")


def _pages(marked: int, total: int) -> list[dict[str, JsonValue]]:
    old: list[JsonValue] = [{"class": "oldHandwriting"}]
    other: list[JsonValue] = [{"class": "typewritten"}]
    return [{"page": number, "regions": old if number <= marked else other} for number in range(1, total + 1)]


def test_the_caller_mode_wins_when_allowed() -> None:
    choice = choose_mode(RequestedMode.OLD_HANDWRITING, True, Mode.NORMALIZED, 0.3, _pages(0, 10))
    assert choice == ModeChoice(Mode.OLD_HANDWRITING, ModeDecidedBy.CALLER, None)


def test_the_router_decides_by_the_share_of_pages() -> None:
    assert choose_mode(RequestedMode.OLD_HANDWRITING, False, Mode.NORMALIZED, 0.3, _pages(3, 10)) == ModeChoice(
        Mode.OLD_HANDWRITING, ModeDecidedBy.ROUTER, 0.3
    )
    assert choose_mode(RequestedMode.AUTO, True, Mode.NORMALIZED, 0.3, _pages(2, 10)) == ModeChoice(
        Mode.NORMALIZED, ModeDecidedBy.ROUTER, 0.2
    )


def test_without_annotations_the_default_runs() -> None:
    choice = choose_mode(RequestedMode.AUTO, True, Mode.OLD_HANDWRITING, 0.3, None)
    assert choice == ModeChoice(Mode.OLD_HANDWRITING, ModeDecidedBy.DEFAULT, None)


def test_the_share_is_rounded_to_four_decimals() -> None:
    assert choose_mode(RequestedMode.AUTO, True, Mode.NORMALIZED, 0.5, _pages(1, 3)).share == 0.3333
