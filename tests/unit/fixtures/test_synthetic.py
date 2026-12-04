import random

import pikepdf

from src.domains.vision.models import VisionClass
from tests.fixtures.vision import synthetic
from tests.fixtures.vision.synthetic import PageSpec, RegionSpec


def _spec() -> PageSpec:
    return PageSpec(
        (
            RegionSpec(VisionClass.STAMP, (40, 40, 200, 200)),
            RegionSpec(VisionClass.TABLE, (300, 100, 600, 300)),
            RegionSpec(VisionClass.SIGNATURE, (50, 400, 300, 500)),
        ),
        seed=3,
    )


def test_the_same_spec_gives_the_same_bytes() -> None:
    first, _ = synthetic.draw_page(_spec())
    second, _ = synthetic.draw_page(_spec())

    assert first.tobytes() == second.tobytes()


def test_every_class_can_be_drawn_and_leaves_ink_on_the_page() -> None:
    for klass in VisionClass:
        image, _ = synthetic.draw_page(PageSpec((RegionSpec(klass, (100, 100, 300, 300)),)))

        assert image.getbbox() is not None
        assert image.convert("L").getextrema()[0] < 255, klass


def test_labels_lie_in_0_to_1_and_use_the_class_order() -> None:
    _, labels = synthetic.draw_page(_spec())

    assert [label.class_index for label in labels] == [3, 6, 5]
    for label in labels:
        assert label.center_x - label.width / 2 >= 0
        assert label.center_x + label.width / 2 <= 1
        assert label.center_y - label.height / 2 >= 0
        assert label.center_y + label.height / 2 <= 1


def test_the_dataset_has_images_labels_and_the_nine_names_in_order(tmp_path) -> None:
    data = synthetic.make_dataset(tmp_path / "set", count=5, seed=0)

    assert len(list((tmp_path / "set" / "images").glob("*.png"))) == 5
    assert len(list((tmp_path / "set" / "labels").glob("*.txt"))) == 5
    names = [line.split(": ")[1] for line in data.read_text("utf-8").splitlines() if line.startswith("  ")]
    assert names == [vision_class.value for vision_class in VisionClass]


def test_the_dataset_is_reproducible(tmp_path) -> None:
    synthetic.make_dataset(tmp_path / "a", count=8, seed=1)
    synthetic.make_dataset(tmp_path / "b", count=8, seed=1)

    for path in sorted((tmp_path / "a").rglob("*.*")):
        twin = tmp_path / "b" / path.relative_to(tmp_path / "a")
        if path.name != "data.yaml":  # it holds the folder name
            assert path.read_bytes() == twin.read_bytes()


def test_random_specs_stay_inside_the_page() -> None:
    rng = random.Random(0)  # noqa: S311  # seeded test data, not security
    for number in range(50):
        for region in synthetic.random_spec(rng, number).regions:
            left, top, right, bottom = region.box
            assert 0 <= left < right <= synthetic.PAGE_SIZE[0]
            assert 0 <= top < bottom <= synthetic.PAGE_SIZE[1]


def test_build_pdf_makes_a_one_page_pdf(tmp_path) -> None:
    path = synthetic.build_pdf(_spec(), tmp_path / "page.pdf", dpi=100, mode="L")

    with pikepdf.open(path) as pdf:
        assert len(pdf.pages) == 1
