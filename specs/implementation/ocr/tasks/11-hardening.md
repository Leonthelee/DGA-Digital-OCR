# Task 11: small hardening of v0.1.0

**Depends on:** 8 (independent of 9 and 10; it may run any time after 8). **Requirements:** REQ-OCR-008 (antivirus connection handling), REQ-OCR-016 (image fingerprint completeness). Operations: none.

Two small defects found in review. Nothing here changes the contract or the design.

## Files
- `src/infrastructure/datasources/clamd.py`: in both places that call `writer.close()` (the scan and the ping), follow it with `with contextlib.suppress(OSError): await writer.wait_closed()` (import `contextlib`), so the transport is really closed before the connection object goes away and a peer reset on closing is not an error. No behavior change on the verdict.
- `src/repositories/ocr/pikepdf_inspector.py`, `_image_hashes`: besides the raw bytes of each image XObject, hash the raw bytes of its soft mask and stencil mask when present (`xobject.get("/SMask")` and `xobject.get("/Mask")` that are streams; a `/Mask` that is an array of color-key ranges is not a stream and is skipped), so an output whose mask was changed does not pass as "images unchanged" (REQ-OCR-016). Keep the existing multiset semantics (`Counter` of SHA-256 per page, recursion into form XObjects with the `seen` guard); mask streams count as extra entries of the same counter. A mask stream shared by two images counts once per use.

## Tests
| Test | Setup → expectation | REQ |
|---|---|---|
| `tests/unit/infrastructure/test_clamd_client.py` (extend) | a fake `asyncio` stream pair: after a scan and after a ping `wait_closed` was awaited; `wait_closed` raising `ConnectionResetError` does not change the verdict or raise | REQ-OCR-008 |
| `tests/integration/repositories/ocr/test_pdf_tools.py` (marker `ocr_tools`, test image) | a PDF whose image has an `/SMask`: the fingerprint has one more entry than the same image without mask; changing one byte of the mask changes the fingerprint; the same PDF after OCR (the `internal` backend keeps masks) has an equal fingerprint | REQ-OCR-016 |
| `tests/unit/repositories/ocr/test_image_hashes.py` (pikepdf only, no OCR programs) | an in-memory PDF built with pikepdf: image with `/SMask`, with a stencil `/Mask` stream, with a color-key `/Mask` array (skipped), inside a form XObject, shared mask counted per use | REQ-OCR-016 |

## Acceptance
`uv run pytest tests/unit/infrastructure/test_clamd_client.py tests/unit/repositories/ocr -q && uv run mypy src && uv run lint-imports`, and the `ocr_tools` tests in the test image (`docker build --target test -t ocr-test . && docker run --rm ocr-test pytest -m ocr_tools -q`).
