# OCR box: decisions from the design conversation

Record of what the owner and the agent agreed on 2026-11-26 and 2026-12-02 for the `ocr` design draft. Items marked **proposal** were suggested by the agent and accepted by the owner for the draft ("Sí, ajustar diseño"); they can still change in review. Anything not listed here is an open question in `specs/design/ocr/dependencies.md`.

## 1. Purpose
An intermediate box between the capture of a scanned PDF and its upload to Alfresco: it adds OCR to PDFs that have none. The scans live today in the Microsystem document platform; an API will bring them to the box.

## 2. Flow and responsibilities
Capture, then the box (technical checks and OCR), then human quality control by a Ministro de Fe other than the one who captured, then the FEA, then the upload to Alfresco. The box never signs, approves or uploads. **Proposal.**

## 3. Asynchronous jobs
`POST /ocr/v1/jobs` answers 202 with a `jobId`; `GET /ocr/v1/jobs/{jobId}` gives the state; a separate read gives the PDF. A large scan does not fit the gateway timeout. **Proposal.**

## 4. Checks before OCR
PDF valid and not encrypted, size and page limits configurable, resolution, color mode and orientation as the procedure asks. A failed capture check returns the document to capture with the exact reason. Pages without an image are not judged on resolution or color. **Proposal.**

## 5. OCR
OCRmyPDF with Tesseract in Spanish, output PDF/A, pages that already have text are not recognized again, no image cleaning or deskewing by default because the procedure requires integrity. **Proposal.**

## 6. Integrity
The client sends the SHA-256 of the original; the box checks it on receipt, computes the SHA-256 of the result, and both are recorded as metadata in Alfresco. The result is served with its hash. **Proposal.**

## 7. Security
ClamAV on input and output, fail closed. No outbound network from the container. Non-root container, read-only file system except the work folder. Temporary files deleted at the end of each job, with a time limit as a backup. Size and page limits. Scopes checked by the BFF; internal traffic only. No file name or content in logs. **Proposal.**

## 8. Ownership and retries
A job belongs to the identity that created it; others get 404, as in `documents`. A retried creation with the same `Idempotency-Key` returns the same job. A token without `sub` is refused with 401. **Proposal.**

## 9. Operation
Limited number of jobs running at once, the rest wait; a job that runs too long stops with a timeout. Metrics: pages per second, time per job, failure rate. **Proposal.**

## 10. Standard
The owner works under ISO/IEC 27001 (KRONOS cycle).

## 11. Answers of the owner, 2026-12-02
- The box never changes the page images: no border, brightness, contrast or background correction.
- 1-bit (black and white) scans are rejected; the document goes back to capture.
- The job registry is kept in Postgres.
- The box is its own service, with its own repository and deployment, not a domain of `documents`.

## 12. Answers of the owner, 2026-12-03
- Default limits: 512 MiB per file, 1000 pages, 4 jobs running at once, 30 minutes per job, result kept 24 hours, idempotency key kept 24 hours; to be recalibrated with real scans.
- Output PDF/A-2b, validated with veraPDF.
- Only the largest image of each page is judged for resolution and color; logos and stamps never reject a page.
- Job rows are kept until the Tabla de Retención Documental sets a period.
- Out of scope confirmed: physical preparation, scanner and capture, staff and training, hardware, quality control and FEA, physical referral.
- The original sheet size is checked by the human quality control.
- Compression is a task of the capture software.
- `fineDetail` is set per document by whoever captures it.
- The procedure is cited as written; the DFL 1 year difference is reported to the Unidad de Gestión Documental.
- Scopes, licenses, the calling system and the SNIA editor are follow-ups before production, not blockers of the build.
- The design is approved.
