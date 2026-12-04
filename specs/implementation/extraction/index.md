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
| 7 | `tasks/07-test-assets.md` | 6 | HTR test weights (with committed fallback), the `llm` stub service with its Dockerfile and answers, synthetic handwriting pages | 3 |
| 8 | `tasks/08-http-adapter.md` | 3 | Router, schemas, request guard | 3 |
| 9 | `tasks/09-wiring.md` | 5, 6, 8, `ocr` 10 | Nodes registered in the engine, domain registered, readiness | 6 |
| 10 | `tasks/10-training-tools.md` | 6 | `training/htr/`: line dataset, split, character error rate | 8 |
| 11 | `tasks/11-compose-e2e.md` | 7, 9 | Compose with `mongo` and `llm`, GPU override with Ollama, e2e, golden set | 8 |

## Coverage (design to task)
| Requirement | Tasks |
|---|---|
| REQ-EXT-001 | 4, 6, 7 |
| REQ-EXT-002 | 4, 11 |
| REQ-EXT-003 | 4, 6 |
| REQ-EXT-004 | 4, 7, 11 |
| REQ-EXT-005 | 2, 4, 6 |
| REQ-EXT-006 | 2, 4 |
| REQ-EXT-007 | 4, 6, 7, 11 |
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
2. **MongoDB** through PyMongo's own async client, `pymongo.AsyncMongoClient` (Motor is forbidden). `pymongo` is already an approved library in `dependencies.md` but the project dropped it from `pyproject.toml` in `ocr` task 1: task 1 puts it back (`pymongo>=4.20`). The client lives in `src/infrastructure/datasources/mongo.py`, the repository in `src/repositories/extraction/`. The collection, its unique index and its `$jsonSchema` validator are created by an idempotent script in `migrations/mongo/` (`migrations.md` rule 11 puts indexes in migrations, never at runtime), run by the e2e setup and by the deployment step before the rollout.
3. **Libraries** `kraken` (HTR) and `pypdfium2` (render of crops, extraction of the OCR text) are imported only in `src/repositories/extraction/` and `training/htr/`. The language model is called over HTTP: `httpx` is imported only in `src/infrastructure/datasources/ollama.py` (`dependencies.md` allows `httpx` in `infrastructure/`), wrapped by `src/repositories/extraction/ollama_language_model.py`.
4. **Line segmentation and recognition.** Segmentation uses Kraken's classical segmenter (`kraken.pageseg.segment`, no weights), so the `htr` contract's single `model` is the recognition model; recognition uses the current API of Kraken 7, `RecognitionTaskModel`, not the deprecated `rpred.mm_rpred` that Kraken 8 removes (design decision 12). `kraken>=7.2,<8` resolves on Python 3.13 (verified by the owner); task 1 confirms the signatures in the image.
5. **Ollama call.** `POST {APP_LLM_URL}/api/chat` with `stream: false`, `model` = the contract's `model.name`, messages `[system: the prompt file text, user: the page texts]`, `format` = the JSON Schema of the proposals, `options` = `{"temperature": 0, "seed": <contract seed>, "num_predict": <maxOutputTokens>}`, and `keep_alive: 0` when the contract device is `cuda` (with 16 GB of VRAM the GPU models take turns, design decision 7). The answer text must be JSON that validates against the proposal schema; anything else is `invalidOutput`.
6. **User message layout.** For each page in order: `[page N source ocr]` and the OCR text, then, in `oldHandwriting` mode with HTR lines, `[page N source htr]` and the lines joined by line breaks in index order. The SHA-256 of this UTF-8 text and the prompt's SHA-256 form the key of the test stub (`sha256(f"{prompt_sha256}:{text_sha256}")`).
7. **Evidence rule (REQ-EXT-006, design decision 13 and change 4).** A quotation is found when, after normalizing both sides (Unicode NFC, runs of whitespace collapsed to one space, trimmed; case and accents kept), the quotation is a substring of the cited page's text of the cited source (`ocr` text, or `htr` lines joined by a space). A proposal is dropped when **any** of its evidence items is not found, when its field is not in the contract's `fields`, or when it has no evidence. The number dropped is logged, never the values.
8. **Idempotency of validations** is stored in the record: the `validation` sub-document keeps `idempotency_key` and `request_sha256` (not exposed). The key is scoped to the job and the validating identity.
9. **GPU turn and PyTorch lock.** `src/infrastructure/gpu.py` (created by `vision` task 4) provides `GpuTurn`: `torch_section(device)`, a process-wide lock held for seeding and inference of every PyTorch model (Ultralytics and Kraken) on **every device**, because their global seeds are process state; and `hold(device)`, a GPU lock held only for `cuda`, used by the Ollama call. So one GPU model works at a time per process (16 GB of VRAM) and CPU workers never overwrite each other's seeds.
10. **No text outside the record.** No log, metric, error body or `NodeResult` payload that is logged may carry recognized text, lines, proposal values, quotations or corrections (REQ-EXT-017); logs carry the `jobId`, the state, counts and hashes. Tests capture the log output of every flow of the domain and search it for the fixture text.
11. **Nodes own their timeout** and record `timeout` themselves (`flows` index, decision 10).
12. **Timeouts never literal** (`flows` index, decision 11): the nodes use the contract's `timeoutSeconds`; the Ollama client takes its connect and read timeouts from `APP_LLM_TIMEOUT_SECONDS` and `resilience.http`; the Mongo client from `resilience.mongo`; no number in `src/repositories/extraction/` or `src/infrastructure/datasources/`.
13. **Line endings.** The OCR text read from the PDF/A is normalized to `\n` (`\r\n` and `\r` replaced) before any hash, quote check or storage (task 6), so records do not depend on the platform.
14. **Ollama digest (REQ-EXT-007, design decision 16).** The operator creates the Ollama model from the pinned file (`Modelfile` with `FROM <the pinned file>`) and registers the digest Ollama reports for it in a text file next to the model in the store, `APP_MODEL_DIR/<weights_sha256>.digest` (64 hex, an optional `sha256:` prefix is accepted). Before every generation the node asks `GET /api/tags`, takes the digest of the entry named `model.name` (or `model.name:latest`) and compares it with the registered one; a different digest, a model not served or a missing `.digest` file ends the result `failed` with `modelIntegrityFailed` and no call to `/api/chat`. `ModelStore.digest_of` (`flows` tasks 2 and 7) reads the file; the `llm` stub reports coherent digests in its `/api/tags`, and the fixtures write matching `.digest` files (task 7). The operator procedure is in the header of `docker-compose.gpu.yml` (task 11).
15. **LLM stub and GPU variant are compose files, as the design says.** Service `llm` (built from `tests/fixtures/extraction/llm_stub/`, `11435:11434`, healthcheck `GET /api/version`) is part of `docker-compose.yml`, `app` depends on it and has `APP_LLM_URL=http://llm:11434`; `docker-compose.gpu.yml` builds the `gpu` target, reserves the GPU and replaces `llm` with Ollama (design decision 15). Nothing runs on the host.
16. **Test weights.** The HTR test weights follow the rule of `vision` decision 9: rebuilt by script and checked against a committed SHA-256, and, if CI cannot reproduce it, the synthetic weights file itself is committed under `tests/fixtures/extraction/committed_weights/` and used through `ensure_weights` (design decision 17).
17. **A field added by the person (REQ-EXT-012, design decision 18).** A proposal correction with a value for a field the machine did not propose is accepted; the corrected record that `validatedSha256` hashes carries it as `{"field", "value", "evidence": [], "origin": "person"}`, recorded as given by the person and with no evidence; the machine `proposals` and `contentSha256` stay unchanged. Task 2 (rule and unit test), task 3 (service test) and task 11 (e2e) cover it.

