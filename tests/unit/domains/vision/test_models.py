from dataclasses import replace

import pytest

from src.domains.flows.canonical import result_sha256
from src.domains.vision.models import DetectorSettings, PageAnnotation, Region, ReviewFlag, VisionClass
from src.domains.vision.rules import annotations_payload
from tests.unit.domains.vision.fakes import WEIGHTS, vision_contract

pytestmark = pytest.mark.req("REQ-VIS-003")

PAGES = (
    PageAnnotation(
        1,
        (Region(VisionClass.OLD_HANDWRITING, (0.1, 0.2, 0.5, 0.6), 0.875),),
        (ReviewFlag.HANDWRITING_PRESENT,),
    ),
    PageAnnotation(2, (), ()),
)


def test_settings_read_every_parameter_of_the_contract() -> None:
    contract = vision_contract(
        device="cuda",
        params={
            "rasterDpi": 200,
            "imageSize": 960,
            "confidenceThreshold": 0.4,
            "iouThreshold": 0.6,
            "classes": ["stamp", "oldHandwriting"],
        },
    )

    assert DetectorSettings.from_contract(contract) == DetectorSettings(
        weights_sha256=WEIGHTS,
        model_name="yolov8n-dga",
        device="cuda",
        seed=7,
        raster_dpi=200,
        image_size=960,
        confidence_threshold=0.4,
        iou_threshold=0.6,
        classes=frozenset({VisionClass.STAMP, VisionClass.OLD_HANDWRITING}),
    )


@pytest.mark.parametrize("missing", ["rasterDpi", "imageSize", "confidenceThreshold", "iouThreshold", "classes"])
def test_a_contract_without_a_parameter_is_refused(missing: str) -> None:
    contract = vision_contract()
    params = {name: value for name, value in contract.params.items() if name != missing}

    with pytest.raises(ValueError, match=missing):
        DetectorSettings.from_contract(replace(contract, params=params))


def test_a_contract_without_model_is_refused() -> None:
    with pytest.raises(ValueError, match="model"):
        DetectorSettings.from_contract(replace(vision_contract(), model=None))


def test_the_payload_has_the_canonical_shape_with_the_key_class() -> None:
    assert annotations_payload(PAGES) == [
        {
            "page": 1,
            "regions": [{"class": "oldHandwriting", "box": [0.1, 0.2, 0.5, 0.6], "confidence": 0.875}],
            "flags": ["handwritingPresent"],
        },
        {"page": 2, "regions": [], "flags": []},
    ]


def test_the_payload_hash_is_stable() -> None:
    first = result_sha256(annotations_payload(PAGES))
    second = result_sha256(annotations_payload(tuple(PAGES)))

    assert first == second
    assert len(first) == 64
