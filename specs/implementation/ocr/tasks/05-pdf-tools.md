# Task 5: work files, PDF tools and antivirus

**Depends on:** 2. **Requirements:** REQ-OCR-002 to REQ-OCR-005, REQ-OCR-007, REQ-OCR-008, REQ-OCR-011 to REQ-OCR-018, REQ-OCR-027.

## Files under `src/repositories/ocr/`
- `disk_work_files.py` — `DiskWorkFiles`: `store_input(job_id, stream, max_bytes) -> (sha256, size)` (streams to `{work}/{job_id}/input.pdf`, aborts past the limit), `input_path`, `output_path`, `delete_input`, `delete_job`, `clear_all`, `check_writable`.
- `pikepdf_inspector.py` — `PikepdfInspector`:
  - `inspect_received(path) -> ReceivedPdf`; not a PDF or 0 pages raise `InvalidPdfError`; password → encrypted; a filled `/Sig` field (walk `/AcroForm` `/Fields` and `/Kids`) or `/Perms` → signed.
  - `inspect_pages(path) -> tuple[PageFacts, ...]` from `ocrmypdf.pdfinfo.PdfInfo` (dpi, bits per component, components, drawn area; width and height swapped for `/Rotate` 90 or 270).
  - `image_fingerprints(path) -> tuple[Counter[str], ...]`: per page, SHA-256 of the raw bytes of every image stream it draws, including inside form XObjects.
  - CPU work runs in a worker thread (`anyio.to_thread.run_sync`).
- `ocrmypdf_engine.py` — `OcrmypdfEngine.run(input, output, deadline)`: subprocess `ocrmypdf --output-type pdfa-N --pdfa-backend internal --optimize 0 --skip-text -l spa --jobs N input output` (N from `APP_OCR_PDFA_LEVEL`); exit code 10 raises `PdfaConversionError`, any other non-zero code raises `OcrEngineError`; returns the engine label `ocrmypdf X / tesseract Y` (versions read once).
- `verapdf_validator.py` — `VerapdfValidator.is_valid(path, level) -> bool`: subprocess `verapdf --flavour 2b --format text path`; `PASS` → true.
- `clamav_scanner.py` — `ClamavScanner.scan(path)`: streams the file to `ClamdClient`; malware → `MalwareFoundError`; disabled or failing → `ScannerUnavailableError`.
- `src/infrastructure/process.py`: `run_command(args, deadline) -> (code, stdout, stderr)` with process-group kill on timeout (`CommandTimeoutError`).

## Tests
- `tests/integration/repositories/ocr/test_disk_work_files.py` (host).
- `tests/integration/repositories/ocr/test_pdf_tools.py`: generated PDFs (300 dpi gray, 200 dpi, 600 dpi, 1-bit, RGB, landscape, text-only page, table page, already text, encrypted, signed, corrupt, 0 pages, logo plus scan). Marked `ocr_tools`: they need `ocrmypdf`, `tesseract` and `verapdf`, so they run inside the test image (task 8); on a host without them they are reported as not run, never as passed. Cover: inspector facts (REQ-OCR-003 to 005, 011 to 014), OCR finds a word and table text (REQ-OCR-015), images unchanged (REQ-OCR-016), skip-text keeps the page (REQ-OCR-017), PDF/A-2b passes veraPDF (REQ-OCR-018).
- `tests/integration/repositories/ocr/test_clamav_scanner.py` against the compose ClamAV (REQ-OCR-008).
- Fixture builders in `tests/fixtures/ocr/pdfs.py` (Pillow plus pikepdf, never a real DGA document).

## Acceptance
`uv run pytest tests/integration/repositories/ocr -m integration -q` on the host, and the `ocr_tools` tests inside the test image (task 8).
