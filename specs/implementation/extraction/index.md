# Implementation spec: extraction

Entry point. Generated from `specs/design/extraction/` (approved 2026-12-03); regenerate it, never edit it by hand.
Layout chosen for: Claude Sonnet implementing inline. One task per layer or capability, with signatures, behavior, error codes, tests with their `REQ-*` marker and an executable acceptance command.

## How to use this spec
1. Execute the tasks in the order below; each is self-contained. `extraction` needs `flows` 01 to 09 and `vision` 01 (libraries, image targets) done first; see "Global order across domains" in `specs/implementation/flows/index.md`.
2. Do not touch files a task does not list.
3. A task is done only when its acceptance command passes.
4. Rules that apply to every task: `.claude/rules/` (read the rule file of the area before editing it).
5. JSON names, enums and schemas of the HTTP API are exactly those of `specs/design/extraction/openapi.yaml`.

## Tasks
| # | Task | Depends on | Delivers | Global step |
|---|---|---|---|---|
| 1 | `tasks/01-foundation.md` | `flows` 09, `vision` 01 | Libraries, settings, import contracts, markers | 3 |
| 2 | `tasks/02-domain-model.md` | 1 | Models, errors, ports, evidence and hashing rules | 3 |
| 3 | `tasks/03-services.md` | 2 | `StoreExtraction`, `GetExtraction`, `CreateExtractionValidation` | 3 |
| 4 | `tasks/04-nodes.md` | 2 | `HtrNode` and `AiAnalysisNode` | 3 |
| 5 | `tasks/05-mongo-registry.md` | 2 | Mongo datasource, repository, `migrations/mongo/` | 3 |
| 6 | `tasks/06-model-adapters.md` | 3, 4, 5 | pypdfium2 text and crops, Kraken, Ollama client, GPU turn, container factories of the store | 3 |
| 7 | `tasks/07-test-assets.md` | 6 | HTR test weights, LLM stub, synthetic handwriting pages | 3 |
| 8 | `tasks/08-http-adapter.md` | 3 | Router, schemas, request guard | 3 |
| 9 | `tasks/09-wiring.md` | 5, 6, 8, `ocr` 10 | Nodes registered in the engine, domain registered, readiness | 6 |
| 10 | `tasks/10-training-tools.md` | 6 | `training/htr/`: line dataset, split, character error rate | 8 |
| 11 | `tasks/11-compose-e2e.md` | 7, 9 | Compose with `mongo`, e2e, golden set | 8 |

## Coverage (design to task)
| Requirement | Tasks |
|---|---|
| REQ-EXT-001 | 4, 6, 7 |
| REQ-EXT-002 | 4, 11 |
| REQ-EXT-003 | 4, 6 |
| REQ-EXT-004 | 4, 7, 11 |
| REQ-EXT-005 | 2, 4, 6 |
| REQ-EXT-006 | 2, 4 |
| REQ-EXT-007 | 4, 6 |
| REQ-EXT-008 | 7, 11 |
| REQ-EXT-009 | 3, 5, 11 |
| REQ-EXT-010 | 3, 5, 8 |
| REQ-EXT-011 | 3 |
| REQ-EXT-012 | 3, 5, 8 |
| REQ-EXT-013 | 3, 11 |
| REQ-EXT-014 | 3, 8 |
| REQ-EXT-015 | 3, 5 |
| REQ-EXT-016 | 8 |
| REQ-EXT-017 | 3, 4, 8 |
| REQ-EXT-018 | 6 |
| REQ-EXT-019 | 10 |

| Operation | Tasks |
|---|---|
| `getExtraction` | 3, 5, 8, 11 |
| `createExtractionValidation` | 3, 5, 8, 11 |

