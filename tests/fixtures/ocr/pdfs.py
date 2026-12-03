"""Synthetic test PDFs: scans made with Pillow, structures made with pikepdf. Never a real DGA document."""

from pathlib import Path

import pikepdf
from PIL import Image, ImageDraw, ImageFont

LETTER = (8.5, 11.0)
TEXT = "DIRECCION GENERAL DE AGUAS"


def scan(
    path: Path,
    *,
    dpi: int = 300,
    mode: str = "L",
    size: tuple[float, float] = LETTER,
    text: str = TEXT,
    table: bool = False,
    pages: int = 1,
) -> Path:
    """A page image as a scanner would produce it, saved as a PDF at `dpi`."""
    images = [_page(dpi, mode, size, text, table) for _ in range(pages)]
    images[0].save(path, "PDF", resolution=dpi, save_all=True, append_images=images[1:])
    return path


def _page(dpi: int, mode: str, size: tuple[float, float], text: str, table: bool) -> Image.Image:
    width, height = int(size[0] * dpi), int(size[1] * dpi)
    image = Image.new("RGB", (width, height), "white")
    draw = ImageDraw.Draw(image)
    font = ImageFont.load_default(size=max(12, dpi // 6))
    draw.text((dpi, dpi), text, fill="black", font=font)
    if table:
        top, row, col = 3 * dpi, dpi // 2, 2 * dpi
        for r in range(4):
            for c in range(3):
                box = (dpi + c * col, top + r * row, dpi + (c + 1) * col, top + (r + 1) * row)
                draw.rectangle(box, outline="black", width=3)
                draw.text((box[0] + 20, box[1] + 15), f"CAUDAL {r}{c}", fill="black", font=font)
    if mode == "RGB":
        draw.rectangle((dpi, 6 * dpi, 2 * dpi, 7 * dpi), fill=(200, 30, 30))
    return image.convert(mode)


def text_only(path: Path, text: str = "Hola mundo") -> Path:
    """A page with real text and no image: what a digital document looks like."""
    pdf = pikepdf.new()
    page = pdf.add_blank_page(page_size=(612, 792))
    font = pdf.make_indirect(
        pikepdf.Dictionary(Type=pikepdf.Name.Font, Subtype=pikepdf.Name.Type1, BaseFont=pikepdf.Name.Helvetica)
    )
    page.obj.Resources = pikepdf.Dictionary(Font=pikepdf.Dictionary(F1=font))
    page.obj.Contents = pdf.make_stream(f"BT /F1 24 Tf 72 700 Td ({text}) Tj ET".encode())
    pdf.save(path)
    return path


def encrypted(path: Path, source: Path) -> Path:
    with pikepdf.open(source) as pdf:
        pdf.save(path, encryption=pikepdf.Encryption(owner="owner-pass", user="user-pass", R=6))
    return path


def signed(path: Path, source: Path) -> Path:
    """A PDF with a filled signature field: the structure is enough, the signature need not be valid."""
    with pikepdf.open(source) as pdf:
        signature = pdf.make_indirect(
            pikepdf.Dictionary(
                Type=pikepdf.Name.Sig,
                Filter=pikepdf.Name("/Adobe.PPKLite"),
                SubFilter=pikepdf.Name("/adbe.pkcs7.detached"),
                Contents=pikepdf.String(b"\x00" * 16),
                ByteRange=pikepdf.Array([0, 0, 0, 0]),
            )
        )
        field = pdf.make_indirect(
            pikepdf.Dictionary(FT=pikepdf.Name.Sig, T=pikepdf.String("Firma"), V=signature, Rect=[0, 0, 0, 0])
        )
        pdf.Root.AcroForm = pikepdf.Dictionary(Fields=pikepdf.Array([field]), SigFlags=3)
        pdf.save(path)
    return path


def corrupt(path: Path) -> Path:
    path.write_bytes(b"%PDF-1.7\nthis is not really a pdf\n%%EOF\n")
    return path


def without_pages(path: Path) -> Path:
    pikepdf.new().save(path)
    return path
