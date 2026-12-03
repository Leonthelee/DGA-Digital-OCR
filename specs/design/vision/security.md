# Security: vision

| Operation | Scope | Scope rule |
|---|---|---|
| `getVisionAnnotations` | `vision.annotations:read` | The BFF validates the scope. Only the owner of the OCR job sees its annotations; any other identity gets 404 `VIS-404-001`, never 403 (REQ-VIS-011). |

## Who validates what
As in `ocr`: KrakenD validates the token, the BFF validates the scope and answers 403, and this service reads `sub` and never emits 403. Nothing is exposed with real documents until the BFF question of `ocr` is closed.

## Personal data
- Page renders show what the document shows: names, RUT, addresses, signatures. They are never logged, stored or returned (REQ-VIS-013).
- Annotations hold classes, boxes and confidences; they reveal that a page has a signature or a stamp, not what it says.
- **The labeled dataset holds images of official documents.** It stays on the owner's machine, on an encrypted disk (BitLocker, decision 13 of `dependencies.md`), outside this repository and outside any container image; only its manifest (hashes) may be committed. Its retention is a follow-up (`dependencies.md`).
- No outbound network during labeling, training or inference (REQ-VIS-017).

## Proposed mapping to ISO/IEC 27001:2022 Annex A
A proposal for the information security officer to review; not a certification.

| Control | How this design addresses it | Requirement |
|---|---|---|
| A.8.3 Information access restriction | Annotations visible only to the owner of the job. | REQ-VIS-011 |
| A.8.11 Data masking | No crops or renders in logs, storage or responses. | REQ-VIS-013 |
| A.8.12 Data leakage prevention | Local-only labeling, training and inference; dataset outside the repository. | REQ-VIS-017 |
| A.8.9 Configuration management | Weights identified and verified by SHA-256. | REQ-VIS-005 |
| A.8.29 Security testing in development and acceptance | Golden set, determinism and evaluation thresholds before weights are approved. | REQ-VIS-008, REQ-VIS-016 |
| A.5.33 Protection of records | The PDF is never changed by this node. | REQ-VIS-002 |

## Accepted risks and limits
- A detector misses regions and invents others; its output is a hint for a person, never evidence. The page image is the record.
- A model trained on few files from some decades may do worse on others; the evaluation report and the decade of each page make that visible.
