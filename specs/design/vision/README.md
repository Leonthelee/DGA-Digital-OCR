# Design spec: vision

Entry point. People write and review these files; the agent only reads them. Split by topic so each file stays short and reviewable.

## Purpose
Detect, on every page of a scan, the regions a person must look at in very old DGA documents (from 1925 on): old handwriting, typewritten text, stamps, seals, signatures, tables, plans and damage, so the human quality control knows where the OCR text is not reliable and which pages need attention (flows-design-conversation.md §1, §2).

The detector is a YOLO model trained locally on labeled DGA pages and run as the `visionLayout` node of an OCR flow (`flows`). Its result is **advisory**: it never changes the PDF and never decides the state of the OCR job (flows-design-conversation.md §9).

## Scope
In scope: the `visionLayout` node (rasterization, detection, review flags), its annotations and how they are read, the model store, determinism, and the local tools to label pages, build the dataset, train and evaluate the model.

Out of scope: reading the old handwriting (transcription with an HTR model, a follow-up), text analysis with a language model (a follow-up), any change to the page images or to the PDF, and any decision that belongs to the Ministro de Fe.

## Key decisions
- **Locate, never read, never change.** The node outputs boxes and flags; the PDF is untouched, which the `imageFingerprint` node of the same flow proves.
- **A failure of the detector never fails the OCR job** (policy `flag`): the annotations record why they are missing.
- **Weights pinned by SHA-256** in the node contract; a file that does not match is never loaded.
- **Everything local:** labeling, training and inference run on the owner's machine with no outbound network (flows-design-conversation.md §4, §10).
- **No silent fallback** from GPU to CPU: the device is part of the contract, because the results may differ slightly between devices.

## Glossary
- **Region:** a box on a page with a class and a confidence.
- **Review flag:** a page-level hint for the human quality control, derived from the regions by fixed rules.
- **Annotations:** the regions and review flags of one OCR job.
- **Model store:** the read-only folder of weight files, each named by its SHA-256.
- **Golden set:** fixed test pages whose annotations are compared across runs.
- **HTR:** handwritten text recognition; reads handwriting, unlike a detector.

## Sources
Input files this spec was built from:
- `specs/inputs/flows-design-conversation.md`: what the owner and the agent agreed on 2026-12-03.

## Files
| File | Content |
|---|---|
| `requirements.md` | `REQ-VIS-NNN` requirements |
| `model.md` | Classes, regions, review flags, annotation states, dataset and evaluation |
| `security.md` | Scope, personal data in images and datasets, proposed ISO/IEC 27001 mapping |
| `data-sources.md` | Annotations in Postgres, model store, dataset |
| `errors.md` | Error catalog (RFC 9457) |
| `dependencies.md` | Other domains, decisions and open questions |
| `local-environment.md` | The `docker compose` stack, with a GPU override file |
| `coverage.md` | Where every section of the input went |
| `openapi.yaml` | HTTP contract (OpenAPI 3.1) |

## Status
approved (owner, 2026-12-03)
