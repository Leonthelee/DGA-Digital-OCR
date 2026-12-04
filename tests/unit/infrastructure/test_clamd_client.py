import asyncio
import struct
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

import pytest

from src.infrastructure.datasources.clamd import ClamdClient, ClamdUnavailableError, ScanResult

Handler = Callable[[asyncio.StreamReader, asyncio.StreamWriter], Awaitable[None]]


@asynccontextmanager
async def fake_clamd(handler: Handler) -> AsyncIterator[int]:
    """A fake `clamd` on loopback. Yields its port."""
    server = await asyncio.start_server(handler, "127.0.0.1", 0)
    try:
        yield server.sockets[0].getsockname()[1]
    finally:
        server.close()
        await server.wait_closed()


def _client(port: int, timeout_seconds: float, total_timeout_seconds: float = 5) -> ClamdClient:
    return ClamdClient(
        host="127.0.0.1", port=port, timeout_seconds=timeout_seconds, total_timeout_seconds=total_timeout_seconds
    )


def replying(reply: bytes, received: list[bytes] | None = None) -> Handler:
    async def handler(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        command = await reader.readuntil(b"\0")
        if received is not None:
            received.append(command)
            while True:
                size = struct.unpack(">I", await reader.readexactly(4))[0]
                if size == 0:
                    break
                received.append(await reader.readexactly(size))
        writer.write(reply)
        await writer.drain()
        writer.close()

    return handler


async def blocks(*parts: bytes) -> AsyncIterator[bytes]:
    for part in parts:
        yield part


@pytest.mark.req("REQ-OCR-008")
async def test_clean_stream():
    received: list[bytes] = []
    async with fake_clamd(replying(b"stream: OK\0", received)) as port:
        client = _client(port, 2)

        result = await client.scan(blocks(b"abc", b"defg"))

    assert result == ScanResult(infected=False, signature=None)
    assert received == [b"zINSTREAM\0", b"abc", b"defg"]


@pytest.mark.req("REQ-OCR-008")
async def test_infected_stream():
    async with fake_clamd(replying(b"stream: Eicar-Test-Signature FOUND\0", [])) as port:
        client = _client(port, 2)

        result = await client.scan(blocks(b"x"))

    assert result == ScanResult(infected=True, signature="Eicar-Test-Signature")


@pytest.mark.req("REQ-OCR-008")
async def test_error_reply_is_unavailable():
    async with fake_clamd(replying(b"INSTREAM size limit exceeded. ERROR\0", [])) as port:
        client = _client(port, 2)

        with pytest.raises(ClamdUnavailableError):
            await client.scan(blocks(b"x"))


@pytest.mark.req("REQ-OCR-008")
async def test_connection_refused():
    async with fake_clamd(replying(b"")) as port:
        pass  # the server is closed again: nobody listens on that port
    client = _client(port, 2)

    with pytest.raises(ClamdUnavailableError):
        await client.scan(blocks(b"x"))


@pytest.mark.req("REQ-OCR-008")
async def test_timeout():
    async def silent(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        await reader.read()  # never answers: it waits until the client gives up and closes
        writer.close()

    async with fake_clamd(silent) as port:
        client = _client(port, 0.2, total_timeout_seconds=0.4)

        with pytest.raises(ClamdUnavailableError):
            await client.scan(blocks(b"x"))


@pytest.mark.req("REQ-OCR-008")
async def test_every_connection_is_closed_and_awaited(monkeypatch):
    awaited: list[asyncio.StreamWriter] = []
    original = asyncio.StreamWriter.wait_closed

    async def spy(self: asyncio.StreamWriter) -> None:
        awaited.append(self)
        await original(self)

    monkeypatch.setattr(asyncio.StreamWriter, "wait_closed", spy)
    async with fake_clamd(replying(b"stream: OK\0", [])) as port:
        await _client(port, 2).scan(blocks(b"x"))
        await _client(port, 2).scan(blocks(b"y"))
    async with fake_clamd(replying(b"PONG\0")) as port:
        await _client(port, 2).ping()

    assert len(awaited) == 3  # two scans and one ping; the fake server's handlers never wait for their writers
    assert all(writer.is_closing() for writer in awaited)


@pytest.mark.req("REQ-OCR-008")
async def test_ping():
    async with fake_clamd(replying(b"PONG\0")) as port:
        await _client(port, 2).ping()
    async with fake_clamd(replying(b"NOPE\0")) as port:
        with pytest.raises(ClamdUnavailableError):
            await _client(port, 2).ping()


def answering_after(delay_seconds: float, reply: bytes = b"stream: OK\0") -> Handler:
    """Reads the whole stream, then takes `delay_seconds` to answer, as clamd does while it scans a big file."""

    async def handler(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        await reader.readuntil(b"\0")
        while size := struct.unpack(">I", await reader.readexactly(4))[0]:
            await reader.readexactly(size)
        await asyncio.sleep(delay_seconds)
        writer.write(reply)
        await writer.drain()
        writer.close()

    return handler


@pytest.mark.req("REQ-OCR-008")
async def test_a_verdict_slower_than_the_inactivity_timeout_is_awaited_up_to_the_total():
    async with fake_clamd(answering_after(0.3)) as port:
        result = await _client(port, 0.1, total_timeout_seconds=3).scan(blocks(b"x"))

    assert result == ScanResult(infected=False, signature=None)


@pytest.mark.req("REQ-OCR-008")
async def test_the_whole_scan_is_bounded_by_the_total_timeout():
    async with fake_clamd(answering_after(1)) as port:
        started = asyncio.get_running_loop().time()

        with pytest.raises(ClamdUnavailableError):
            await _client(port, 5, total_timeout_seconds=0.3).scan(blocks(b"x"))
        elapsed = asyncio.get_running_loop().time() - started  # before the fake server waits for its handler

    assert elapsed < 0.9  # cut by the 0.3 s total, not by the 5 s inactivity timeout nor the 1 s verdict


@pytest.mark.req("REQ-OCR-008")
async def test_a_daemon_that_stops_reading_is_caught_by_the_inactivity_timeout():
    stop = asyncio.Event()

    async def not_reading(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        await stop.wait()  # accepts the connection and never reads: the client's send buffer fills up
        writer.close()

    async def big_file() -> AsyncIterator[bytes]:
        for _ in range(512):
            yield b"x" * 65_536  # 32 MiB, far more than the socket buffers hold

    async with fake_clamd(not_reading) as port:
        started = asyncio.get_running_loop().time()
        with pytest.raises(ClamdUnavailableError):
            await _client(port, 0.3, total_timeout_seconds=30).scan(big_file())
        elapsed = asyncio.get_running_loop().time() - started
        stop.set()

    assert elapsed < 5