## Technical decisions (not visible in the contract)
1. **Dependency direction.** `extraction` imports only `src.domains.flows` (`flows` index, decision 1). The vision regions and flags reach its nodes and its store service through the `RunContext` / `FlowResult` (`completed` entries), never through `vision`. The OCR job calls the store service through the port `ExtractionRecorder` of `ocr` (`ocr` task 9).
2. **MongoDB** through PyMongo's own async client, `pymongo.AsyncMongoClient` (Motor is forbidden). `pymongo` is already an approved library in `dependencies.md` but the project dropped it from `pyproject.toml` in `ocr` task 1: task 1 puts it back (`pymongo>=4.13`). The client lives in `src/infrastructure/datasources/mongo.py`, the repository in `src/repositories/extraction/`. The collection, its unique index and its `$jsonSchema` validator are created by an idempotent script in `migrations/mongo/` (`migrations.md` rule 11 puts indexes in migrations, never at runtime), run by the e2e setup and by the deployment step before the rollout.
3. **Libraries** `kraken` (HTR) and `pypdfium2` (render of crops, extraction of the OCR text) are imported only in `src/repositories/extraction/` and `training/htr/`. The language model is called over HTTP: `httpx` is imported only in `src/infrastructure/datasources/ollama.py` (`dependencies.md` allows `httpx` in `infrastructure/`), wrapped by `src/repositories/extraction/ollama_language_model.py`.
4. **Line segmentation** uses Kraken's classical segmenter (`kraken.pageseg.segment`, no weights), so the `htr` contract's single `model` is the recognition model. Stop and ask if the installed Kraken version lacks it (open question 3).
5. **Ollama call.** `POST {APP_LLM_URL}/api/chat` with `stream: false`, `model` = the contract's `model.name`, messages `[system: the prompt file text, user: the page texts]`, `format` = the JSON Schema of the proposals, `options` = `{"temperature": 0, "seed": <contract seed>, "num_predict": <maxOutputTokens>}`, and `keep_alive: 0` when the contract device is `cuda` (with 16 GB of VRAM the GPU models take turns, design decision 7). The answer text must be JSON that validates against the proposal schema; anything else is `invalidOutput`.
6. **User message layout.** For each page in order: `[page N source ocr]` and the OCR text, then, in `oldHandwriting` mode with HTR lines, `[page N source htr]` and the lines joined by line breaks in index order. The SHA-256 of this UTF-8 text and the prompt's SHA-256 form the key of the test stub (`sha256(f"{prompt_sha256}:{text_sha256}")`).
7. **Evidence rule (REQ-EXT-006).** A quotation is found when, after normalizing both sides (Unicode NFC, runs of whitespace collapsed to one space, trimmed; case and accents kept), the quotation is a substring of the cited page's text of the cited source (`ocr` text, or `htr` lines joined by a space). A proposal is dropped when **any** of its evidence items is not found, when its field is not in the contract's `fields`, or when it has no evidence. The number dropped is logged, never the values.
8. **Idempotency of validations** is stored in the record: the `validation` sub-document keeps `idempotency_key` and `request_sha256` (not exposed). The key is scoped to the job and the validating identity.
9. **GPU turn and PyTorch lock.** `src/infrastructure/gpu.py` (created by `vision` task 4) provides `GpuTurn`: `torch_section(device)`, a process-wide lock held for seeding and inference of every PyTorch model (Ultralytics and Kraken) on **every device**, because their global seeds are process state; and `hold(device)`, a GPU lock held only for `cuda`, used by the Ollama call. So one GPU model works at a time per process (16 GB of VRAM) and CPU workers never overwrite each other's seeds.
10. **No text outside the record.** No log, metric, error body or `NodeResult` payload that is logged may carry recognized text, lines, proposal values, quotations or corrections (REQ-EXT-017); logs carry the `jobId`, the state, counts and hashes. Tests capture the log output of every flow of the domain and search it for the fixture text.
11. **Nodes own their timeout** and record `timeout` themselves (`flows` index, decision 10).
12. **Timeouts never literal** (`flows` index, decision 11): the nodes use the contract's `timeoutSeconds`; the Ollama client takes its connect and read timeouts from `APP_LLM_TIMEOUT_SECONDS` and `resilience.http`; the Mongo client from `resilience.mongo`; no number in `src/repositories/extraction/` or `src/infrastructure/datasources/`.
13. **Line endings.** The OCR text read from the PDF/A is normalized to `\n` (`\r\n` and `\r` replaced) before any hash, quote check or storage (task 6), so records do not depend on the platform.

