# Task 2: domain model, errors, ports and capture rules

**Depends on:** 1. **Requirements:** REQ-OCR-011, REQ-OCR-012, REQ-OCR-013, REQ-OCR-014.

## Files
- `src/domains/ocr/models.py` (frozen dataclasses, `StrEnum`):
  - `JobState`: `queued`, `running`, `rejected`, `failed`, `completed`.
  - `ReasonCode`: the values of `model.md` (`resolutionBelowMinimum`, ... `processingError`); `final_state` per code.
  - `Reason(code, pages: tuple[int, ...])`.
  - `OcrJob`: every attribute of `model.md` plus `has_result: bool`.
  - `ImageFacts(dpi_x, dpi_y, components, bits_per_component, drawn_area)`; `PageFacts(number, width, height, images: tuple[ImageFacts, ...])` (width and height as displayed, after rotation); `ReceivedPdf(page_count, is_encrypted, is_signed)`.
  - `CaptureVerdict(reasons, pages_without_image)`; `OcrLimits`; `NewJobRequest(owner, file: AsyncIterator[bytes], declared_hash, fine_detail, idempotency_key)`.
- `src/domains/ocr/errors.py`: `ERROR_PREFIX = "OCR"` and one class per code of `specs/design/ocr/errors.md` (except the generic `000`/`500-001`, which the shared handlers emit).
- `src/domains/ocr/ports.py`: `JobRepository`, `WorkFiles`, `PdfInspector`, `OcrEngine`, `PdfaValidator`, `VirusScanner` (protocols; see task 3 for their use).
- `src/domains/ocr/rules.py`: `judge_capture(pages, fine_detail) -> CaptureVerdict`:
  - the main image of a page is the one with the largest `drawn_area` (decision 14); a page with no image goes to `pages_without_image` (REQ-OCR-014);
  - `resolutionBelowMinimum` when `min(dpi_x, dpi_y)` of the main image is below 300, or 600 with `fine_detail` (REQ-OCR-011); compare with a 1 % tolerance, because dpi computed from a page size in points is rarely an exact integer;
  - `unsupportedColorMode` unless `bits_per_component == 8` and `components in (1, 3)` (REQ-OCR-012; 1-bit is rejected);
  - `landscapePage` when `width > height` (REQ-OCR-013);
  - every reason lists all its pages in ascending order; reasons in the order of `ReasonCode`.

## Tests
`tests/unit/domains/ocr/test_rules.py`: each rule at, below and above its limit; fine detail; logo smaller than the scan does not decide; page without image; several reasons at once. Markers REQ-OCR-011 to REQ-OCR-014.
`tests/unit/domains/ocr/test_errors.py`: every error class has its code and status.

## Acceptance
`uv run pytest tests/unit/domains/ocr -q && uv run lint-imports`
