"""Who may run a PyTorch model or use the GPU right now, for every user in the process (vision, extraction)."""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

CUDA = "cuda"


class GpuTurn:
    """One instance per process, shared by every user. Lock order is always the torch lock first, then the GPU lock."""

    def __init__(self) -> None:
        self._torch_lock = asyncio.Lock()
        self._gpu_lock = asyncio.Lock()

    @asynccontextmanager
    async def torch_section(self, device: str) -> AsyncIterator[None]:
        """Serializes every PyTorch user, `cpu` included: the `random`, `numpy` and `torch` seeds are process state."""
        async with self._torch_lock:
            if device == CUDA:
                async with self._gpu_lock:
                    yield
            else:
                yield

    @asynccontextmanager
    async def hold(self, device: str) -> AsyncIterator[None]:
        """One GPU model at a time, also for users that are not PyTorch (Ollama); for `cpu` it does nothing."""
        if device == CUDA:
            async with self._gpu_lock:
                yield
        else:
            yield
