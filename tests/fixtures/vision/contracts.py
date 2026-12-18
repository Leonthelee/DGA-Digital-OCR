"""The `visionLayout` contract and the synthetic golden set that the vision tests share."""

from pathlib import Path

from src.domains.vision.models import VisionClass
from tests.fixtures.vision import synthetic

# The lowest bounds that `specs/design/flows/model.md` allows: they suit the tiny model and keep the tests fast. The
# production defaults of the design (150 dpi, image size 1280) belong to the real contract.
RASTER_DPI = 72
IMAGE_SIZE = 320
TIMEOUT_SECONDS = 600


def visionlayout_request(weights_sha256: str) -> dict[str, object]:
    """The body of `createNodeContractVersion` for `visionLayout` 1.0.0, for the test weights."""
    return {
        "kind": "visionLayout",
        "version": "1.0.0",
        "params": {
            "rasterDpi": RASTER_DPI,
            "imageSize": IMAGE_SIZE,
            "confidenceThreshold": 0.25,
            "iouThreshold": 0.5,
            "classes": [vision_class.value for vision_class in VisionClass],
        },
        "model": {"name": "yolo-dga-layout", "weightsSha256": weights_sha256, "license": "AGPL-3.0-only"},
        "determinism": {"seed": 0, "device": "cpu", "deterministic": True, "rasterDpi": RASTER_DPI},
        "timeoutSeconds": TIMEOUT_SECONDS,
        "comment": "Synthetic test weights",
    }


def golden_pages(directory: Path) -> list[Path]:
    """Writes the synthetic PDFs of the golden set into `directory` and lists them in a fixed order."""
    directory.mkdir(parents=True, exist_ok=True)
    pages = {
        "stamp": synthetic.STAMP_PAGE,
        "table": synthetic.TABLE_PAGE,
        "stamp_and_table": synthetic.STAMP_AND_TABLE_PAGE,
    }
    return [synthetic.build_pdf(spec, directory / f"{name}.pdf") for name, spec in pages.items()]
