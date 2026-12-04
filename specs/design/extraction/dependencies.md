# Dependencies and open questions: extraction

## Other domains
- **`flows`**: the `htr` and `aiAnalysis` node contracts, the mode, and the run manifest whose versions and hashes the record copies.
- **`ocr`**: the job, its owner and its PDF/A, from whose text layer `ocrText` is extracted.
- **`vision`**: the regions that `htr` reads and the review flags copied to each page.
- **`documents`**: n8n uploads the PDF/A to Alfresco with it; the record points at the PDF by `outputSha256`.
- **n8n**: reads the record, routes it to the person who validates, and takes the validated record to its destination (`flows`, REQ-FLOW-023).

External programs:
- **Kraken** (Apache-2.0): the HTR engine and its model, inside the service image (decision 6).
- **Ollama** (MIT) serving a quantized **Mistral Small** (Apache-2.0), on the same machine, reachable only from this service (decision 7).
- **Validation screen**: a new screen of its own, outside this repository, where the person signs in with their own identity (decision 8).
- **pypdfium2** to render regions and to extract the OCR text of each page.

## Decisions
1. **Owner, 2026-12-03:** HTR text goes only to the JSON, marked for validation by a person; never into the PDF (flows-design-conversation.md §15).
2. **Owner, 2026-12-03:** the JSON is kept in MongoDB and the PDF/A in the document repository, linked by hash (§15).
3. **Owner, 2026-12-03:** the AI agent is a local Mistral model with temperature 0 and its prompt pinned by hash; it proposes and never writes the PDF (§5, §15).
4. Every proposal carries evidence that must appear word for word in the text, or it is dropped (proposal accepted with the redesign).
5. Access to the record is by role (scope), not by owner, because the people who validate are not the owner; reads are logged (proposal accepted with the redesign).
6. **Owner, 2026-12-03:** the HTR engine is Kraken (§16).
7. **Owner, 2026-12-03:** the language model is a quantized Mistral Small served by Ollama, pinned by the SHA-256 of its model file. With 16 GB of VRAM the GPU nodes take turns: one model loaded at a time per worker (§16).
8. **Owner, 2026-12-03:** the person validates in a new screen of its own, with their own token on `createExtractionValidation`; never through the identity of n8n (§16).
9. **Owner, 2026-12-03:** the records live in a new MongoDB database of this service, with its own user (§16).
10. **Owner, 2026-12-03:** HTR weights are acceptable when the character error rate on the test split is at most 15% for `handwriting` and 25% for `oldHandwriting` (REQ-EXT-019, §16).
11. **Owner, 2026-12-03:** about 5,000 lines are labeled with their text (about 3,000 `oldHandwriting`, 2,000 `handwriting`) from the 1,500 pages of the vision dataset, with the same split by file (§16).
12. **Owner, 2026-12-03:** the HTR engine is Kraken `>=7.2,<8` (verified to resolve on Python 3.13 with the pinned PyTorch) through its current recognition API, not the deprecated `rpred.mm_rpred` (§18).
13. **Owner, 2026-12-03:** the evidence check normalizes Unicode (NFC) and whitespace on both sides, keeping case and accents, and drops only the proposal without valid evidence (REQ-EXT-006, §18).
14. **Owner, 2026-12-03:** the stub of the language model is a compose service `llm` built from `tests/fixtures/extraction/llm_stub/` (§18).
15. **Owner, 2026-12-03:** the real models run with the override file `docker-compose.gpu.yml`, which builds the CUDA image, reserves the GPU and replaces `llm` with Ollama (§18).
16. **Owner, 2026-12-03:** the operator creates the Ollama model from the pinned file (`Modelfile` with `FROM` the pinned file) and records its digest; the node compares the digest Ollama reports with the recorded one (REQ-EXT-007, §18).
17. **Owner, 2026-12-03:** the test weights are rebuilt by script and checked against a committed SHA-256; if CI cannot reproduce it, the synthetic weights file itself is committed (§18).
18. **Owner, 2026-12-03:** a person who validates may add a field the machine did not propose; it is recorded as given by the person, with no evidence (REQ-EXT-012, §18).

## Follow-ups outside the design
| Follow-up | Owner | When | Related |
|---|---|---|---|
| Retention of the records, which hold the text of official documents, when the Tabla de Retención Documental covers them. | Owner and Unidad de Gestión Documental | Before production | `security.md` |
| Which roles hold `extraction.documents:read` and `extraction.documents:validate`. | Owner and information security officer | Before production | `security.md` |
| **Blocking before production.** Who checks the scopes (no BFF today, same as `ocr`). | Owner and KrakenD team | Before exposing real documents | `security.md` |
| Design the validation screen: how it shows each page image next to its text (for example the PDF/A from the repository by `outputSha256`) and how the person signs in. | Owner | Before the first validation | Decision 8 |

## Open questions
None.
