"""The test weights: built by `scripts/build_vision_test_weights.py`, or copied from the committed fallback.

Tests and the e2e setup call `ensure_weights`; they never read the models folder directly.
"""

import hashlib
import re
import shutil
from pathlib import Path

HERE = Path(__file__).resolve().parent
HASH_FILE = HERE / "weights.sha256"
COMMITTED_DIR = HERE / "committed_weights"  # empty unless CI cannot reproduce the hash (design decision 17)
MODELS_DIR = HERE / "models"
BLOCK_BYTES = 1024 * 1024
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
BUILD_INSTRUCTION = "run `python scripts/build_vision_test_weights.py` (inside the test image) to build them"


class WeightsError(Exception):
    """The test weights are missing or are not the ones whose hash is committed."""


def sha256_of_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while block := stream.read(BLOCK_BYTES):
            digest.update(block)
    return digest.hexdigest()


def committed_hash() -> str:
    value = HASH_FILE.read_text(encoding="utf-8").strip()
    if not _SHA256.match(value):
        raise WeightsError(f"{HASH_FILE.name} does not hold a SHA-256")
    return value


def _verified(path: Path, expected: str) -> None:
    actual = sha256_of_file(path)
    if actual != expected:
        raise WeightsError(f"{path.name} hashes to {actual}, not to the committed {expected}")


def ensure_weights(models_dir: Path) -> str:
    """Returns the committed hash after making sure `<hash>.pt` is in `models_dir` and hashes to its name."""
    expected = committed_hash()
    target = models_dir / f"{expected}.pt"
    if not target.is_file():
        fallback = COMMITTED_DIR / f"{expected}.pt"
        if not fallback.is_file():
            raise WeightsError(f"no test weights {expected}: {BUILD_INSTRUCTION}")
        _verified(fallback, expected)  # never copy a file that is not the pinned one
        models_dir.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(fallback, target)
    _verified(target, expected)
    return expected
