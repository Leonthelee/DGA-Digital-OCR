"""The PDF adapters on real files. The inspector runs anywhere; OCR and veraPDF need the programs (`ocr_tools`)."""

import subprocess
from pathlib import Path

import anyio
import pikepdf
import pytest

from src.domains.ocr.errors import UnreadablePdfError
from src.domains.ocr.models import Reason, ReasonCode
from src.domains.ocr.rules import judge_capture
from src.repositories.ocr.ocrmypdf_engine import OcrmypdfEngine
from src.repositories.ocr.pikepdf_inspector import PikepdfInspector
from src.repositories.ocr.verapdf_validator import VerapdfValidator
from tests.fixtures.ocr import pdfs

pytestmark = pytest.mark.integration


@pytest.fixture
def inspector() -> PikepdfInspector:
    return PikepdfInspector(anyio.CapacityLimiter(2))


# ---- inspector: runs on any machine --------------------------------------------------------------------------------
@pytest.mark.req("REQ-OCR-003")
async def test_a_corrupt_file_or_one_without_pages_is_not_a_usable_pdf(inspector, tmp_path) -> None:
    with pytest.raises(UnreadablePdfError):
        await inspector.inspect_received(pdfs.corrupt(tmp_path / "corrupt.pdf"))
    empty = await inspector.inspect_received(pdfs.without_pages(tmp_path / "empty.pdf"))
    assert empty.page_count == 0


@pytest.mark.req("REQ-OCR-004")
async def test_an_encrypted_pdf_is_detected(inspector, tmp_path) -> None:
    source = pdfs.scan(tmp_path / "scan.pdf", dpi=100)
    received = await inspector.inspect_received(pdfs.encrypted(tmp_path / "locked.pdf", source))
    assert received.is_encrypted


@pytest.mark.req("REQ-OCR-005")
async def test_a_signed_pdf_is_detected_and_a_plain_one_is_not(inspector, tmp_path) -> None:
    source = pdfs.scan(tmp_path / "scan.pdf", dpi=100, pages=2)
    plain = await inspector.inspect_received(source)
    signed = await inspector.inspect_received(pdfs.signed(tmp_path / "signed.pdf", source))
    assert (plain.page_count, plain.is_signed, plain.is_encrypted) == (2, False, False)
    assert signed.is_signed


@pytest.mark.req("REQ-OCR-011")
@pytest.mark.parametrize(
    ("dpi", "fine_detail", "rejected"), [(300, False, False), (200, False, True), (300, True, True)]
)
async def test_resolution_is_read_from_how_the_scan_is_drawn(inspector, tmp_path, dpi, fine_detail, rejected) -> None:
    pages = await inspector.inspect_pages(pdfs.scan(tmp_path / "scan.pdf", dpi=dpi))
    assert pages[0].images[0].dpi_x == pytest.approx(dpi, rel=0.01)
    verdict = judge_capture(pages, fine_detail)
    assert (Reason(ReasonCode.RESOLUTION_BELOW_MINIMUM, (1,)) in verdict.reasons) is rejected


@pytest.mark.req("REQ-OCR-012")
@pytest.mark.parametrize(("mode", "rejected"), [("L", False), ("RGB", False), ("1", True)])
async def test_color_mode_is_read_from_the_scan(inspector, tmp_path, mode, rejected) -> None:
    pages = await inspector.inspect_pages(pdfs.scan(tmp_path / "scan.pdf", dpi=150, mode=mode))
    reasons = judge_capture(pages, fine_detail=False).reasons
    assert (Reason(ReasonCode.UNSUPPORTED_COLOR_MODE, (1,)) in reasons) is rejected


@pytest.mark.req("REQ-OCR-013")
async def test_a_landscape_scan_is_seen_as_landscape(inspector, tmp_path) -> None:
    pages = await inspector.inspect_pages(pdfs.scan(tmp_path / "wide.pdf", dpi=100, size=(11, 8.5)))
    assert Reason(ReasonCode.LANDSCAPE_PAGE, (1,)) in judge_capture(pages, fine_detail=False).reasons


@pytest.mark.req("REQ-OCR-014")
async def test_a_text_only_page_has_no_image(inspector, tmp_path) -> None:
    pages = await inspector.inspect_pages(pdfs.text_only(tmp_path / "text.pdf"))
    verdict = judge_capture(pages, fine_detail=False)
    assert (pages[0].images, verdict.pages_without_image, verdict.reasons) == ((), (1,), ())


@pytest.mark.req("REQ-OCR-016")
async def test_fingerprints_change_when_an_image_changes(inspector, tmp_path) -> None:
    one = await inspector.image_fingerprints(pdfs.scan(tmp_path / "a.pdf", dpi=100, text="UNO"))
    same = await inspector.image_fingerprints(pdfs.scan(tmp_path / "b.pdf", dpi=100, text="UNO"))
    other = await inspector.image_fingerprints(pdfs.scan(tmp_path / "c.pdf", dpi=100, text="DOS"))
    assert one == same != other


