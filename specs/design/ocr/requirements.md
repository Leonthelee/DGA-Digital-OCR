# Requirements: ocr

Every requirement has a unique ID `REQ-OCR-NNN` and is written so it can be verified by a test. `P` stands for `procedimiento-digitalizacion-documental.pdf`; the Source column writes the file name in full because `check_design.py` looks for it.

## Receiving a job

| ID | Requirement | Operation(s) | Priority | Source |
|---|---|---|---|---|
| REQ-OCR-001 | The system must accept one PDF per request as `multipart/form-data` (part `file`) with its `hashSha256`, the optional `fineDetail` flag and the optional `mode` (`auto`, `normalized` or `oldHandwriting`, default `auto`; see `flows`), and answer `202` with the `jobId`, the state `queued` and a `Location` header pointing at the job. | `createOcrJob` | must | procedimiento-digitalizacion-documental.pdf §8 (OCR row); ocr-design-conversation.md §3 |
| REQ-OCR-002 | When the received bytes do not match `hashSha256`, the system must answer 422 `OCR-422-002` and must not create the job. The comparison ignores the case of the hexadecimal digits. | `createOcrJob` | must | procedimiento-digitalizacion-documental.pdf §6.1 (integrity); ocr-design-conversation.md §6 |
| REQ-OCR-003 | When the file is not a PDF that can be parsed, the system must answer 422 `OCR-422-003`. | `createOcrJob` | must | procedimiento-digitalizacion-documental.pdf §7.2 C; ocr-design-conversation.md §4 |
| REQ-OCR-004 | When the PDF is encrypted or protected by a password, the system must answer 422 `OCR-422-004`. | `createOcrJob` | must | procedimiento-digitalizacion-documental.pdf §6.1; ocr-design-conversation.md §4 |
| REQ-OCR-005 | When the PDF already carries a digital signature, the system must answer 422 `OCR-422-005` and must not process it, because adding the text layer rewrites the file and would invalidate the signature: OCR goes before the FEA. | `createOcrJob` | must | procedimiento-digitalizacion-documental.pdf §7.3, §8 step 3; ocr-design-conversation.md §2 |
| REQ-OCR-006 | When the file is larger than `APP_OCR_MAX_FILE_BYTES`, the system must answer 413 `OCR-413-001` without reading the rest of the body. | `createOcrJob` | must | ocr-design-conversation.md §4 |
| REQ-OCR-007 | When the PDF has more pages than `APP_OCR_MAX_PAGES`, the system must answer 422 `OCR-422-006`. | `createOcrJob` | must | ocr-design-conversation.md §4 |
| REQ-OCR-008 | The system must scan every received file with ClamAV before creating the job. Malware answers 422 `OCR-422-007`; an antivirus that is disabled, unreachable or failing answers 503 `OCR-503-001` with `Retry-After`, and the file is not processed (fail closed). | `createOcrJob` | must | procedimiento-digitalizacion-documental.pdf §6.2.3; ocr-design-conversation.md §7 |
| REQ-OCR-009 | Every request carries an `Idempotency-Key` (a UUID, required by the shared DGA contract). A request with an `Idempotency-Key` already used by the same identity and the same `hashSha256` must answer `202` with the original `jobId` and create nothing. The same key with a different `hashSha256` must answer 409 `OCR-409-001`. A key is remembered for `APP_OCR_IDEMPOTENCY_TTL_SECONDS`. | `createOcrJob` | must | ocr-design-conversation.md §8 |
| REQ-OCR-010 | A missing `file` or `hashSha256`, a `hashSha256` that is not 64 hexadecimal digits, a `fineDetail` that is not a boolean, a `mode` that is not `auto`, `normalized` or `oldHandwriting`, or an `Idempotency-Key` header that is missing or is not a UUID must answer 422 `OCR-422-001` with one entry per invalid field in `errors`. A body that is not `multipart/form-data` answers 415 `OCR-415-001`; a multipart body that cannot be parsed answers 400 `OCR-400-001`. | `createOcrJob` | must | ocr-design-conversation.md §4 |

## Checking the capture specifications

The checks run inside the job, page by page, before OCR. A failed check ends the job in `rejected` with every reason found (not only the first), each with the page numbers it affects, so the scan is captured again once.

| ID | Requirement | Operation(s) | Priority | Source |
|---|---|---|---|---|
| REQ-OCR-011 | The largest image of every page (the one that carries the scan) must have at least the `minDpi` of the `captureCheck` contract of the job's branch (default 300, never lower) on both axes, or its `fineDetailMinDpi` (default 600, never lower) when `fineDetail` is `true`; smaller images (logos, stamps) are not judged. Otherwise the job ends `rejected` with reason `resolutionBelowMinimum` and the pages. The resolution is the image size in pixels divided by the size it is drawn on the page, in inches. | `createOcrJob`, `getOcrJob` | must | procedimiento-digitalizacion-documental.pdf §7.3, §8 (resolution row) |
| REQ-OCR-012 | The largest image of every page must be in one of the `allowedColorModes` of the `captureCheck` contract (8-bit grayscale or 24-bit RGB; default both). Otherwise the job ends `rejected` with reason `unsupportedColorMode` and the pages; 1-bit images are rejected. | `createOcrJob`, `getOcrJob` | must | procedimiento-digitalizacion-documental.pdf §8 (color mode row) |
| REQ-OCR-013 | When the `captureCheck` contract has `requirePortrait` `true` (the default), every page must be portrait (height not smaller than width, after applying its rotation). Otherwise the job ends `rejected` with reason `landscapePage` and the pages. | `createOcrJob`, `getOcrJob` | should | procedimiento-digitalizacion-documental.pdf §8 (orientation row) |
| REQ-OCR-014 | A page with no image (for example, a page made only of text or vector drawings) must not fail the resolution or color checks; it is reported in the job as `pagesWithoutImage`. | `getOcrJob` | must | ocr-design-conversation.md §4 |

