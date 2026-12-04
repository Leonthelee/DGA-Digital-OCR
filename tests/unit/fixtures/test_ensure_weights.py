import hashlib
from pathlib import Path

import pytest

from tests.fixtures.vision import weights
from tests.fixtures.vision.weights import WeightsError, ensure_weights

CONTENT = b"synthetic weights for the test of ensure_weights"
DIGEST = hashlib.sha256(CONTENT).hexdigest()


@pytest.fixture
def folders(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path]:
    hash_file = tmp_path / "weights.sha256"
    hash_file.write_text(DIGEST + "\n", encoding="utf-8")
    committed, models = tmp_path / "committed_weights", tmp_path / "models"
    committed.mkdir()
    models.mkdir()
    monkeypatch.setattr(weights, "HASH_FILE", hash_file)
    monkeypatch.setattr(weights, "COMMITTED_DIR", committed)
    return models, committed


def test_the_file_the_script_built_is_used(folders) -> None:
    models, committed = folders
    (models / f"{DIGEST}.pt").write_bytes(CONTENT)

    assert ensure_weights(models) == DIGEST
    assert not (committed / f"{DIGEST}.pt").exists()


def test_the_committed_fallback_is_copied_when_the_script_built_nothing(folders) -> None:
    models, committed = folders
    (committed / f"{DIGEST}.pt").write_bytes(CONTENT)

    assert ensure_weights(models) == DIGEST
    assert (models / f"{DIGEST}.pt").read_bytes() == CONTENT


def test_neither_file_is_an_error_that_says_how_to_build_them(folders) -> None:
    models, _ = folders

    with pytest.raises(WeightsError, match="build_vision_test_weights"):
        ensure_weights(models)


def test_a_file_with_other_content_under_the_right_name_is_an_error(folders) -> None:
    models, _ = folders
    (models / f"{DIGEST}.pt").write_bytes(CONTENT + b"x")

    with pytest.raises(WeightsError, match="committed"):
        ensure_weights(models)


def test_a_fallback_with_other_content_is_not_copied(folders) -> None:
    models, committed = folders
    (committed / f"{DIGEST}.pt").write_bytes(CONTENT + b"x")

    with pytest.raises(WeightsError):
        ensure_weights(models)
    assert not (models / f"{DIGEST}.pt").exists()


def test_a_hash_file_that_is_not_a_sha256_is_an_error(folders) -> None:
    models, _ = folders
    weights.HASH_FILE.write_text("not a hash\n", encoding="utf-8")

    with pytest.raises(WeightsError):
        ensure_weights(models)
