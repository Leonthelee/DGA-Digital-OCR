import asyncio
from contextlib import AbstractAsyncContextManager

from src.infrastructure.gpu import GpuTurn

TIMEOUT_SECONDS = 10  # a deadlock must fail the test, not freeze it


class Probe:
    """Counts how many users are inside their section at once."""

    def __init__(self) -> None:
        self.inside = 0
        self.peak = 0
        self.finished = 0

    async def use(self, section: AbstractAsyncContextManager[None]) -> None:
        async with section:
            self.inside += 1
            self.peak = max(self.peak, self.inside)
            await asyncio.sleep(0.01)
            self.inside -= 1
        self.finished += 1


async def _run(*users: object) -> None:
    await asyncio.wait_for(asyncio.gather(*users), timeout=TIMEOUT_SECONDS)  # type: ignore[arg-type]  # coroutines


async def test_two_torch_sections_on_cpu_never_overlap() -> None:
    turn, probe = GpuTurn(), Probe()

    await _run(*(probe.use(turn.torch_section("cpu")) for _ in range(5)))

    assert probe.peak == 1


async def test_hold_on_cpu_does_not_serialize() -> None:
    turn, probe = GpuTurn(), Probe()

    await _run(*(probe.use(turn.hold("cpu")) for _ in range(5)))

    assert probe.peak == 5


async def test_a_torch_section_on_cuda_and_a_hold_on_cuda_never_overlap() -> None:
    turn, probe = GpuTurn(), Probe()

    await _run(
        *(probe.use(turn.torch_section("cuda")) for _ in range(3)),
        *(probe.use(turn.hold("cuda")) for _ in range(3)),
    )

    assert probe.peak == 1


async def test_a_hold_on_cpu_does_not_wait_for_a_torch_section_on_cuda() -> None:
    turn, probe = GpuTurn(), Probe()

    await _run(probe.use(turn.torch_section("cuda")), probe.use(turn.hold("cpu")))

    assert probe.peak == 2


async def test_many_tasks_mixing_every_kind_of_user_do_not_deadlock() -> None:
    turn, probe = GpuTurn(), Probe()
    users = []
    for _ in range(15):
        users.append(probe.use(turn.hold("cuda")))
        users.append(probe.use(turn.torch_section("cuda")))
        users.append(probe.use(turn.torch_section("cpu")))

    await _run(*users)

    assert probe.finished == 45
