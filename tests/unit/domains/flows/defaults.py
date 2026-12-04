"""Default parameters per node kind (specs/design/flows/model.md, "Bounds per node kind"), for the rule tests."""

from src.domains.flows.contracts import VISION_CLASSES
from src.domains.flows.models import JsonValue, NodeKind

DEFAULT_PARAMS: dict[NodeKind, dict[str, JsonValue]] = {
    NodeKind.PDF_INSPECT: {},
    NodeKind.IMAGE_FINGERPRINT: {},
    NodeKind.PDFA_VALIDATE: {},
    NodeKind.ANTIVIRUS_SCAN: {},
    NodeKind.VISION_LAYOUT: {
        "rasterDpi": 150,
        "imageSize": 1280,
        "confidenceThreshold": 0.25,
        "iouThreshold": 0.5,
        "classes": list(VISION_CLASSES),
    },
    NodeKind.MODE_ROUTER: {"oldHandwritingPageShare": 0.3, "defaultMode": "normalized", "allowCallerMode": True},
    NodeKind.CAPTURE_CHECK: {
        "minDpi": 300,
        "fineDetailMinDpi": 600,
        "allowedColorModes": ["gray8", "rgb24"],
        "requirePortrait": True,
        "dpiTolerancePercent": 1,
    },
    NodeKind.OCR: {"language": "spa", "pdfaLevel": "2b"},
    NodeKind.HTR: {
        "language": "spa",
        "rasterDpi": 300,
        "minLineConfidence": 0.5,
        "regions": ["handwriting", "oldHandwriting"],
    },
    NodeKind.AI_ANALYSIS: {
        "promptSha256": "a" * 64,
        "temperature": 0,
        "maxOutputTokens": 1024,
        "fields": ["documentDate", "fileNumber", "parties", "documentType", "region", "summary"],
    },
}
