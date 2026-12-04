"""Synthetic pages with the nine vision classes, made with Pillow only. Pure and seeded; never a real DGA document.

The shapes are simple on purpose: a tiny model trained from scratch must learn them in a few minutes on a CPU.
"""

import math
import random
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageDraw

from src.domains.vision.models import VisionClass

PAGE_SIZE = (640, 640)
BACKGROUND = (255, 255, 255)
CLASS_NAMES = tuple(vision_class.value for vision_class in VisionClass)
PDF_SIDE_INCHES = 9
_MIN_SIDE = 90
_MAX_SIDE = 260
_MARGIN = 20
_PLACEMENT_ATTEMPTS = 50

Box = tuple[int, int, int, int]  # left, top, right, bottom, in pixels of the page


@dataclass(frozen=True, slots=True)
class RegionSpec:
    klass: VisionClass
    box: Box


@dataclass(frozen=True, slots=True)
class PageSpec:
    regions: tuple[RegionSpec, ...]
    seed: int = 0


@dataclass(frozen=True, slots=True)
class Label:
    """A YOLO label: the class index and the box as fractions of the page (center and size)."""

    class_index: int
    center_x: float
    center_y: float
    width: float
    height: float

    def as_line(self) -> str:
        return f"{self.class_index} {self.center_x:.6f} {self.center_y:.6f} {self.width:.6f} {self.height:.6f}"