## Cross-domain references
Requirements of other domains that the tasks of `extraction` help to cover:
| Requirement | Where it is covered |
|---|---|
| REQ-FLOW-023 (n8n workflows only call public operations) | the workflow reads the record with `getExtraction`; the folder and its test are `flows` 10; the e2e reading of the record is `extraction` 11 |
| REQ-VIS-015 (split by file number) | `extraction` 10 reuses `training.vision.split` of `vision` 10 for the HTR line dataset and tests the same rule (REQ-EXT-019) |

## Open questions
1. **The LLM stub and compose.** `specs/design/extraction/local-environment.md` says the default stack uses a deterministic stub with `APP_LLM_URL=http://localhost:11434`, but it lists no compose service for it, and `check_rules.py` rejects a compose service that is in no `local-environment.md`. Provisional decision of this spec: the stub is a small standard-library HTTP server (`tests/fixtures/extraction/llm_stub.py`) that the e2e setup starts on the host at port 11434; the `app` service gets `APP_LLM_URL: http://host.docker.internal:11434` and `extra_hosts: ["host.docker.internal:host-gateway"]`, which differs from the value in the design file (`check_rules.py` does not compare environment values). The owner should choose: accept this (the design file then says so) or add an `llm` service to `local-environment.md` (then compose builds the stub from a fixture Dockerfile). Implementers: follow the provisional decision; do not add a service to `docker-compose.yml`.
2. **GPU profile versus override file.** Same question as `vision` index, open question 1: the real HTR model and language model run with `docker compose -f docker-compose.yml -f docker-compose.gpu.yml up -d --wait`; the override adds the Ollama service (image `ollama/ollama`, NVIDIA device, model volume) and points `APP_LLM_URL` at it. It is not read by `check_rules.py`.
3. **Kraken on the project's Python (to be verified, not assumed).** `deployment.md` pins `python:3.13-slim-bookworm` and `.python-version` is `3.13`. An external review reported that Kraken 5.x declares `Requires-Python <3.13` and that 6.x supports 3.13 with possible API changes. Task 1 resolves it with `uv lock`: it picks a Kraken version that resolves on 3.13 together with the `torch` pins of `vision` and checks the pieces `KrakenRecognizer` needs. **If no version resolves**, the owner must choose between lowering the image to Python 3.12 (a change of `deployment.md` and of the `vision` image) and replacing the HTR engine (a design change); tasks 4 to 7 wait for that answer.
4. **How the pinned LLM file is tied to the model Ollama serves.** The design pins the model file by SHA-256 in `APP_MODEL_DIR` (REQ-EXT-007) and Ollama serves a model by name. This spec verifies the file's hash and calls the model named in the contract; it cannot prove that the running Ollama model was created from that file. Proposal for the owner: the operator creates the Ollama model from the pinned file (`ollama create <model.name> -f Modelfile` with `FROM <the pinned file>`) and the deployment checks the Ollama model digest as a follow-up. Until decided, REQ-EXT-007 is met for the file only.
5. **Bit-for-bit reproducibility of the HTR test weights** across machines (same risk as `vision` index, open question 2). The committed SHA-256 is that of the weights built inside the CPU image.
6. **A correction for a field the machine did not propose.** `ProposalCorrection` may name any of the six fields; the design does not say whether a field with no machine proposal may be added by a person. This spec accepts it (the corrected record, which `validatedSha256` hashes, gets that field with the person's value and no evidence); the owner should confirm or restrict corrections to existing proposals (then `EXT-422-002`).
7. **"Word for word" in REQ-EXT-006.** Decision 7 normalizes both sides (Unicode NFC, whitespace runs collapsed, trimmed; case and accents kept) before the substring check, because OCR and HTR text break lines and spaces differently from the quotation. It also drops a single proposal that has no evidence, while REQ-EXT-005 would fail the whole answer for a schema violation. The owner should confirm both readings of the design.

## Final check (after the last task)
`uv run ruff check . && uv run ruff format --check . && uv run mypy src && uv run lint-imports && uv run pytest tests/unit && uv run pytest tests/integration -m integration && uv run python scripts/check_design.py --require-approved && uv run python scripts/check_traceability.py && uv run python scripts/check_rules.py`, then the `htr_tools` tests in the test image and the e2e suite `tests/e2e/extraction` against a fresh `docker compose up -d --wait` (task 11).
