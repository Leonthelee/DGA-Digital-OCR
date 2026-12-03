# Design changelog

Every change of an approved design, with its reason.

## Change 1 - 2026-12-03

Reason: the shared error handler of the service template answers an unexpected failure with `{PREFIX}-500-001`, not `-500-000`. The catalog is aligned with the code that every domain of the template shares; the meaning is unchanged.

Changed: `specs/design/ocr/errors.md` (`OCR-500-000` renamed `OCR-500-001` before any release).

Closed: 2026-12-03

## Change 2 - 2026-12-03

Reason: the approved contract (`openapi.yaml`) references the shared DGA parameter `IdempotencyKey` of `_shared/canonico.yaml`, which is required and a UUID: the canon makes it mandatory on every `POST` that creates something. REQ-OCR-009 and REQ-OCR-010 read as if the header were optional. The requirements now say what the approved contract already said; the contract is unchanged.

Changed: `specs/design/ocr/requirements.md` (REQ-OCR-009, REQ-OCR-010), `specs/design/ocr/errors.md` (OCR-422-001).

Closed: 2026-12-03

## Change 3 - 2026-12-03

Reason: the owner asked for a flow of nodes with versioned contracts and a vision node (`specs/inputs/flows-design-conversation.md`). The OCR job will run as the flow `ocrStandard` (`specs/design/flows/`); the `/ocr/v1` contract keeps every operation and answer and only gains the optional `mode` field below (REQ-FLOW-018). Three follow-ups of the new domains are added to the `ocr` table because they share its production gate.

Changed:
- `specs/design/ocr/dependencies.md`: follow-ups (Ultralytics license, HTR and Mistral nodes, dataset retention) and decision 22.
- `specs/design/ocr/openapi.yaml`: optional `mode` in `JobRequest` (additive).
- `specs/design/ocr/requirements.md`: REQ-OCR-001 and REQ-OCR-010 (`mode`); REQ-OCR-011 to REQ-OCR-013, REQ-OCR-015 and REQ-OCR-018 read their values from the node contracts with the same defaults; new REQ-OCR-029 (pinned flow, 503 with no active flow) and REQ-OCR-030 (extraction before `completed`).
- `specs/design/ocr/errors.md`: OCR-422-001 (`mode`), new OCR-503-003.
- `specs/design/ocr/model.md`: `requested_mode`.
- `specs/design/ocr/local-environment.md`: `APP_OCR_LANGUAGE` and `APP_OCR_PDFA_LEVEL` replaced by `APP_FLOWS_OCR_FLOW_ID`.

A new code `OCR-503-003` is used instead of `OCR-503-002`, because `OCR-503-002` already means "the job registry is unavailable" and a code never changes meaning.

Closed: 2026-12-03, when the owner approved `flows`, `vision` and `extraction`.

## Change 4 - 2026-12-03

Reason: answers of the owner to the open questions of the implementation specs of phase B (`specs/inputs/flows-design-conversation.md` §18).

Changed:
- `specs/design/extraction/local-environment.md`: new `llm` stub service (`app` depends on it), `APP_LLM_URL` `http://llm:11434`, GPU override file instead of a profile.
- `specs/design/vision/local-environment.md`, `README.md`, `dependencies.md`: GPU override file `docker-compose.gpu.yml` instead of a compose profile, which cannot change the image or reserve the GPU of an existing service.
- `specs/design/extraction/requirements.md`: REQ-EXT-006 defines "word for word" (Unicode NFC and whitespace normalized) and keeps the other proposals; REQ-EXT-007 checks the digest Ollama reports; REQ-EXT-012 allows a field added by the person.
- `specs/design/extraction/model.md`, `dependencies.md` (decisions 12 to 18), `specs/design/vision/dependencies.md` (decisions 16 and 17), coverage ledgers.

Closed: 2026-12-03

## Change 5 - 2026-12-03

Reason: REQ-FLOW-013 makes both branches of the bootstrap flow `captureCheck` then `ocr`, while rule 6 of the flow composition rules allowed a node id only once in the whole flow, so the bootstrap flow broke its own rule. The owner chose to read rule 6 per path that can run.

Changed:
- `specs/design/flows/model.md`, flow composition rule 6: a node id appears at most once in each path that can run (`head`, one branch, `tail`) and always with the same version; the branches may share a node.

Closed: 2026-12-03
