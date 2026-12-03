"""OCR with the OCRmyPDF program: text layer in Spanish, PDF/A without Ghostscript, images untouched."""

from pathlib import Path

from src.core.logging import get_logger
from src.domains.ocr.errors import OcrEngineError, PdfaConversionError
from src.infrastructure.process import run_command

_log = get_logger("ocrmypdf")
PDFA_CONVERSION_FAILED = 10  # OCRmyPDF's exit code when the PDF/A it produced does not pass its validator
VERSION_TIMEOUT_SECONDS = 30


class OcrmypdfEngine:
    """Implements `OcrEngine`. The caller's deadline stops the program (it is killed when the task is cancelled)."""

    def __init__(self, *, command: str, language: str, pdfa_level: str, threads: int) -> None:
        self._command = command
        self._language = language
        self._pdfa_part = pdfa_level[0]
        self._threads = threads
        self._label: str | None = None

    def arguments(self, source: Path, target: Path) -> list[str]:
        return [
            self._command,
            "--output-type",
            f"pdfa-{self._pdfa_part}",
            "--pdfa-backend",
            "internal",  # Ghostscript's PDF/A conversion may re-encode images (REQ-OCR-016)
            "--optimize",
            "0",  # no image optimization at all
            "--skip-text",  # a page that already has text keeps it (REQ-OCR-017)
            "--language",
            self._language,
            "--jobs",
            str(self._threads),
            "--quiet",
            str(source),
            str(target),
        ]

    async def run(self, source: Path, target: Path) -> str:
        result = await run_command(self.arguments(source, target))
        if result.exit_code == PDFA_CONVERSION_FAILED:
            raise PdfaConversionError()
        if result.exit_code != 0:
            _log.warning("ocr_engine_failed", exit_code=result.exit_code)  # never the output: it may quote text
            raise OcrEngineError()
        return await self.label()

    async def label(self) -> str:
        """`ocrmypdf X / tesseract Y`, read once from the programs themselves (REQ-OCR-020)."""
        if self._label is None:
            ocr = await run_command([self._command, "--version"], timeout_seconds=VERSION_TIMEOUT_SECONDS)
            tesseract = await run_command(["tesseract", "--version"], timeout_seconds=VERSION_TIMEOUT_SECONDS)
            tesseract_version = (tesseract.stdout or tesseract.stderr).decode(errors="replace").split("\n")[0]
            self._label = f"ocrmypdf {ocr.stdout.decode(errors='replace').strip()} / {tesseract_version.strip()}"
        return self._label
