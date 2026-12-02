# Dependencies and open questions: ocr

## Other domains
This domain calls no other domain of the canonical API. The caller, not this service, takes the result to the repository with `documents` (`createUpload`, then `createMove` into the CCD folder) once the quality control and the FEA are done.

External systems and programs:
- **ClamAV** (`clamd`, INSTREAM over TCP): scans the input and the output. Fails closed.
- **OCR engine**: OCRmyPDF with Tesseract and the Spanish language data, run as a program inside the container. Proposed in the interview; see open question 10 for licenses.
- **PDF/A validator**: run inside the container after OCR (veraPDF proposed). See open question 8.
- **KrakenD** and **BFF**: as in `security.md`.
- **Source of the scans**: today the scanned PDFs are in the document platform of Microsystem (mopdga). How they reach this service is open (open question 13).

## Decisions
Proposals made in the design conversation (`interview`, 2026-11-26 and 2026-12-02). They hold for this draft and can be changed in review.

1. The service is asynchronous: `POST /jobs` answers 202 and the caller polls `GET /jobs/{jobId}`. OCR of a long scan does not fit the gateway timeout.
2. The service adds a text layer and never changes the images (REQ-OCR-016).
3. A capture check that fails ends the job `rejected`, with all reasons and pages, instead of an HTTP error.
4. A PDF with a digital signature is rejected: OCR goes before the FEA (REQ-OCR-005).
5. Input and output are scanned by ClamAV; the scan fails closed.
6. Hashes of input and output are both kept and returned (REQ-OCR-020).
7. The service never signs, approves or uploads to the repository.
8. **Owner, 2026-12-02:** the service never changes the page images, not even the corrections the procedure allows (§8, image optimization row). Integrity and fidelity (§6.1) win (REQ-OCR-016).
9. **Owner, 2026-12-02:** 1-bit scans are rejected with `unsupportedColorMode` (REQ-OCR-012).
10. **Owner, 2026-12-02:** the job registry is Postgres (`data-sources.md`).
11. **Owner, 2026-12-02:** the service has its own repository and deployment. The draft was first written in `documents` (branch `spec/ocr`) and moved to this repository on 2026-12-02.

## Open questions
1. **Blocking before production.** Who checks the scopes `ocr.jobs:write` and `ocr.jobs:read`: there is no BFF in front of the services today (same question as `documents`).
2. Resolved by decision 8.
3. Resolved by decision 9.
4. **Small images on a page.** Can a logo or stamp below the minimum resolution fail a page, or only the image that carries the scanned page?
5. Resolved by decision 10.
6. **Retention of job rows.** How long are rows of the registry kept, and does the Tabla de Retención Documental (§6.2.3) apply to them?
7. **Default limits.** Values for `APP_OCR_MAX_FILE_BYTES`, `APP_OCR_MAX_PAGES`, `APP_OCR_MAX_RUNNING_JOBS`, `APP_OCR_JOB_TIMEOUT_SECONDS`, `APP_OCR_RESULT_TTL_SECONDS` and `APP_OCR_IDEMPOTENCY_TTL_SECONDS`. They need a measurement with real scans (pages per document, size, OCR time per page).
8. **PDF/A level and validator.** Which level does the repository expect (PDF/A-1b, 2b or 3b) and is veraPDF acceptable as validator?
9. Resolved by decision 11.
10. **Licenses.** The license of OCRmyPDF must be checked for the exact version used (the interview assumed GPL-3.0; recent releases are published under MPL-2.0), Tesseract is Apache-2.0 and Ghostscript, which OCRmyPDF uses for PDF/A, is AGPL-3.0. Confirm with the team that running them unmodified as programs inside the container is acceptable.
11. **Compression.** The procedure asks lossless compression, only when the visual content passes 20% (§8, compression row). This service does not recompress (REQ-OCR-016). Is compression a task of the capture software?
12. **Who sets `fineDetail`.** The procedure asks 600 dpi for documents with fine details (§8). Who decides it for each document: the person who captures, the system that sends the job, or a rule by document type?
13. **Source of the scans and caller.** Which system calls this service with the PDFs of the Microsystem platform (mopdga), and with which identity? Does that system also upload the result with `documents`?
14. **SNIA PDF editor.** The owner pointed at the PDF editor of SNIA (snia.mop.gob.cl), which can add OCR but needs a personal login. Does it have an API a service can use? If it does, compare it with this design before building.
15. **Out of scope.** Confirm that the physical preparation (§7.1), the choice of scanner and the capture itself (§7.2 A and B), the staff and training (§6.2.1), the hardware (§6.2.2), the quality control and FEA (§7.3) and the physical referral (§8 step 5) stay out of this service.
16. **Page size.** The procedure asks to keep the original size of the sheet (§8, sheet size row). The service cannot know the paper size. Is it left to the human quality control?
17. **Legal reference in the input.** The procedure cites "Decreto con Fuerza de Ley 1 de 2021" in §4 and §6.1 and "decreto con fuerza de ley N° 1, de 2020" in its footnote 1. Which one should the spec cite?
