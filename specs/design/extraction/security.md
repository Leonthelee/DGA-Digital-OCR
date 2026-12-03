# Security: extraction

| Operation | Scope | Scope rule |
|---|---|---|
| `getExtraction` | `extraction.documents:read` | The BFF validates the scope. Unlike `ocr`, the record is not restricted to the owner of the job: the people who validate need to read it, so access is by role (the scope), and every read is logged (REQ-EXT-011). |
| `createExtractionValidation` | `extraction.documents:validate` | The BFF validates the scope. The service refuses a validation by the owner of the job (REQ-EXT-013), so the identity that sent the document never validates it. |

## Who validates what
As in `ocr`: KrakenD validates the token, the BFF validates the scopes and answers 403, and this service reads `sub` and never emits 403. Nothing is exposed with real documents until the BFF question of `ocr` is closed.

## Personal data
**This domain stores the text of the documents**, which `ocr` deliberately never does: names, RUT, addresses and whatever the communications say, both recognized by OCR and read from handwriting, plus the parties proposed by the AI. Therefore:
1. MongoDB requires authentication, encrypts data at rest, and is reachable only by this service.
2. No text of a record goes to logs, metrics or error answers (REQ-EXT-017); reads are logged with who and when (REQ-EXT-011).
3. The language model and the HTR model run locally with no outbound network (REQ-EXT-018).
4. Records are kept until the Tabla de Retención Documental sets a period for them (`dependencies.md`).
5. The `read` scope is granted only to the roles that validate or use the records; deciding which roles is a follow-up.

## Proposed mapping to ISO/IEC 27001:2022 Annex A
A proposal for the information security officer to review; not a certification.

| Control | How this design addresses it | Requirement |
|---|---|---|
| A.5.3 Segregation of duties | The identity that sent the document cannot validate its record. | REQ-EXT-013 |
| A.5.33 Protection of records | Machine output immutable and hashed; corrections recorded apart with their own hash. | REQ-EXT-012 |
| A.5.34 Privacy and protection of PII | Stored text protected by role, encryption at rest and logged reads. | REQ-EXT-011 |
| A.8.11 Data masking | No text in logs, metrics or errors. | REQ-EXT-017 |
| A.8.12 Data leakage prevention | Local models, no outbound network. | REQ-EXT-018 |
| A.8.15 Logging | Reads and validations logged. | REQ-EXT-011, REQ-EXT-012 |

## Accepted risks and limits
- HTR and AI output can be wrong; it is a proposal until a person validates it, and the page image remains the record.
- The evidence check (REQ-EXT-006) stops invented values that have no support in the text; it cannot stop a wrong reading of a value that is in the text.