# ---- the nine shapes ------------------------------------------------------------------------------------------------
def _stamp(draw: ImageDraw.ImageDraw, box: Box, rng: random.Random) -> None:
    draw.ellipse(box, fill=(20, 20, 110))
    inset = max(8, (box[2] - box[0]) // 8)
    draw.ellipse((box[0] + inset, box[1] + inset, box[2] - inset, box[3] - inset), outline=(255, 255, 255), width=4)


def _seal(draw: ImageDraw.ImageDraw, box: Box, rng: random.Random) -> None:
    draw.ellipse(box, outline=(110, 20, 20), width=6)
    inset = max(14, (box[2] - box[0]) // 6)
    draw.ellipse((box[0] + inset, box[1] + inset, box[2] - inset, box[3] - inset), outline=(110, 20, 20), width=6)


def _signature(draw: ImageDraw.ImageDraw, box: Box, rng: random.Random) -> None:
    left, top, right, bottom = box
    points = [(left, (top + bottom) // 2)]
    for step in range(1, 9):
        points.append((left + (right - left) * step // 8, rng.randint(top, bottom)))
    draw.line(points, fill=(0, 0, 90), width=3, joint="curve")


def _table(draw: ImageDraw.ImageDraw, box: Box, rng: random.Random) -> None:
    left, top, right, bottom = box
    draw.rectangle(box, outline=(0, 0, 0), width=3)
    for row in range(1, 4):
        y = top + (bottom - top) * row // 4
        draw.line((left, y, right, y), fill=(0, 0, 0), width=3)
    for column in range(1, 3):
        x = left + (right - left) * column // 3
        draw.line((x, top, x, bottom), fill=(0, 0, 0), width=3)


def _drawing(draw: ImageDraw.ImageDraw, box: Box, rng: random.Random) -> None:
    draw.rectangle(box, outline=(0, 90, 0), width=3)
    draw.line((box[0], box[1], box[2], box[3]), fill=(0, 90, 0), width=3)
    draw.line((box[0], box[3], box[2], box[1]), fill=(0, 90, 0), width=3)


def _damage(draw: ImageDraw.ImageDraw, box: Box, rng: random.Random) -> None:
    draw.ellipse(box, fill=(150, 150, 150))


def _typewritten(draw: ImageDraw.ImageDraw, box: Box, rng: random.Random) -> None:
    left, top, right, bottom = box
    for row_top in range(top, bottom - 12, 20):
        x = left
        while x < right - 8:
            draw.rectangle((x, row_top, x + 6, row_top + 12), fill=(0, 0, 0))
            x += 11 if rng.random() > 0.15 else 20


def _wavy(draw: ImageDraw.ImageDraw, box: Box, color: tuple[int, int, int], width: int, slant: float) -> None:
    left, top, right, bottom = box
    middle, amplitude = (top + bottom) / 2, (bottom - top) / 4
    points = [
        (x, middle + amplitude * math.sin((x - left) / 14) + slant * (x - left - (right - left) / 2))
        for x in range(left, right, 3)
    ]
    draw.line(points, fill=color, width=width, joint="curve")


def _handwriting(draw: ImageDraw.ImageDraw, box: Box, rng: random.Random) -> None:
    _wavy(draw, box, (0, 0, 0), 2, 0.0)


def _old_handwriting(draw: ImageDraw.ImageDraw, box: Box, rng: random.Random) -> None:
    _wavy(draw, box, (90, 60, 20), 5, 0.25)


_SHAPES = {
    VisionClass.STAMP: _stamp,
    VisionClass.SEAL: _seal,
    VisionClass.SIGNATURE: _signature,
    VisionClass.TABLE: _table,
    VisionClass.DRAWING: _drawing,
    VisionClass.DAMAGE: _damage,
    VisionClass.TYPEWRITTEN: _typewritten,
    VisionClass.HANDWRITING: _handwriting,
    VisionClass.OLD_HANDWRITING: _old_handwriting,
}


# ---- pages ----------------------------------------------------------------------------------------------------------
def draw_page(spec: PageSpec, size: tuple[int, int] = PAGE_SIZE) -> tuple[Image.Image, list[Label]]:
    """The same spec always gives the same pixels and the same labels."""
    image = Image.new("RGB", size, BACKGROUND)
    draw = ImageDraw.Draw(image)
    labels: list[Label] = []
    for index, region in enumerate(spec.regions):
        rng = random.Random(spec.seed * 1000 + index)  # noqa: S311  # seeded drawing noise, not security
        _SHAPES[region.klass](draw, region.box, rng)
        left, top, right, bottom = region.box
        labels.append(
            Label(
                CLASS_NAMES.index(region.klass.value),
                (left + right) / 2 / size[0],
                (top + bottom) / 2 / size[1],
                (right - left) / size[0],
                (bottom - top) / size[1],
            )
        )
    return image, labels


def _overlaps(box: Box, others: list[Box]) -> bool:
    return any(
        box[0] < other[2] + _MARGIN and other[0] < box[2] + _MARGIN
        and box[1] < other[3] + _MARGIN and other[1] < box[3] + _MARGIN
        for other in others
    )  # fmt: skip


def random_spec(rng: random.Random, seed: int, size: tuple[int, int] = PAGE_SIZE) -> PageSpec:
    """One to three non-overlapping regions of random classes, sizes and places."""
    regions: list[RegionSpec] = []
    for _ in range(rng.randint(1, 3)):
        klass = rng.choice(list(VisionClass))
        for _attempt in range(_PLACEMENT_ATTEMPTS):
            width, height = rng.randint(_MIN_SIDE, _MAX_SIDE), rng.randint(_MIN_SIDE, _MAX_SIDE)
            if klass in {VisionClass.STAMP, VisionClass.SEAL}:
                height = width
            left, top = (
                rng.randint(_MARGIN, size[0] - width - _MARGIN),
                rng.randint(_MARGIN, size[1] - height - _MARGIN),
            )
            box = (left, top, left + width, top + height)
            if not _overlaps(box, [region.box for region in regions]):
                regions.append(RegionSpec(klass, box))
                break
    return PageSpec(tuple(regions), seed)


def make_dataset(directory: Path, count: int, seed: int) -> Path:
    """Writes `images/`, `labels/` and `data.yaml` (class names in `VisionClass` order); returns the `data.yaml`."""
    rng = random.Random(seed)  # noqa: S311  # seeded synthetic data, not security
    images, labels = directory / "images", directory / "labels"
    images.mkdir(parents=True)
    labels.mkdir()
    for number in range(count):
        image, page_labels = draw_page(random_spec(rng, number))
        image.save(images / f"{number:04d}.png")
        (labels / f"{number:04d}.txt").write_text("\n".join(label.as_line() for label in page_labels) + "\n", "utf-8")
    names = "\n".join(f"  {index}: {name}" for index, name in enumerate(CLASS_NAMES))
    data = directory / "data.yaml"
    data.write_text(f"path: {directory.as_posix()}\ntrain: images\nval: images\nnames:\n{names}\n", encoding="utf-8")
    return data


def build_pdf(spec: PageSpec, path: Path, *, dpi: int = 300, mode: str = "RGB") -> Path:
    """The page as the full-page scan of a one-page PDF at `dpi`, gray (`L`) or `RGB`.

    The page is a 9 inch square, so rendering it at 72 dpi gives about the 640 pixels the model was trained on.
    """
    image, _ = draw_page(spec)
    side = PDF_SIDE_INCHES * dpi
    image.resize((side, side), Image.Resampling.BICUBIC).convert(mode).save(path, "PDF", resolution=dpi)
    return path


# Pages the model never saw while training (the dataset seeds are 0 to 299; these have their own).
STAMP_PAGE = PageSpec((RegionSpec(VisionClass.STAMP, (200, 150, 400, 350)),), seed=900)
TABLE_PAGE = PageSpec((RegionSpec(VisionClass.TABLE, (120, 200, 520, 460)),), seed=901)
STAMP_AND_TABLE_PAGE = PageSpec(
    (RegionSpec(VisionClass.STAMP, (60, 60, 240, 240)), RegionSpec(VisionClass.TABLE, (300, 280, 600, 540))),
    seed=902,
)
