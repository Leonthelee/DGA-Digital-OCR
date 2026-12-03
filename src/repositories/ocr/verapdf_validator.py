"""PDF/A validation with veraPDF, the reference validator (decision 13)."""

from pathlib import Path

from src.core.logging import get_logger
from src.domains.ocr.errors import OcrEngineError
from src.infrastructure.process import run_command

_log = get_logger("verapdf")


class VerapdfValidator:
    """Implements `PdfaValidator`. A validator that cannot run is a processing error, never a pass."""

    def __init__(self, *, command: str, pdfa_level: str, timeout_seconds: float) -> None:
        self._command = command
        self._flavour = pdfa_level
        self._timeout = timeout_seconds

    async def is_valid(self, path: Path) -> bool:
        try:
            result = await run_command(
                [self._command, "--flavour", self._flavour, "--format", "text", str(path)],
                timeout_seconds=self._timeout,
            )
        except (TimeoutError, OSError) as exc:
            raise OcrEngineError() from exc
        verdict = result.stdout.decode(errors="replace").strip().split(" ", 1)[0]
        if verdict not in ("PASS", "FAIL"):
            _log.warning("verapdf_unexpected_answer", exit_code=result.exit_code)
            raise OcrEngineError()
        return verdict == "PASS"
