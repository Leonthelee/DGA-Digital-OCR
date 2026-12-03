"""Runs an external program without blocking the event loop, and never leaves it running behind."""

import asyncio
import contextlib
import os
import signal
import sys
from collections.abc import Sequence
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class CommandResult:
    exit_code: int
    stdout: bytes
    stderr: bytes


def _kill(process: asyncio.subprocess.Process) -> None:
    with contextlib.suppress(ProcessLookupError):
        if sys.platform == "win32":
            process.kill()
        else:
            # The program may have started children (OCRmyPDF starts Tesseract and Ghostscript): kill the group.
            os.killpg(process.pid, signal.SIGKILL)


async def run_command(args: Sequence[str], *, timeout_seconds: float | None = None) -> CommandResult:
    """Raises `TimeoutError` after `timeout_seconds`. Cancelling the caller also stops the program."""
    process = await asyncio.create_subprocess_exec(
        *args,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        start_new_session=sys.platform != "win32",
    )
    try:
        async with asyncio.timeout(timeout_seconds):
            stdout, stderr = await process.communicate()
    except BaseException:
        _kill(process)
        with contextlib.suppress(ProcessLookupError):
            await process.wait()
        raise
    return CommandResult(exit_code=process.returncode or 0, stdout=stdout, stderr=stderr)
