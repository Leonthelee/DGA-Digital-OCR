"""Client of `clamd` (the ClamAV daemon) over TCP. It knows nothing about the domain."""

import asyncio
import struct
from collections.abc import AsyncIterator, Awaitable
from dataclasses import dataclass

_END_OF_STREAM = struct.pack(">I", 0)


class ClamdUnavailableError(Exception):
    """The daemon could not scan: connection, timeout, protocol error or an ERROR reply."""


@dataclass(frozen=True, slots=True)
class ScanResult:
    infected: bool
    signature: str | None


class ClamdClient:
    """One connection per call, always closed.

    `timeout_seconds` bounds every network wait that does not depend on the file: connecting, and each block sent
    (a daemon that stops reading is caught at once). `total_timeout_seconds` bounds the whole scan, including the wait
    for the verdict, which grows with the size of the file because clamd scans once it has received everything.
    """

    def __init__(
        self,
        *,
        host: str,
        port: int,
        timeout_seconds: float,
        total_timeout_seconds: float,
        block_size_bytes: int = 65_536,
    ) -> None:
        self._host = host
        self._port = port
        self._timeout = timeout_seconds
        self._total_timeout = total_timeout_seconds
        self._block_size = block_size_bytes

    async def scan(self, content: AsyncIterator[bytes]) -> ScanResult:
        """INSTREAM: the bytes are sent in length-prefixed blocks and never held in memory."""
        try:
            async with asyncio.timeout(self._total_timeout):
                reader, writer = await self._within_timeout(asyncio.open_connection(self._host, self._port))
                try:
                    writer.write(b"zINSTREAM\0")
                    async for block in content:
                        for start in range(0, len(block), self._block_size):
                            part = block[start : start + self._block_size]
                            writer.write(struct.pack(">I", len(part)) + part)
                            await self._within_timeout(writer.drain())
                    writer.write(_END_OF_STREAM)
                    await self._within_timeout(writer.drain())
                    reply = await reader.readuntil(b"\0")
                finally:
                    await self._close(writer)
        except (OSError, TimeoutError, asyncio.IncompleteReadError, asyncio.LimitOverrunError) as exc:
            raise ClamdUnavailableError("clamd did not answer") from exc
        return self._parse(reply)

    async def _within_timeout[T](self, awaitable: Awaitable[T]) -> T:
        async with asyncio.timeout(self._timeout):
            return await awaitable

    async def _close(self, writer: asyncio.StreamWriter) -> None:
        """Closes and waits for the transport, so none is left pending (a `ResourceWarning` otherwise).

        A graceful close first flushes the send buffer, which never ends with a daemon that stopped reading: after
        the inactivity timeout the transport is aborted instead. A reset connection is already closed.
        """
        writer.close()
        try:
            await self._within_timeout(writer.wait_closed())
        except TimeoutError:
            writer.transport.abort()
        except OSError:
            return

    async def ping(self) -> None:
        try:
            async with asyncio.timeout(self._timeout):
                reader, writer = await asyncio.open_connection(self._host, self._port)
                try:
                    writer.write(b"zPING\0")
                    await writer.drain()
                    reply = await reader.readuntil(b"\0")
                finally:
                    await self._close(writer)
        except (OSError, TimeoutError, asyncio.IncompleteReadError, asyncio.LimitOverrunError) as exc:
            raise ClamdUnavailableError("clamd did not answer") from exc
        if reply.rstrip(b"\0").strip() != b"PONG":
            raise ClamdUnavailableError("unexpected reply to PING")

    @staticmethod
    def _parse(reply: bytes) -> ScanResult:
        text = reply.rstrip(b"\0").decode("utf-8", errors="replace").strip()
        if text == "stream: OK":
            return ScanResult(infected=False, signature=None)
        if text.startswith("stream: ") and text.endswith(" FOUND"):
            return ScanResult(infected=True, signature=text.removeprefix("stream: ").removesuffix(" FOUND"))
        raise ClamdUnavailableError("clamd refused or failed the scan")
