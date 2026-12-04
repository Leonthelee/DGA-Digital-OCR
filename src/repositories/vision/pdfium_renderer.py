"""Renders the pages of a PDF with pypdfium2, one at a time (REQ-VIS-001). Never Ghostscript."""

from collections.abc import AsyncIterator
from pathlib import Path

import anyio
import pypdfium2 as pdfium  # type: ignore[import-untyped]  # pypdfium2 ships no type information

from src.domains.vision.errors import DetectionError
from src.domains.vision.models import RenderedPage

POINTS_PER_INCH = 72


def _open(path: Path) -> pdfium.PdfDocument:
    return pdfium.PdfDocument(str(path))


def _render_page(document: pdfium.PdfDocument, index: int, scale: float) -> RenderedPage:
    page = document[index]
    try:
        # pypdfium2 applies /Rotate, so the bitmap is the page as displayed; rev_byteorder gives RGB instead of BGR.
        bitmap = page.render(scale=scale, rev_byteorder=True)
        try:
            array = bitmap.to_numpy()
            height, width = array.shape[:2]
            return RenderedPage(index + 1, width, height, array[:, :, :3].tobytes())
        finally:
            bitmap.close()
    finally:
        page.close()


class PdfiumRenderer:
    """Implements `PageRenderer`. The heavy work runs in worker threads bounded by the shared limiter."""

    def __init__(self, limiter: anyio.CapacityLimiter) -> None:
        self._limiter = limiter

    async def render(self, path: Path, dpi: int) -> AsyncIterator[RenderedPage]:
        scale = dpi / POINTS_PER_INCH
        try:
            document = await anyio.to_thread.run_sync(_open, path, limiter=self._limiter)
        except (pdfium.PdfiumError, OSError) as exc:
            raise DetectionError("the PDF could not be opened for rendering") from exc
        try:
            for index in range(len(document)):
                try:
                    rendered = await anyio.to_thread.run_sync(
                        _render_page, document, index, scale, limiter=self._limiter
                    )
                except pdfium.PdfiumError as exc:
                    raise DetectionError(f"page {index + 1} could not be rendered") from exc
                yield rendered
        finally:
            document.close()  # also when the consumer stops early