## OCR and output

| ID | Requirement | Operation(s) | Priority | Source |
|---|---|---|---|---|
| REQ-OCR-015 | The system must recognize the text of every page in the `language` of the `ocr` node contract (Spanish, `spa`, the only allowed value), including text in blocks and in tables, and place it as an invisible text layer, so that searching the output for a word printed on a page finds that page. | `getOcrJobResult` | must | procedimiento-digitalizacion-documental.pdf §8 (OCR row) |
| REQ-OCR-016 | The system must not change the page images: no cleaning, deskewing, rotation, cropping or lossy recompression. The decoded pixels of every page image of the output must be identical to those of the input. | `getOcrJobResult` | must | procedimiento-digitalizacion-documental.pdf §6.1 (integrity and fidelity principles), §8 (integrity row); ocr-design-conversation.md §5 |
| REQ-OCR-017 | A page that already has a text layer must keep it and must not be recognized again. | `getOcrJobResult` | should | ocr-design-conversation.md §5 |
| REQ-OCR-018 | The output must be PDF/A at the `pdfaLevel` of the `ocr` node contract (default `2b`) and must pass the veraPDF validator for that level. If it does not, the job ends `failed` with reason `pdfaValidationFailed` and no result is offered. | `getOcrJob`, `getOcrJobResult` | must | procedimiento-digitalizacion-documental.pdf §7.2 C, §7.3, §8 (file format row) |
| REQ-OCR-019 | The output must be scanned with ClamAV before it is offered. Malware or an unavailable antivirus ends the job `failed` with reason `outputMalwareDetected` or `antivirusUnavailable`. | `getOcrJob` | must | ocr-design-conversation.md §7 |
| REQ-OCR-020 | A completed job must report the SHA-256 of the input and of the output, the page count, the language, the name and version of the OCR engine, and the completion time in UTC. | `getOcrJob` | must | procedimiento-digitalizacion-documental.pdf §6.1, §7.4 B; ocr-design-conversation.md §6 |

## Reading a job and its result

| ID | Requirement | Operation(s) | Priority | Source |
|---|---|---|---|---|
| REQ-OCR-021 | The system must answer the state of a job (`queued`, `running`, `rejected`, `failed`, `completed`) with its reasons when it is `rejected` or `failed`. | `getOcrJob` | must | procedimiento-digitalizacion-documental.pdf §7.3; ocr-design-conversation.md §4 |
| REQ-OCR-022 | A job belongs to the identity (`sub` of the token) that created it. A job that does not exist, has expired, belongs to someone else, or a `jobId` that is not a valid UUID must answer 404 `OCR-404-001`; all these cases share the answer so it does not reveal that a job exists. | `getOcrJob`, `getOcrJobResult` | must | ocr-design-conversation.md §8 |
| REQ-OCR-023 | The result of a `completed` job must be answered as `application/pdf` with its SHA-256 in the `Repr-Digest` header (RFC 9530). A job in any other state must answer 409 `OCR-409-002`. | `getOcrJobResult` | must | ocr-design-conversation.md §6 |
| REQ-OCR-024 | A request without a readable token, or whose token has no `sub`, must answer 401 `OCR-401-001`. | `createOcrJob`, `getOcrJob`, `getOcrJobResult` | must | ocr-design-conversation.md §8 |

## Operation, retention and audit

| ID | Requirement | Operation(s) | Priority | Source |
|---|---|---|---|---|
| REQ-OCR-025 | At most `APP_OCR_MAX_RUNNING_JOBS` jobs run at the same time in a replica; the rest wait in `queued` in order of arrival. | `createOcrJob`, `getOcrJob` | must | ocr-design-conversation.md §9 |
| REQ-OCR-026 | A job running longer than `APP_OCR_JOB_TIMEOUT_SECONDS` must stop and end `failed` with reason `timeout`. | `getOcrJob` | must | ocr-design-conversation.md §9 |
| REQ-OCR-027 | The input file must be deleted from temporary storage when the job ends in any state. The output file must be deleted `APP_OCR_RESULT_TTL_SECONDS` after the job ends; after that the job answers its state but its result answers 404 `OCR-404-001`. Leftover files are deleted at startup. | `getOcrJob`, `getOcrJobResult` | must | procedimiento-digitalizacion-documental.pdf §6.2.3; ocr-design-conversation.md §7 |
| REQ-OCR-028 | The system must log every state change of a job with the `jobId`, the `sub`, the state, the reasons and the hashes, and must never log the file name, the file content or the recognized text. | all | must | procedimiento-digitalizacion-documental.pdf §6.2.3; ocr-design-conversation.md §7 |
| REQ-OCR-029 | When a job is created, the system must pin to it the active version of the flow `APP_FLOWS_OCR_FLOW_ID` and run its nodes (`flows`, REQ-FLOW-011); with no active version, the creation must answer 503 `OCR-503-003` and create nothing. | `createOcrJob` | must | ocr-design-conversation.md §3; `specs/design/CHANGELOG.md` change 3 |
| REQ-OCR-030 | A job must be reported `completed` only after its extraction record is stored (`extraction`, REQ-EXT-009). | `getOcrJob` | must | ocr-design-conversation.md §6; `specs/design/CHANGELOG.md` change 3 |