def _masked_image(path: Path, mask_bytes: bytes) -> Path:
    """One page drawing a 2x2 gray image whose soft mask is `mask_bytes`, in a separate stream."""
    pdf = pikepdf.new()
    gray = {"/Type": pikepdf.Name.XObject, "/Subtype": pikepdf.Name.Image, "/Width": 2, "/Height": 2}
    gray |= {"/ColorSpace": pikepdf.Name.DeviceGray, "/BitsPerComponent": 8}
    mask = pikepdf.Stream(pdf, mask_bytes, pikepdf.Dictionary(gray))
    image = pikepdf.Stream(pdf, b"\x10\x20\x30\x40", pikepdf.Dictionary(gray | {"/SMask": pdf.make_indirect(mask)}))
    pdf.add_blank_page(page_size=(72, 72))
    pdf.pages[0].Resources = pikepdf.Dictionary(XObject=pikepdf.Dictionary(Im0=pdf.make_indirect(image)))
    pdf.pages[0].Contents = pdf.make_stream(b"q 72 0 0 72 0 0 cm /Im0 Do Q")
    pdf.save(path)
    return path


@pytest.mark.req("REQ-OCR-016")
async def test_fingerprints_change_when_only_the_soft_mask_of_an_image_changes(inspector, tmp_path) -> None:
    one = await inspector.image_fingerprints(_masked_image(tmp_path / "a.pdf", b"\xff\xff\xff\xff"))
    same = await inspector.image_fingerprints(_masked_image(tmp_path / "b.pdf", b"\xff\xff\xff\xff"))
    other = await inspector.image_fingerprints(_masked_image(tmp_path / "c.pdf", b"\x00\xff\xff\xff"))
    assert one == same != other
    assert sum(one[0].values()) == 2  # the image and its mask


# ---- OCR engine and veraPDF: only inside the test image -------------------------------------------------------------
def _text_of(path: Path) -> str:
    result = subprocess.run(  # noqa: S603  # Ghostscript with fixed arguments, inside the test image
        ["gs", "-q", "-sDEVICE=txtwrite", "-o", "-", str(path)],  # noqa: S607  # installed in the image
        capture_output=True,
        check=True,
    )
    return result.stdout.decode(errors="replace")


@pytest.fixture
def engine() -> OcrmypdfEngine:
    return OcrmypdfEngine(command="ocrmypdf", language="spa", pdfa_level="2b", threads=2)


@pytest.fixture
def validator() -> VerapdfValidator:
    return VerapdfValidator(command="verapdf", pdfa_level="2b", timeout_seconds=300)


@pytest.mark.ocr_tools
@pytest.mark.req("REQ-OCR-015")
@pytest.mark.req("REQ-OCR-016")
@pytest.mark.req("REQ-OCR-018")
@pytest.mark.req("REQ-OCR-020")
async def test_ocr_makes_the_scan_searchable_as_valid_pdfa_without_touching_its_images(
    engine, validator, inspector, tmp_path
) -> None:
    source = pdfs.scan(tmp_path / "in.pdf", dpi=300, table=True)
    target = tmp_path / "out.pdf"
    label = await engine.run(source, target)
    text = _text_of(target).upper()
    assert "AGUAS" in text  # REQ-OCR-015: a word printed on the page is found
    assert "CAUDAL" in text  # and text inside the table cells too
    assert await inspector.image_fingerprints(source) == await inspector.image_fingerprints(target)
    assert await validator.is_valid(target)
    assert label.startswith("ocrmypdf 17") and "tesseract" in label
    with pikepdf.open(target) as pdf, pdf.open_metadata() as meta:
        assert (meta.get("pdfaid:part"), meta.get("pdfaid:conformance")) == ("2", "B")


@pytest.mark.ocr_tools
@pytest.mark.req("REQ-OCR-017")
async def test_a_page_that_already_has_text_keeps_it(engine, validator, tmp_path) -> None:
    # The second run finds a text layer on the page (the first run's) and leaves it as it is.
    first = tmp_path / "first.pdf"
    await engine.run(pdfs.scan(tmp_path / "in.pdf", dpi=300), first)
    second = tmp_path / "second.pdf"
    await engine.run(first, second)
    assert _text_of(second).upper().count("AGUAS") == 1
    assert await validator.is_valid(second)


@pytest.mark.ocr_tools
@pytest.mark.req("REQ-OCR-018")
async def test_a_page_with_fonts_that_are_not_embedded_cannot_become_pdfa_without_ghostscript(engine, tmp_path) -> None:
    # Ghostscript would embed the font but may re-encode images, so it is never used (REQ-OCR-016): the job fails.
    from src.domains.ocr.errors import PdfaConversionError

    with pytest.raises(PdfaConversionError):
        await engine.run(pdfs.text_only(tmp_path / "in.pdf"), tmp_path / "out.pdf")


@pytest.mark.ocr_tools
@pytest.mark.req("REQ-OCR-018")
async def test_verapdf_refuses_a_plain_pdf(validator, tmp_path) -> None:
    assert await validator.is_valid(pdfs.scan(tmp_path / "plain.pdf", dpi=100)) is False
