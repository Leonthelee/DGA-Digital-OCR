# Security: ocr

| Operation | Scope | Scope rule |
|---|---|---|
| `createOcrJob` | `ocr.jobs:write` | The BFF validates the scope. The service decodes the claims and reads `sub`; the job belongs to that identity. |
| `getOcrJob` | `ocr.jobs:read` | The BFF validates the scope. Only the owner sees the job; any other identity gets 404 `OCR-404-001`, never 403, so the response does not confirm the job exists (REQ-OCR-022). |
| `getOcrJobResult` | `ocr.jobs:read` | Same rule as `getOcrJob`. |

Scope actions follow the shared vocabulary of `specs/design/documents/security.md`: creating a job is `write` (it has no legal effect of its own); reading it is `read`.

## Who validates what
The request travels client, then gateway (KrakenD), then BFF, then this service.

| Who | What it does |
|---|---|
| KrakenD | Validates that the token is valid: signature, issuer, audience and expiry. |
| BFF | Validates `ocr.jobs:write` and `ocr.jobs:read`, and answers 403 when the scope is missing. |
| This service | Reads `sub` to bind each job to its owner. It does not verify the signature, does not check scopes and never emits 403. It answers 401 `OCR-401-001` when the token is unreadable or has no `sub` (REQ-OCR-024). |

The `documents` domain has the same open question: today there is no BFF in front of the service. Until it is decided who checks the scopes, the service must not be exposed with real documents (`dependencies.md`, follow-up blocking before production).

## Personal data
Unlike `documents`, this service **reads the content** of the files: the communications received by the Oficinas de Partes carry personal data (names, RUT, addresses) and the OCR turns it into text. Therefore:
1. The recognized text, the file name and the file content are never logged, never returned outside the PDF itself, and never stored outside the temporary files of the job (REQ-OCR-028).
2. The input is deleted when the job ends, and the output after `APP_OCR_RESULT_TTL_SECONDS` (REQ-OCR-027). The job registry keeps only hashes, states, reasons and page numbers.
3. The container has no outbound network access except to ClamAV and the job registry: no OCR engine, model or validator is called over the internet.
4. The temporary folder is a volume with a size limit, mounted only in the pods of this service, and emptied at startup.

## Proposed mapping to ISO/IEC 27001:2022 Annex A
The owner works under ISO/IEC 27001 (`interview`). The procedure cites the MOP information security policy (2021) and Decreto 83 of 2005 on security and confidentiality of electronic documents (procedimiento-digitalizacion-documental.pdf §4). This table is a proposal for the information security officer to review; it is not a certification.

| Control | How this design addresses it | Requirement |
|---|---|---|
| A.5.33 Protection of records | Output is PDF/A with input and output hashes for the repository metadata. | REQ-OCR-018, REQ-OCR-020 |
| A.8.3 Information access restriction | A job is visible only to its owner; others get 404. | REQ-OCR-022 |
| A.8.7 Protection against malware | Input and output scanned by ClamAV, fail closed. | REQ-OCR-008, REQ-OCR-019 |
| A.8.10 Information deletion | Input deleted at the end of the job, output after a fixed time, leftovers at startup. | REQ-OCR-027 |
| A.8.11 Data masking | No personal data in logs: no file names, content or recognized text. | REQ-OCR-028 |
| A.8.12 Data leakage prevention | No outbound network; temporary volume private to the service. | this file, Personal data 3 and 4 |
| A.8.15 Logging | Every state change logged with `jobId`, `sub`, hashes and reasons. | REQ-OCR-028 |
| A.8.24 Use of cryptography | SHA-256 integrity of input and output. | REQ-OCR-002, REQ-OCR-020 |

## Accepted risks and limits
- The service checks what can be measured. It cannot know the size or appearance of the paper original, nor whether a page is missing or smudged: that is the human quality control (procedimiento-digitalizacion-documental.pdf §7.3).
- OCR text is not proof of content; the page image is. Any use of the recognized text for indexing is a separate process (§8).
