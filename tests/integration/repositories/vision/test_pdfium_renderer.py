"""The renderer on real PDFs. Needs pypdfium2, so it runs in the test image (`vision_tools`)."""

import anyio
import pikepdf
import pypdfium2 as pdfium
import pytest

from src.domains.vision.errors import DetectionError
from src.repositories.vision.pdfium_renderer import PdfiumRenderer
from tests.fixtures.ocr import pdfs

pytestmark = [pytest.mark.integration, pytest.mark.vision_tools]

DPI = 72
DOTS_PER_INCH_OF_SCAN = 100


@pytest.fixture
def renderer() -> PdfiumRenderer:
    return PdfiumRenderer(anyio.CapacityLimiter(2))


def _two_pages_second_rotated(tmp_path):
    source = pdfs.scan(tmp_path / "scan.pdf", dpi=DOTS_PER_INCH_OF_SCAN, mode="RGB", pages=2)
    path = tmp_path / "rotated.pdf"
    with pikepdf.open(source) as pdf:
        pdf.pages[1].Rotate = 90
        pdf.save(path)
    return path


@pytest.mark.req("REQ-VIS-001")
async def test_pages_come_in_order_at_the_dpi_and_the_rotation_is_applied(renderer, tmp_path) -> None:
    path = _two_pages_second_rotated(tmp_path)

    pages = [page async for page in renderer.render(path, DPI)]

    assert [page.page for page in pages] == [1, 2]
    assert (pages[0].width, pages[0].height) == (round(8.5 * DPI), round(11 * DPI))
    assert (pages[1].width, pages[1].height) == (pages[0].height, pages[0].width)
    assert all(len(page.rgb) == page.width * page.height * 3 for page in pages)


@pytest.mark.req("REQ-VIS-001")
async def test_a_higher_dpi_gives_proportionally_larger_pages(renderer, tmp_path) -> None:
    path = pdfs.scan(tmp_path / "scan.pdf", dpi=DOTS_PER_INCH_OF_SCAN)

    low = [page async for page in renderer.render(path, 72)]
    high = [page async for page in renderer.render(path, 144)]

    assert (high[0].width, high[0].height) == (2 * low[0].width, 2 * low[0].height)


@pytest.mark.req("REQ-VIS-001")
async def test_the_pixels_are_rgb_and_not_bgr(renderer, tmp_path) -> None:
    path = pdfs.scan(tmp_path / "scan.pdf", dpi=DOTS_PER_INCH_OF_SCAN, mode="RGB")  # has a red rectangle

    [page] = [page async for page in renderer.render(path, DOTS_PER_INCH_OF_SCAN)]

    red = next(rgb for rgb in (page.rgb[i : i + 3] for i in range(0, len(page.rgb), 3)) if rgb[0] > 150 and rgb[1] < 80)
    assert red[2] < 80


@pytest.mark.req("REQ-VIS-001")
async def test_closing_the_generator_early_closes_the_document(renderer, tmp_path, monkeypatch) -> None:
    closed: list[bool] = []
    real_close = pdfium.PdfDocument.close

    def spy(self) -> None:
        closed.append(True)
        real_close(self)

    monkeypatch.setattr(pdfium.PdfDocument, "close", spy)
    pages = renderer.render(_two_pages_second_rotated(tmp_path), DPI)

    await anext(pages)
    assert closed == []
    await pages.aclose()

    assert closed == [True]


@pytest.mark.req("REQ-VIS-001")
async def test_a_file_pdfium_cannot_open_raises_a_detection_error(renderer, tmp_path) -> None:
    with pytest.raises(DetectionError):
        [page async for page in renderer.render(pdfs.corrupt(tmp_path / "corrupt.pdf"), DPI)]
