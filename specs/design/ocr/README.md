# Design spec: ocr

Entry point. People write and review these files; the agent only reads them. Split by topic so each file stays short and reviewable.

## Purpose
Add a searchable text layer (OCR) to a scanned PDF **without changing its images**, after checking that the scan meets the technical specifications of the DGA digitization procedure (resolution, color mode, orientation), and hand back a PDF/A. It is the "intermediate box" between the capture of a paper document and the human quality control that ends with the advanced electronic signature (FEA) of the Ministro de Fe.

The procedure (`specs/inputs/procedimiento-digitalizacion-documental.pdf` §8) requires OCR on every digitized document so its content can be searched, and requires that the digital copy stays faithful to the paper original (§6.1). This service automates the OCR and the measurable checks; it decides nothing that the procedure gives to a person.

## Scope
In scope: receiving one PDF per job, checking its integrity (SHA-256), scanning it with ClamAV, checking the measurable capture specifications page by page, applying OCR in Spanish as an invisible text layer, producing a PDF/A, scanning the result, and handing it back with the hashes of input and output. Jobs are asynchronous.

Out of scope (decided in the procedure): the quality control of fidelity against the paper original (§7.3, a person different from the one who captured), the FEA that turns the digital copy into a faithful copy (§7.3, §8 step 3), the upload to the institutional repository according to the CCD (§7.4, done with the `documents` domain), and the indexing of records by fields (§8, "OCR is a process independent of the indexing"). The physical preparation and the scanning itself (§7.1, §7.2) are proposed out of scope; see `dependencies.md`.

## Key decisions
- **Its own service.** The box has its own repository and deployment, so its heavy programs (OCR engine, Ghostscript, PDF/A validator) and its CPU use do not share the image of `documents`. This repository is that one; the draft was first written in `documents` (branch `spec/ocr`) and moved here unchanged on 2026-12-02.
- **The images are never altered.** The service adds a text layer and nothing else: no cleaning, deskewing, rotation or lossy recompression. The procedure allows border, brightness and contrast correction (§8), but it also requires integrity and fidelity (§6.1); the owner chose integrity.
- **1-bit scans are rejected,** as the procedure asks 8-bit gray for text.
- **The service never signs, approves or stores in the repository.** Its output goes to human quality control. A PDF that already carries a digital signature is rejected, because rewriting it would break the signature: OCR must happen before the FEA.
- **A scan that fails a check is rejected with its reasons and page numbers,** so the Oficina de Partes captures it again (§7.3 "se realizará una nueva captura").
- **Two hashes per job:** the input hash, checked against the one the caller sends, and the output hash. Both are returned so the repository can record them as metadata.

## Glossary
- **Job:** one OCR request for one PDF, identified by `jobId`. Its states are `queued`, `running`, `rejected`, `failed` and `completed`.
- **Rejected job:** the PDF is valid but does not meet a capture specification of the procedure. The reasons say what to capture again.
- **Failed job:** the service could not finish (timeout, PDF/A validation, antivirus unavailable). Nothing is wrong with the scan as far as the service knows.
- **Text layer:** invisible text placed over each page image so the PDF can be searched and copied. It does not change what the page shows.
- **PDF/A:** archival PDF format (ISO 19005) required by the procedure (§7.2 C, §7.3, §8).
- **Fine detail:** a document with fine details or graphics, for which the procedure asks 600 dpi instead of 300 (§8). The caller declares it.
- **FEA:** Firma Electrónica Avanzada. Applied by the Ministro de Fe after quality control; it gives the copy the value of a faithful copy (§7.3).
- **Ministro de Fe:** the official qualified to certify the digitization (§6.2.1, §6.3).
- **CCD:** Cuadro de Clasificación Documental, the folder structure of the repository (§6.2.2, §7.4).
- **ClamAV:** the antivirus daemon (`clamd`). The scan fails closed: with no antivirus, nothing is processed.

## Sources
Input files this spec was built from:
- `specs/inputs/procedimiento-digitalizacion-documental.pdf`: the DGA digitization procedure (Unidad de Gestión Documental, DIRH, signed 2025-06-05). It gives the purpose, the capture specifications (§8 table), the stages (§7) and the legal frame (§4).

- `specs/inputs/ocr-design-conversation.md`: what the owner and the agent agreed in the design conversation (2026-11-26 and 2026-12-02): flow, asynchronous jobs, checks, integrity, security and operation. Most items are proposals accepted for the draft.

## Files
| File | Content |
|---|---|
| `requirements.md` | `REQ-OCR-NNN` requirements |
| `model.md` | Job, states, rejection reasons, invariants |
| `security.md` | Scopes, who validates what, personal data, proposed ISO/IEC 27001 control mapping |
| `data-sources.md` | Job registry and temporary files |
| `errors.md` | Error catalog (RFC 9457) |
| `dependencies.md` | External systems, decisions and open questions |
| `local-environment.md` | The `docker compose` stack to run and test the app locally |
| `coverage.md` | Where every section of the procedure went |
| `openapi.yaml` | HTTP contract (OpenAPI 3.1) |

## Status
approved (owner, 2026-12-03)
