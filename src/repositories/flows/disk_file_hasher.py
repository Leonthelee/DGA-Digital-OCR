from pathlib import Path

import anyio

from src.repositories.flows.disk_model_store import sha256_of_file


class DiskFileHasher:
    """Implements `FileHasher`: streams the file in 1 MiB blocks in a worker thread."""

    async def hash_of(self, path: Path) -> str:
        return await anyio.to_thread.run_sync(sha256_of_file, path)
