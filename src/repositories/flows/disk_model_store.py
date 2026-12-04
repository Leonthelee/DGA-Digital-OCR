"""The read-only store of weights and prompts on disk (`APP_MODEL_DIR`). A file is present only if its content hashes
to its name: the name alone is never trusted (REQ-FLOW-007)."""

import hashlib
import re
from pathlib import Path

import anyio

BLOCK_BYTES = 1024 * 1024
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_DIGEST_PREFIX = "sha256:"
_PROMPT_SUFFIX = ".txt"
_DIGEST_SUFFIX = ".digest"


def sha256_of_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while block := stream.read(BLOCK_BYTES):
            digest.update(block)
    return digest.hexdigest()


class DiskModelStore:
    """Implements `ModelStore`. Verified results are kept per (name, size, mtime) so big files are hashed once."""

    def __init__(self, root: Path) -> None:
        self._root = root
        self._verified: dict[tuple[str, int, int], bool] = {}

    def _candidates(self, sha256: str, *, prompt: bool) -> list[Path]:
        if not _SHA256.match(sha256) or not self._root.is_dir():
            return []  # validated before touching the file system: no path traversal
        if prompt:
            return [path for path in [self._root / f"{sha256}{_PROMPT_SUFFIX}"] if path.is_file()]
        return sorted(
            path
            for path in self._root.iterdir()
            if path.is_file()
            and (path.name == sha256 or path.name.startswith(f"{sha256}."))
            and path.suffix not in {_PROMPT_SUFFIX, _DIGEST_SUFFIX}
        )

    def _matches(self, path: Path, sha256: str) -> bool:
        stat = path.stat()
        key = (path.name, stat.st_size, stat.st_mtime_ns)
        if key not in self._verified:
            self._verified[key] = sha256_of_file(path) == sha256
        return self._verified[key]

    def _verified_path(self, sha256: str, *, prompt: bool) -> Path:
        for path in self._candidates(sha256, prompt=prompt):
            if self._matches(path, sha256):
                return path
        raise FileNotFoundError(sha256)

    async def has_weights(self, sha256: str) -> bool:
        return await anyio.to_thread.run_sync(self._present, sha256, False)

    async def has_prompt(self, sha256: str) -> bool:
        return await anyio.to_thread.run_sync(self._present, sha256, True)

    def _present(self, sha256: str, prompt: bool) -> bool:
        try:
            self._verified_path(sha256, prompt=prompt)
        except FileNotFoundError:
            return False
        return True

    def path_of(self, sha256: str) -> Path:
        return self._verified_path(sha256, prompt=False)

    def prompt_path_of(self, sha256: str) -> Path:
        return self._verified_path(sha256, prompt=True)

    def digest_of(self, weights_sha256: str) -> str:
        """The digest the operator registered for the language model built from those weights (not hash-verified)."""
        if not _SHA256.match(weights_sha256):
            raise FileNotFoundError(weights_sha256)
        text = (self._root / f"{weights_sha256}{_DIGEST_SUFFIX}").read_text(encoding="utf-8").strip().lower()
        digest = text.removeprefix(_DIGEST_PREFIX).strip()
        if not _SHA256.match(digest):
            raise FileNotFoundError(weights_sha256)
        return digest
