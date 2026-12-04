import pytest

from src.domains.flows.contracts import validate_params
from src.domains.flows.errors import InvalidParamsError
from src.domains.flows.models import NodeKind
from tests.unit.domains.flows.defaults import DEFAULT_PARAMS

pytestmark = pytest.mark.req("REQ-FLOW-002")


def _issues(kind: NodeKind, **changes: object) -> list[str]:
    params: dict[str, object] = {**DEFAULT_PARAMS[kind], **changes}
    with pytest.raises(InvalidParamsError) as caught:
        validate_params(kind, params)
    return [issue.field for issue in caught.value.errors]


@pytest.mark.parametrize("kind", list(NodeKind))
def test_the_defaults_of_every_kind_pass(kind: NodeKind) -> None:
    assert validate_params(kind, DEFAULT_PARAMS[kind]) == DEFAULT_PARAMS[kind]


@pytest.mark.parametrize(
    ("kind", "key", "low", "minimum", "maximum", "high"),
    [
        (NodeKind.VISION_LAYOUT, "rasterDpi", 71, 72, 300, 301),
        (NodeKind.VISION_LAYOUT, "imageSize", 288, 320, 2048, 2080),
        (NodeKind.VISION_LAYOUT, "confidenceThreshold", 0.04, 0.05, 0.95, 0.96),
        (NodeKind.VISION_LAYOUT, "iouThreshold", 0.29, 0.3, 0.9, 0.91),
        (NodeKind.MODE_ROUTER, "oldHandwritingPageShare", 0.0, 0.01, 1, 1.01),
        (NodeKind.CAPTURE_CHECK, "minDpi", 299, 300, 600, 1201),
        (NodeKind.CAPTURE_CHECK, "fineDetailMinDpi", 599, 600, 1200, 1201),
        (NodeKind.CAPTURE_CHECK, "dpiTolerancePercent", -0.01, 0, 1, 1.01),
        (NodeKind.HTR, "rasterDpi", 149, 150, 600, 601),
        (NodeKind.HTR, "minLineConfidence", -0.1, 0, 1, 1.1),
        (NodeKind.AI_ANALYSIS, "maxOutputTokens", 255, 256, 4096, 4097),
    ],
)
def test_numeric_bounds(kind: NodeKind, key: str, low: float, minimum: float, maximum: float, high: float) -> None:
    for valid in (minimum, maximum):
        validate_params(kind, {**DEFAULT_PARAMS[kind], key: valid})
    assert _issues(kind, **{key: low}) == [f"/params/{key}"]
    assert _issues(kind, **{key: high}) == [f"/params/{key}"]


def test_the_image_size_is_a_multiple_of_32() -> None:
    assert _issues(NodeKind.VISION_LAYOUT, imageSize=1000) == ["/params/imageSize"]


def test_an_unknown_key_is_refused() -> None:
    assert _issues(NodeKind.OCR, extra=1) == ["/params/extra"]
    assert _issues(NodeKind.PDF_INSPECT, anything=True) == ["/params/anything"]


def test_a_missing_key_is_refused() -> None:
    params = dict(DEFAULT_PARAMS[NodeKind.OCR])
    del params["language"]
    with pytest.raises(InvalidParamsError) as caught:
        validate_params(NodeKind.OCR, params)
    assert [issue.field for issue in caught.value.errors] == ["/params/language"]


def test_a_bool_is_never_an_int_but_an_int_is_a_number() -> None:
    assert _issues(NodeKind.CAPTURE_CHECK, minDpi=True) == ["/params/minDpi"]
    validate_params(NodeKind.MODE_ROUTER, {**DEFAULT_PARAMS[NodeKind.MODE_ROUTER], "oldHandwritingPageShare": 1})


def test_the_minimum_dpi_below_300_names_its_key() -> None:
    assert _issues(NodeKind.CAPTURE_CHECK, minDpi=299) == ["/params/minDpi"]


def test_the_fine_detail_dpi_is_not_lower_than_the_minimum() -> None:
    assert _issues(NodeKind.CAPTURE_CHECK, minDpi=900, fineDetailMinDpi=800) == ["/params/fineDetailMinDpi"]


@pytest.mark.parametrize(
    ("kind", "key", "value"),
    [
        (NodeKind.VISION_LAYOUT, "classes", []),
        (NodeKind.VISION_LAYOUT, "classes", ["stamp", "stamp"]),
        (NodeKind.VISION_LAYOUT, "classes", ["coffee"]),
        (NodeKind.CAPTURE_CHECK, "allowedColorModes", ["bitonal"]),
        (NodeKind.HTR, "regions", ["typewritten"]),
        (NodeKind.AI_ANALYSIS, "fields", ["salary"]),
        (NodeKind.MODE_ROUTER, "defaultMode", "auto"),
        (NodeKind.OCR, "language", "eng"),
        (NodeKind.OCR, "pdfaLevel", "3b"),
        (NodeKind.AI_ANALYSIS, "promptSha256", "A" * 64),
        (NodeKind.AI_ANALYSIS, "temperature", 0.1),
    ],
)
def test_choices_and_lists(kind: NodeKind, key: str, value: object) -> None:
    assert _issues(kind, **{key: value}) == [f"/params/{key}"]


def test_two_bad_keys_give_two_issues() -> None:
    assert sorted(_issues(NodeKind.CAPTURE_CHECK, minDpi=10, requirePortrait="yes")) == [
        "/params/minDpi",
        "/params/requirePortrait",
    ]
