# Dependencies and open questions: ocr

## Other domains
This domain calls no other domain of the canonical API. The caller, not this service, takes the result to the repository with `documents` (`createUpload`, then `createMove` into the CCD folder) once the quality control and the FEA are done.

External systems and programs:
- **ClamAV** (`clamd`, INSTREAM over TCP): scans the input and the output. Fails closed.
- **OCR engine**: OCRmyPDF with Tesseract and the Spanish language data, run as a program inside the container. Licenses are a follow-up (below).
- **PDF/A validator**: veraPDF, run inside the container after OCR (decision 13).
- **KrakenD** and **BFF**: as in `security.md`.
- **Source of the scans**: today the scanned PDFs are in the document platform of Microsystem (mopdga). Which system calls this service is a follow-up (below).

## Decisions
Decisions 1 to 7 were proposed in the design conversation and accepted by the owner; 8 to 21 are answers of the owner.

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
12. **Owner, 2026-12-03:** default limits, all configurable and to be recalibrated with real scans:

| Setting | Default |
|---|---|
| `APP_OCR_MAX_FILE_BYTES` | 536870912 (512 MiB) |
| `APP_OCR_MAX_PAGES` | 1000 |
| `APP_OCR_MAX_RUNNING_JOBS` | 4 |
| `APP_OCR_JOB_TIMEOUT_SECONDS` | 1800 (30 minutes) |
| `APP_OCR_RESULT_TTL_SECONDS` | 86400 (24 hours) |
| `APP_OCR_IDEMPOTENCY_TTL_SECONDS` | 86400 (24 hours) |

13. **Owner, 2026-12-03:** the output is PDF/A-2b (the `pdfaLevel` of the `ocr` node contract, `2b`; until change 3 it was `APP_OCR_PDFA_LEVEL`), validated with veraPDF (REQ-OCR-018).
14. **Owner, 2026-12-03:** the resolution and color checks judge only the largest image of each page, which carries the scan; smaller images (logos, stamps) never reject a page (REQ-OCR-011, REQ-OCR-012).
15. **Owner, 2026-12-03:** rows of the job registry are not deleted until the Tabla de Retención Documental sets a period for them (`data-sources.md`).
16. **Owner, 2026-12-03:** the physical preparation (§7.1), the choice of scanner and the capture (§7.2 A and B), the staff and training (§6.2.1), the hardware (§6.2.2), the daily operation (§6.3), the quality control and FEA (§7.3) and the physical referral (§8 step 5) are out of scope.
17. **Owner, 2026-12-03:** the original sheet size (§8) is checked by the human quality control, not by this service.
18. **Owner, 2026-12-03:** compression (§8) is a task of the capture software; this service keeps the images as they are.
19. **Owner, 2026-12-03:** `fineDetail` is set per document by whoever captures it, and the calling system sends it.
20. **Owner, 2026-12-03:** the spec cites the procedure as written. The difference between "DFL 1 de 2021" (§4, §6.1) and "de 2020" (footnote 1) is reported to the Unidad de Gestión Documental (follow-up below).
21. **Owner, 2026-12-03:** the four items below that need other teams are follow-ups before production, not blockers of the build. The service is built and tested locally, and no real document is processed until they are closed.
22. **Owner, 2026-12-03:** the OCR job runs as a flow of `flows`, with an optional `mode`; its capture thresholds, language and PDF/A level come from the node contracts with the same defaults, and a completed job stores its extraction (`specs/design/CHANGELOG.md`, change 3).

## Follow-ups outside the design
| Follow-up | Owner | When | Related |
|---|---|---|---|
| **Blocking before production.** Decide who checks the scopes `ocr.jobs:write` and `ocr.jobs:read`: there is no BFF in front of the services today (same question as `documents`). | Owner and KrakenD team | Before exposing real documents | `security.md` |
| Confirm the licenses for the exact versions in the image: OCRmyPDF (recent releases MPL-2.0), Tesseract (Apache-2.0), Ghostscript (AGPL-3.0, used by OCRmyPDF for PDF/A) and veraPDF, run unmodified as programs inside the container. | Owner and legal | Before production | Decision 13 |
| Define which system calls this service with the PDFs of the Microsystem platform (mopdga), with which identity, and whether it also uploads the result with `documents`. | Owner | Before production | `README.md` |
| Ask whether the PDF editor of SNIA (snia.mop.gob.cl) has an API a service can use, and compare it with this service if it does. | Owner | Before production | `README.md` |
| Report to the Unidad de Gestión Documental that the procedure cites DFL 1 of 2021 and of 2020. | Owner | When convenient | Decision 20 |
| Set the retention of job rows when the Tabla de Retención Documental covers them. | Owner and Unidad de Gestión Documental | When the TRD is updated | Decision 15 |
| Recalibrate the limits of decision 12 by measuring real scans (pages per document, size, OCR time per page). | Owner | Before production | Decision 12 |
| Confirm the license of Ultralytics YOLO (AGPL-3.0), used by the `visionLayout` node, together with Ghostscript: commercial license or an Apache-licensed detector. | Owner and legal | Before production | `specs/design/vision/dependencies.md` |
| An HTR node to transcribe old handwriting, and a node with a local Mistral model for text analysis, both advisory. | Owner | After the first vision model | `specs/design/vision/dependencies.md` |
| Retention and custody of the labeled dataset of page images, which holds official documents. | Owner and Unidad de Gestión Documental | Before labeling real files | `specs/design/vision/security.md` |

## Open questions
None.
