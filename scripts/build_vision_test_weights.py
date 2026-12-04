"""Builds the tiny YOLO used by the tests of the vision domain, from scratch, on synthetic pages (design decision 12).

    python scripts/build_vision_test_weights.py [--update]

Run it inside the test image (`docker run --rm -v ...`) so the SHA-256 is the one of the project's CPU build. Only this
script and `tests/fixtures/vision/weights.sha256` are committed; the weights land in `tests/fixtures/vision/models/`
(git-ignored). Nothing is downloaded: the model is built from `yolov8n.yaml` and every constant below is fixed.
Exit codes: 0 the hash is the committed one (or was updated) and the held-out pages are read right; 1 otherwise.
"""

import argparse
import hashlib
import io
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))  # `python scripts/x.py` puts only scripts/ on the path

import torch  # noqa: E402  # after the path line: the project modules below import from the repository root
from ultralytics.models import YOLO  # noqa: E402

from tests.fixtures.vision import synthetic  # noqa: E402
from tests.fixtures.vision.weights import HASH_FILE, MODELS_DIR  # noqa: E402

SEED = 0
DATASET_PAGES = 300
IMAGE_SIZE = 320
EPOCHS = 60
BATCH = 16
THREADS = 1  # the same arithmetic order on any machine, so the bytes do not depend on the core count
CONFIDENCE = 0.25
TRAINING_OPTIONS = {
    "device": "cpu",
    "workers": 0,
    "amp": False,
    "plots": False,
    "val": False,
    "deterministic": True,
    "pretrained": False,
    "cache": False,
    "verbose": False,
    # No augmentation: the pages are already varied and the run must be reproducible.
    "mosaic": 0.0,
    "close_mosaic": 0,
    "mixup": 0.0,
    "fliplr": 0.0,
    "flipud": 0.0,
    "hsv_h": 0.0,
    "hsv_s": 0.0,
    "hsv_v": 0.0,
    "degrees": 0.0,
    "translate": 0.0,
    "scale": 0.0,
    "erasing": 0.0,
    "auto_augment": None,
    "optimizer": "AdamW",
    "lr0": 0.002,
}
HELD_OUT = {"stamp": synthetic.STAMP_PAGE, "table": synthetic.TABLE_PAGE}


def _canonical_bytes(trained: Path) -> bytes:
    """The final model without what varies between runs (dates, paths, optimizer, training arguments)."""
    network = YOLO(str(trained), task="detect").model.float().eval()
    network.args = {}
    for name in ("pt_path", "ckpt_path"):
        if hasattr(network, name):
            delattr(network, name)
    buffer = io.BytesIO()  # a buffer, so the zip does not carry a file name
    torch.save({"model": network}, buffer)
    return buffer.getvalue()


def _train(work: Path) -> bytes:
    data = synthetic.make_dataset(work / "dataset", DATASET_PAGES, SEED)
    model = YOLO("yolov8n.yaml", task="detect")
    model.train(
        data=str(data), epochs=EPOCHS, imgsz=IMAGE_SIZE, batch=BATCH, seed=SEED,
        project=str(work / "runs"), name="train", exist_ok=True, **TRAINING_OPTIONS,
    )  # fmt: skip
    return _canonical_bytes(work / "runs" / "train" / "weights" / "last.pt")


def _classes_found(weights: Path, work: Path) -> dict[str, set[str]]:
    model = YOLO(str(weights), task="detect")
    found: dict[str, set[str]] = {}
    for name, spec in HELD_OUT.items():
        image, _ = synthetic.draw_page(spec)
        path = work / f"held_out_{name}.png"
        image.save(path)
        result = model.predict(source=str(path), imgsz=IMAGE_SIZE, conf=CONFIDENCE, device="cpu", verbose=False)[0]
        found[name] = {str(model.names[int(index)]) for index in result.boxes.cls.tolist()}
    return found


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--update", action="store_true", help="rewrite weights.sha256 with the hash obtained")
    arguments = parser.parse_args()
    torch.set_num_threads(THREADS)
    with tempfile.TemporaryDirectory() as folder:
        work = Path(folder)
        content = _train(work)
        digest = hashlib.sha256(content).hexdigest()
        built = work / f"{digest}.pt"
        built.write_bytes(content)
        MODELS_DIR.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(built, MODELS_DIR / f"{digest}.pt")
        committed = HASH_FILE.read_text(encoding="utf-8").strip() if HASH_FILE.is_file() else ""
        if digest != committed and not arguments.update:
            print(
                f"SHA-256 obtained {digest}\nSHA-256 committed {committed or '(none)'}\nrun with --update to accept it"
            )
            return 1
        if digest != committed:
            HASH_FILE.write_text(digest + "\n", encoding="utf-8")
            print(f"{HASH_FILE.name} rewritten: {digest}")
        found = _classes_found(built, work)
    for name, classes in found.items():
        print(f"held-out page {name}: {sorted(classes)}")
    if any(name not in classes for name, classes in found.items()):
        print("the held-out stamp and table pages were not read as stamp and table")
        return 1
    print(f"OK {digest}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
