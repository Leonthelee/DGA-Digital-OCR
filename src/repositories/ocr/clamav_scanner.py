"""Antivirus scan of a work file with ClamAV. It fails closed: no scan, no file."""

from collections.abc import AsyncIterator, Callable
from pathlib import Path

from src.core.logging import get_logger
from src.domains.ocr.errors import MalwareFoundError, ScannerUnavailableError
from src.infrastructure.datasources.clamd import ClamdClient, ClamdUnavailableError

_log = get_logger("clamav_scanner")


class ClamavScanner:
    """Implements `VirusScanner`. A `None` client means ClamAV is disabled or not configured: unavailable."""

    def __init__(self, client: ClamdClient | None, blocks: Callable[[Path], AsyncIterator[bytes]]) -> None:
        self._client = client
        self._blocks = blocks

    async def scan(self, path: Path) -> None:
        if self._client is None:
            raise ScannerUnavailableError()
        try:
            result = await self._client.scan(self._blocks(path))
        except (ClamdUnavailableError, OSError) as exc:
            raise ScannerUnavailableError() from exc
        if result.infected:
            _log.warning("malware_detected", signature=result.signature)
            raise MalwareFoundError()
