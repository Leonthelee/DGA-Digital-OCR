"""The detector and the node with the trained synthetic weights (`vision_tools`: they run in the test image).

Skipped, with a visible reason, when `tests/fixtures/vision/models/<hash>.pt` does not exist: run
`scripts/build_vision_test_weights.py` first.
"""

from dataclasses import replace
from pathlib import Path

import anyio
import pytest

from src.domains.flows.models import ModelRef, RequestedMode, RunContext
from src.domains.vision.models import DetectorSettings, ReviewFlag, VisionClass
from src.domains.vision.nodes.vision_layout import VisionLayoutNode
from src.domains.vision.rules import normalize_regions
from src.infrastructure.gpu import GpuTurn
from src.repositories.flows.disk_model_store import DiskModelStore
from src.repositories.vision.pdfium_renderer import PdfiumRenderer
from src.repositories.vision.ultralytics_detector import UltralyticsDetector
from tests.fixtures.vision import contracts, synthetic
from tests.fixtures.vision.weights import COMMITTED_DIR, MODELS_DIR, committed_hash, ensure_weights, sha256_of_file
from tests.unit.domains.vision.fakes import NOW, FakeAnnotations, clock, vision_contract

pytestmark = [pytest.mark.integration, pytest.mark.vision_tools]


@pytest.fixture(scope="module")
def weights_sha256() -> str:
    expected = committed_hash()
    if not (MODELS_DIR / f"{expected}.pt").is_file() and not (COMMITTED_DIR / f"{expected}.pt").is_file():
        pytest.skip(f"test weights {expected} not built: run scripts/build_vision_test_weights.py in the test image")
    return ensure_weights(MODELS_DIR)


@pytest.fixture
def contract(weights_sha256: str):
    request = contracts.visionlayout_request(weights_sha256)
    params = request["params"]
    assert isinstance(params, dict)
    node = vision_contract(params=params)
    return replace(node, model=ModelRef("yolo-dga-layout", weights_sha256, "AGPL-3.0-only"))


@pytest.fixture
def detector() -> UltralyticsDetector:
    return UltralyticsDetector(DiskModelStore(MODELS_DIR), GpuTurn())


@pytest.fixture
def renderer() -> PdfiumRenderer:
    return PdfiumRenderer(anyio.CapacityLimiter(2))


def _context(path: Path, *, fine_detail: bool = False) -> RunContext:
    return RunContext(
        "5b1c7f0e-8f3a-4c64-9a46-0d3a2d1f5e11", "alice", path, path.with_suffix(".out.pdf"), "i" * 64,
        fine_detail, RequestedMode.AUTO, None, None, (),
    )  # fmt: skip


@pytest.mark.req("REQ-VIS-008")
def test_the_weights_on_disk_are_the_committed_ones(weights_sha256: str) -> None:
    assert weights_sha256 == committed_hash()
    assert sha256_of_file(MODELS_DIR / f"{weights_sha256}.pt") == weights_sha256


@pytest.mark.req("REQ-VIS-001", "REQ-VIS-003")
async def test_the_stamp_page_and_the_table_page_are_read_right(contract, detector, renderer, tmp_path) -> None:
    settings = DetectorSettings.from_contract(contract)
    await detector.prepare(settings)

    found: dict[str, set[VisionClass]] = {}
    for name, spec in {"stamp": synthetic.STAMP_PAGE, "table": synthetic.TABLE_PAGE}.items():
        pdf = synthetic.build_pdf(spec, tmp_path / f"{name}.pdf")
        [page] = [page async for page in renderer.render(pdf, settings.raster_dpi)]
        regions = normalize_regions(await detector.detect(page, settings), page.width, page.height, settings)
        assert all(
            0 <= region.box[0] < region.box[2] <= 1 and 0 <= region.box[1] < region.box[3] <= 1 for region in regions
        )
        found[name] = {region.klass for region in regions}

    assert VisionClass.STAMP in found["stamp"]
    assert VisionClass.TABLE in found["table"]


async def _run_twice(contract, detector, renderer, path: Path) -> tuple[str, str]:
    annotations = FakeAnnotations()
    node = VisionLayoutNode(renderer, detector, annotations, clock)
    for job in ("5b1c7f0e-8f3a-4c64-9a46-0d3a2d1f5e11", "6c2d8a1f-9a4b-4d75-8b57-1e4b3e2a6f22"):
        context = replace(_context(path), job_id=job)
        assert (await node.run(contract, context)).ok
    first, second = (annotations.rows[job] for job in annotations.rows)
    assert first.result_sha256 is not None
    assert second.result_sha256 is not None
    return first.result_sha256, second.result_sha256


@pytest.mark.req("REQ-VIS-008")
async def test_the_node_gives_the_same_result_sha256_twice(contract, detector, renderer, tmp_path) -> None:
    pdf = synthetic.build_pdf(synthetic.STAMP_AND_TABLE_PAGE, tmp_path / "page.pdf")

    first, second = await _run_twice(contract, detector, renderer, pdf)

    assert first == second


@pytest.mark.req("REQ-VIS-004")
async def test_a_page_with_a_stamp_and_a_table_is_flagged(contract, detector, renderer, tmp_path) -> None:
    pdf = synthetic.build_pdf(synthetic.STAMP_AND_TABLE_PAGE, tmp_path / "page.pdf")
    annotations = FakeAnnotations()
    node = VisionLayoutNode(renderer, detector, annotations, clock)

    result = await node.run(contract, _context(pdf))

    assert result.ok
    [page] = annotations.saves[0].pages
    assert ReviewFlag.AUTHENTICITY_MARKS_PRESENT in page.flags
    assert ReviewFlag.FINE_DETAIL_SUGGESTED in page.flags
    assert annotations.saves[0].created_at == NOW
