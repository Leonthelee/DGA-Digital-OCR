# Requirements: extraction

Every requirement has a unique ID `REQ-EXT-NNN` and is written so it can be verified by a test. `C` stands for `flows-design-conversation.md`; the Source column writes the file name in full because `check_design.py` looks for it. Requirements of the nodes and of the training tools have no operation of their own; they name the operation whose answers they shape.

## The htr node

| ID | Requirement | Operation(s) | Priority | Source |
|---|---|---|---|---|
| REQ-EXT-001 | The node must render, with pypdfium2 at the contract's `rasterDpi`, the regions of the classes in `regions` found by the vision annotations (or every whole page when the annotations are not `completed`), read them line by line with the contract's model, and record every line with its box, text, confidence and `lowConfidence` (below `minLineConfidence`). | `getExtraction` | must | flows-design-conversation.md §9, §15 |
| REQ-EXT-002 | The node must never write to the PDF: its text goes only to the extraction, and the image fingerprints and the OCR text layer of the output are the same as in a run without the node. | `getExtraction` | must | flows-design-conversation.md §15 |
| REQ-EXT-003 | Before loading the model, the node must verify the SHA-256 of its weights; a mismatch, a missing file, a missing GPU for a `cuda` contract, a timeout or an error ends its result `failed` with its reason, the step `flagged`, and the job continues with empty `lines`. | `getExtraction` | must | flows-design-conversation.md §7, §15 |
| REQ-EXT-004 | With the same input, contract version, device model and driver, two runs must give byte-identical lines (same `resultSha256`). | `getExtraction` | must | flows-design-conversation.md §7 |

## The aiAnalysis node

| ID | Requirement | Operation(s) | Priority | Source |
|---|---|---|---|---|
| REQ-EXT-005 | The node must send to a local language model runtime the prompt file whose SHA-256 is `promptSha256` and the text of every page (OCR text and, in `oldHandwriting` mode, HTR lines, each marked with its page and source), with temperature 0, the contract's seed and `maxOutputTokens`, and must accept only an answer that validates against the proposal schema of `model.md`; any other answer ends its result `failed` with `invalidOutput`. | `getExtraction` | must | flows-design-conversation.md §5, §15 |
| REQ-EXT-006 | A proposal for a field not in the contract's `fields`, or with no evidence, or whose evidence quotation is not found word for word in the cited page and source, must be dropped before the record is stored, keeping the other proposals. "Word for word" compares both texts after Unicode NFC normalization and collapsing runs of whitespace to one space, keeping case and accents, because OCR and HTR break lines and spaces differently from the quotation. | `getExtraction` | must | flows-design-conversation.md §15, §18 |
| REQ-EXT-007 | The model file and the prompt file must be verified by SHA-256 before use, as in REQ-EXT-003, and the digest that the language model runtime reports for the contract's `model.name` must equal the digest registered for that file when the operator created the model from it; a mismatch ends the result `failed` with `modelIntegrityFailed`; a failure of the node never changes the state of the OCR job. | `getExtraction` | must | flows-design-conversation.md §7, §15, §18 |
| REQ-EXT-008 | With the same input, contract version, model, prompt, runtime version, device model and driver, two runs should give byte-identical proposals; the golden set records any difference. | `getExtraction` | should | flows-design-conversation.md §7 |

## The record

| ID | Requirement | Operation(s) | Priority | Source |
|---|---|---|---|---|
| REQ-EXT-009 | When an OCR job ends `completed`, the system must store its extraction in MongoDB in state `pendingValidation`, with the attributes of `model.md`, before the job is reported `completed`. Jobs that end `rejected` or `failed` have no extraction. If MongoDB cannot be written, the job ends `failed` with `processingError`. | `getExtraction` | must | flows-design-conversation.md §15 |
| REQ-EXT-010 | The system must answer the extraction of a job with its state, pages, results of the nodes, proposals and validation. A job with no extraction, a job that does not exist or a `jobId` that is not a UUID answers 404 `EXT-404-001`. | `getExtraction` | must | flows-design-conversation.md §15 |
| REQ-EXT-011 | Every read of an extraction must be logged with the `sub`, the `jobId` and the time, never with any text of the record. | `getExtraction` | must | flows-design-conversation.md §15 |

## Validation by a person

| ID | Requirement | Operation(s) | Priority | Source |
|---|---|---|---|---|
| REQ-EXT-012 | A validation (`validated` or `rejected`, a `comment` required when `rejected`, optional proposal and line corrections; a proposal correction may also add a field the machine did not propose, which is recorded as given by the person, with no evidence) on an extraction in `pendingValidation` must record `validatedBy`, `validatedAt` and `validatedSha256`, keep the machine output unchanged, and answer `201` with the record. | `createExtractionValidation` | must | flows-design-conversation.md §15, §18 |
| REQ-EXT-013 | A validation by the `sub` that owns the OCR job must answer 409 `EXT-409-002`; a validation of an extraction that is not `pendingValidation` must answer 409 `EXT-409-001`. | `createExtractionValidation` | must | flows-design-conversation.md §15 |
| REQ-EXT-014 | A correction of a field not proposable (`model.md`), or of a line `page` and `index` that does not exist, must answer 422 `EXT-422-002`. A body that is not valid JSON answers 400 `EXT-400-001`; not `application/json`, 415 `EXT-415-001`; a missing or malformed field or `Idempotency-Key`, 422 `EXT-422-001`. | `createExtractionValidation` | must | flows-design-conversation.md §15 |
| REQ-EXT-015 | The same `Idempotency-Key` with the same body from the same identity must answer the original response; with a different body, 409 `EXT-409-003`. | `createExtractionValidation` | must | flows-design-conversation.md §15 |
| REQ-EXT-016 | A request without a readable token, or whose token has no `sub`, must answer 401 `EXT-401-001`. | `getExtraction`, `createExtractionValidation` | must | flows-design-conversation.md §15 |

## Data protection and training

| ID | Requirement | Operation(s) | Priority | Source |
|---|---|---|---|---|
| REQ-EXT-017 | No log, metric or error answer may carry recognized text, HTR lines, proposal values, quotations or corrections. | all | must | flows-design-conversation.md §15 |
| REQ-EXT-018 | The language model runtime and the HTR model must run with no outbound network; the service must not download models, prompts or packages at run time. | `getExtraction` | must | flows-design-conversation.md §4, §5, §15 |
| REQ-EXT-019 | The HTR training tools must build a line dataset with the same renderer as the node, split it by file number as in `vision` (REQ-VIS-015), and report the character error rate per class (`handwriting`, `oldHandwriting`) on the test split, with the hashes of the dataset manifest and the weights, and mark the weights `acceptable` only when it is at most 15% for `handwriting` and 25% for `oldHandwriting`. | `getExtraction` | must | flows-design-conversation.md §10, §15, §16 |
