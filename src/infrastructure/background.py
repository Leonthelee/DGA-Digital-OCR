"""A small loop for housekeeping that must run while the application is up."""

import asyncio
from collections.abc import Awaitable, Callable

from src.core.logging import get_logger

_log = get_logger("background")


async def run_periodically(action: Callable[[], Awaitable[object]], *, every_seconds: float) -> None:
    """Runs `action` every `every_seconds` until the task is cancelled. A failing action does not stop the loop."""
    while True:
        await asyncio.sleep(every_seconds)
        try:
            await action()
        except Exception:  # noqa: BLE001  # boundary: the loop must survive a failing action
            _log.warning("periodic_action_failed", exc_info=True)
