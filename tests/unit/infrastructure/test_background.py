import asyncio

import pytest

from src.infrastructure.background import run_periodically


async def test_runs_the_action_repeatedly():
    calls = 0

    async def action() -> None:
        nonlocal calls
        calls += 1

    task = asyncio.create_task(run_periodically(action, every_seconds=0.01))
    await asyncio.sleep(0.15)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task

    assert calls >= 2


async def test_survives_a_failing_action():
    calls = 0

    async def action() -> None:
        nonlocal calls
        calls += 1
        if calls == 1:
            raise RuntimeError("boom")

    task = asyncio.create_task(run_periodically(action, every_seconds=0.01))
    await asyncio.sleep(0.15)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task

    assert calls >= 2


async def test_stops_on_cancel():
    task = asyncio.create_task(run_periodically(lambda: asyncio.sleep(0), every_seconds=10))
    await asyncio.sleep(0)
    task.cancel()

    with pytest.raises(asyncio.CancelledError):
        await task