## Cross-domain references
Requirements of other domains that the tasks of `extraction` help to cover:
| Requirement | Where it is covered |
|---|---|
| REQ-FLOW-023 (n8n workflows only call public operations) | the workflow reads the record with `getExtraction`; the folder and its test are `flows` 10; the e2e reading of the record is `extraction` 11 |
| REQ-VIS-015 (split by file number) | `extraction` 10 reuses `training.vision.split` of `vision` 10 for the HTR line dataset and tests the same rule (REQ-EXT-019) |

## Open questions
None. The seven questions of the first version were answered by the owner (`specs/design/CHANGELOG.md`, change 4): the stub is the compose service `llm` (decisions 14 and 15), the GPU variant is the override file (decision 15), Kraken `>=7.2,<8` resolves on Python 3.13 (task 1), the Ollama digest is registered and compared (decision 14), the test weights fall back to a committed file (decision 16), the person may add a field (decision 17), and the evidence rule is decision 7.

## Final check (after the last task)
`uv run ruff check . && uv run ruff format --check . && uv run mypy src && uv run lint-imports && uv run pytest tests/unit && uv run pytest tests/integration -m integration && uv run python scripts/check_design.py --require-approved && uv run python scripts/check_traceability.py && uv run python scripts/check_rules.py`, then the `htr_tools` tests in the test image and the e2e suite `tests/e2e/extraction` against a fresh `docker compose up -d --wait` (task 11).
