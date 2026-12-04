"""Facts of a PDF read with pikepdf and OCRmyPDF's analyser. Parsing is CPU work: it runs in worker threads."""

import hashlib
from collections import Counter
from pathlib import Path
from typing import Any

import anyio
import pikepdf
from ocrmypdf.pdfinfo import PdfInfo

from src.domains.ocr.errors import UnreadablePdfError
from src.domains.ocr.models import ImageFacts, PageFacts, ReceivedPdf

_QUARTER_TURNS_THAT_SWAP = (90, 270)


def _has_filled_signature(root: Any) -> bool:  # noqa: ANN401  # a pikepdf Dictionary
    if "/Perms" in root:
        return True
    form = root.get("/AcroForm")
    if form is None:
        return False
    pending: list[tuple[Any, Any]] = [(field, None) for field in form.get("/Fields", [])]
    while pending:
        field, inherited_type = pending.pop()
        field_type = field.get("/FT", inherited_type)
        if field_type == pikepdf.Name.Sig and "/V" in field:
            return True
        pending.extend((kid, field_type) for kid in field.get("/Kids", []))
    return False


def _received(path: Path) -> ReceivedPdf:
    try:
        pdf = pikepdf.open(path)
    except pikepdf.PasswordError:
        return ReceivedPdf(page_count=0, is_encrypted=True, is_signed=False)
    except (pikepdf.PdfError, ValueError, OSError) as exc:
        raise UnreadablePdfError() from exc
    with pdf:
        try:
            return ReceivedPdf(len(pdf.pages), pdf.is_encrypted, _has_filled_signature(pdf.Root))
        except (pikepdf.PdfError, ValueError, KeyError) as exc:
            raise UnreadablePdfError() from exc


def _number(value: object) -> int:
    return value if isinstance(value, int) else 0  # OCRmyPDF answers '?' or None when it cannot tell


def _pages(path: Path) -> tuple[PageFacts, ...]:
    try:
        info = PdfInfo(path)
    except (pikepdf.PdfError, ValueError, OSError) as exc:
        raise UnreadablePdfError() from exc
    pages = []
    for page in info.pages:
        if page is None:  # OCRmyPDF leaves None for pages it was told not to analyse; every page is analysed here
            continue
        width, height = float(page.width_inches), float(page.height_inches)
        if int(page.rotation or 0) % 360 in _QUARTER_TURNS_THAT_SWAP:
            width, height = height, width
        images = tuple(
            ImageFacts(
                dpi_x=float(image.dpi.x),
                dpi_y=float(image.dpi.y),
                components=_number(image.comp),
                bits_per_component=_number(image.bpc),
                drawn_area=image.printed_area,
            )
            for image in page.images
            if image.renderable
        )
        pages.append(PageFacts(number=page.pageno + 1, width=width, height=height, images=images))
    return tuple(pages)


def _hash_image(image: Any, found: Counter[str], seen: set[tuple[int, int]]) -> None:  # noqa: ANN401  # a pikepdf Stream
    found[hashlib.sha256(image.read_raw_bytes()).hexdigest()] += 1
    # A soft mask or a stencil mask lives in its own stream and changes what the page shows, so it is part of the
    # image. A /Mask array (colour-key masking) is plain numbers inside the dictionary and has no stream to hash.
    for key in ("/SMask", "/Mask"):
        mask = image.get(key)
        if isinstance(mask, pikepdf.Stream) and mask.objgen not in seen:
            seen.add(mask.objgen)
            found[hashlib.sha256(mask.read_raw_bytes()).hexdigest()] += 1


def _image_hashes(resources: Any, found: Counter[str], seen: set[tuple[int, int]]) -> None:  # noqa: ANN401
    for _, xobject in (resources.get("/XObject") or {}).items():
        key = xobject.objgen
        if key in seen:
            continue
        seen.add(key)
        if xobject.get("/Subtype") == pikepdf.Name.Image:
            _hash_image(xobject, found, seen)
        elif xobject.get("/Subtype") == pikepdf.Name.Form:
            _image_hashes(xobject.get("/Resources") or {}, found, seen)


def _fingerprints(path: Path) -> tuple[Counter[str], ...]:
    try:
        with pikepdf.open(path) as pdf:
            result = []
            for page in pdf.pages:
                found: Counter[str] = Counter()
                _image_hashes(page.obj.get("/Resources") or {}, found, set())
                result.append(found)
            return tuple(result)
    except (pikepdf.PdfError, ValueError, OSError) as exc:
        raise UnreadablePdfError() from exc


class PikepdfInspector:
    """Implements `PdfInspector`. At most `limiter` PDFs are parsed at the same time."""

    def __init__(self, limiter: anyio.CapacityLimiter) -> None:
        self._limiter = limiter

    async def inspect_received(self, path: Path) -> ReceivedPdf:
        return await anyio.to_thread.run_sync(_received, path, limiter=self._limiter)

    async def inspect_pages(self, path: Path) -> tuple[PageFacts, ...]:
        return await anyio.to_thread.run_sync(_pages, path, limiter=self._limiter)

    async def image_fingerprints(self, path: Path) -> tuple[Counter[str], ...]:
        return await anyio.to_thread.run_sync(_fingerprints, path, limiter=self._limiter)
