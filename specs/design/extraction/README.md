# Design spec: extraction

Entry point. People write and review these files; the agent only reads them. Split by topic so each file stays short and reviewable.

## Purpose
Turn each processed document into a **JSON record** kept in MongoDB: the text of every page with its origin (OCR or handwriting recognition), the vision annotations, the metadata proposed by a local AI agent, the hashes of the PDF, and the validation by a person. The PDF/A with OCR goes to the document repository; the JSON points at it by hash (flows-design-conversation.md §15).

This domain owns two nodes of the flow (`flows`):
- **`htr`** (old handwriting mode only): reads handwritten text with a handwriting recognition model. Its text goes **only to the JSON**, marked for validation; it is never injected into the PDF.
- **`aiAnalysis`** (both modes): a local Mistral model, temperature 0, prompt pinned by hash, that proposes metadata (date, file number, parties, document type, region, summary) from the text, each with the evidence it was taken from.

## Scope
In scope: the two nodes, the JSON record and its schema, reading it, and recording the validation of a person with their corrections.

Out of scope: where the person reviews the JSON (a screen, the BPM or an n8n form, open question), uploading the PDF to Alfresco (`documents`, called by n8n), the indexing of the repository, the training of the vision model (`vision`).

## Key decisions
- **Nothing here writes the PDF.** The PDF/A that will receive the FEA carries only the OCR text layer of `ocr`.
- **Machine output is a proposal.** HTR text and AI proposals stay `pendingValidation` until a person validates or rejects them; the original machine output is kept next to the corrections.
- **The AI never invents a value without evidence:** every proposed value carries a quotation that must appear word for word in the text of the cited page, or the value is dropped.
- **Everything local:** the HTR model and the language model run on the owner's machine with no outbound network.
- **MongoDB holds the JSON, Alfresco holds the PDF** (§15).

## Glossary
- **Extraction:** the JSON record of one OCR job.
- **HTR:** handwritten text recognition; reads handwriting line by line.
- **Proposal:** a metadata value proposed by `aiAnalysis`, with its evidence.
- **Evidence:** page numbers and a short quotation of the page text that supports a proposal.
- **Validation:** the decision of a person (`validated` or `rejected`) with optional corrections.

## Sources
Input files this spec was built from:
- `specs/inputs/flows-design-conversation.md`: what the owner and the agent agreed on 2026-12-03, in particular §15 (two modes, n8n, the JSON in MongoDB).

## Files
| File | Content |
|---|---|
| `requirements.md` | `REQ-EXT-NNN` requirements |
| `model.md` | Extraction record, pages, lines, proposals, validation, states |
| `security.md` | Scopes, personal data in the stored text, proposed ISO/IEC 27001 mapping |
| `data-sources.md` | MongoDB collection |
| `errors.md` | Error catalog (RFC 9457) |
| `dependencies.md` | Other domains, decisions and open questions |
| `local-environment.md` | The `docker compose` stack, with MongoDB |
| `coverage.md` | Where every section of the input went |
| `openapi.yaml` | HTTP contract (OpenAPI 3.1) |

## Status
approved (owner, 2026-12-03)
