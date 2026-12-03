import hashlib
from pathlib import Path

import pytest

from src.repositories.flows import disk_model_store
from src.repositories.flows.disk_file_hasher import DiskFileHasher
from src.repositories.flows.disk_model_store import DiskModelStore

pytestmark = pytest.mark.integration

WEIGHTS = b"weights of a tiny model"
SHA = hashlib.sha256(WEIGHTS).hexdigest()


def _store(tmp_path: Path, name: str, content: bytes = WEIGHTS) -> DiskModelStore:
    (tmp_path / name).write_bytes(content)
    return DiskModelStore(tmp_path)


@pytest.mark.req("REQ-FLOW-007")
async def test_a_file_whose_content_matches_its_name_is_present(tmp_path: Path) -> None:
    store = _store(tmp_path, f"{SHA}.pt")
    assert await store.has_weights(SHA)
    assert store.path_of(SHA) == tmp_path / f"{SHA}.pt"


@pytest.mark.req("REQ-FLOW-007")
async def test_a_file_with_other_content_is_absent(tmp_path: Path) -> None:
    store = _store(tmp_path, f"{SHA}.pt", b"something else")
    assert not await store.has_weights(SHA)
    with pytest.raises(FileNotFoundError):
        store.path_of(SHA)


@pytest.mark.req("REQ-FLOW-007")
@pytest.mark.parametrize("bad", ["../x", SHA.upper(), SHA[:63], ""])
async def test_missing_files_and_bad_input(tmp_path: Path, bad: str) -> None:
    store = DiskModelStore(tmp_path)
    assert not await store.has_weights(SHA)
    assert not await store.has_weights(bad)
    assert not await store.has_prompt(bad)


@pytest.mark.req("REQ-FLOW-007")
async def test_prompts_are_text_files(tmp_path: Path) -> None:
    store = _store(tmp_path, f"{SHA}.txt")
    assert await store.has_prompt(SHA)
    assert not await store.has_weights(SHA)
    other = tmp_path / "other"
    other.mkdir()
    assert not await _store(other, f"{SHA}.pt").has_prompt(SHA)


@pytest.mark.req("REQ-EXT-007")
def test_the_registered_digest(tmp_path: Path) -> None:
    digest = "AB" * 32
    store = _store(tmp_path, f"{SHA}.digest", f"sha256:{digest}\n".encode())
    assert store.digest_of(SHA) == digest.lower()

    (tmp_path / f"{SHA}.digest").write_text("0123456789", encoding="utf-8")
    with pytest.raises(FileNotFoundError):
        store.digest_of(SHA)
    with pytest.raises(FileNotFoundError):
        store.digest_of("e" * 64)


@pytest.mark.req("REQ-FLOW-007")
async def test_an_unchanged_file_is_hashed_once(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    store = _store(tmp_path, f"{SHA}.pt")
    calls: list[Path] = []
    original = disk_model_store.sha256_of_file

    def counting(path: Path) -> str:
        calls.append(path)
        return original(path)

    monkeypatch.setattr(disk_model_store, "sha256_of_file", counting)
    assert await store.has_weights(SHA)
    assert await store.has_weights(SHA)
    store.path_of(SHA)
    assert len(calls) == 1


@pytest.mark.req("REQ-FLOW-012")
async def test_the_file_hasher(tmp_path: Path) -> None:
    content = bytes(range(256)) * (3 * 4096)  # 3 MiB
    path = tmp_path / "output.pdf"
    path.write_bytes(content)
    assert await DiskFileHasher().hash_of(path) == hashlib.sha256(content).hexdigest()
