# Implementation spec: flows

Entry point. Generated from `specs/design/flows/` (approved 2026-12-03); regenerate it, never edit it by hand.
Layout chosen for: Claude Sonnet implementing inline. One task per layer or capability, with signatures, behavior, error codes, tests with their `REQ-*` marker and an executable acceptance command.

## How to use this spec
1. Execute the tasks in the order below; each is self-contained. Read the cross-domain order first: `flows` is the base of `ocr`, `vision` and `extraction`.
2. Do not touch files a task does not list.
3. A task is done only when its acceptance command passes.
4. Rules that apply to every task: `.claude/rules/` (read the rule file of the area before editing it).
5. The JSON field names, enums and schemas of the HTTP API are exactly those of `specs/design/flows/openapi.yaml`; when a task says "as the contract", open that file for the schema.

## Global order across domains
The four domains are implemented in this order (the numbers are the task files of each folder):

| Step | Task | Why here |
|---|---|---|
| 1 | `flows` 01 to 09 | Base: contracts, engine, registry, HTTP, wiring |
| 2 | `vision` 01 to 07 | Domain, node, repositories, test weights, HTTP |
| 3 | `extraction` 01 to 08 | Domain, nodes, Mongo, models, test assets, HTTP; its container factories for the store service |
| 4 | `ocr` 09 | OCR nodes become `NodeRunner`s; `ProcessNextJob` delegates to the engine and stores the extraction before `completed` (needs the extraction store service) |
| 5 | `ocr` 10 | Pins the flow at creation, `mode`, `requested_mode`, `OCR-503-003`, language from the flow |
| 6 | `vision` 08, `extraction` 09 | Registration of their nodes in the engine and of their routes |
| 7 | `flows` 10 | n8n orchestration folder |
| 8 | `vision` 09 and 10, `extraction` 10 and 11, `flows` 11 | Compose, e2e, training tools, golden set |

Each index repeats the rows that concern it. The Postgres migrations are chained in this order: `202612030100_create_flows` (flows 06), `202612030200_create_flow_runs` (flows 06), `202612030300_create_vision_annotations` (vision 05), `202612030400_add_ocr_job_requested_mode` (ocr 10). The Mongo setup script is `migrations/mongo/` (extraction 05).

## Tasks
| # | Task | Depends on | Delivers |
|---|---|---|---|
| 1 | `tasks/01-foundation.md` | none | Settings, `.env.example`, import contract of the base domain |
| 2 | `tasks/02-domain-model.md` | 1 | Models, error catalog, ports |
| 3 | `tasks/03-contract-rules.md` | 2 | Parameter bounds, canonical hashes, composition rules, mode rule |
| 4 | `tasks/04-contract-services.md` | 3 | Use cases: create, read, list, decide node and flow versions |
| 5 | `tasks/05-run-engine.md` | 3 | `NodeRunner`, `RunContext`, flow engine, `modeRouter`, pinning, run reading |
| 6 | `tasks/06-postgres-registry.md` | 4, 5 | Registry and run repositories, migrations, bootstrap flow |
| 7 | `tasks/07-model-store.md` | 2 | Read-only model store adapter |
| 8 | `tasks/08-http-adapter.md` | 4, 5 | Router, schemas, request guard |
| 9 | `tasks/09-wiring.md` | 6, 7, 8 | Container, domain registration, readiness |
| 10 | `tasks/10-n8n-orchestration.md` | 9 | `orchestration/n8n/` and its public-URL test |
| 11 | `tasks/11-compose-e2e.md` | 9 | Compose entries, e2e tests, golden-set determinism |

## Coverage (design to task)
| Requirement | Tasks |
|---|---|
| REQ-FLOW-001 | 3, 4, 8, 11 |
| REQ-FLOW-002 | 3, 8, 11 |
| REQ-FLOW-003 | 4, 11 |
| REQ-FLOW-004 | 4, 6, 8 |
| REQ-FLOW-005 | 4, 8 |
| REQ-FLOW-006 | 3, 4, 8 |
| REQ-FLOW-007 | 4, 7 |
| REQ-FLOW-008 | 4, 8 |
| REQ-FLOW-009 | 4, 11 |
| REQ-FLOW-010 | 4, 6 |
| REQ-FLOW-011 | 5, 6 (the call from the OCR job creation is `ocr` task 10) |
| REQ-FLOW-012 | 5, 6 |
| REQ-FLOW-013 | 6, 11 |
| REQ-FLOW-014 | 11 |
| REQ-FLOW-015 | 4, 5, 8 |
| REQ-FLOW-016 | 8 |
| REQ-FLOW-017 | 4, 6 |
| REQ-FLOW-018 | 11 |
| REQ-FLOW-019 | 4, 11 |
| REQ-FLOW-020 | 4, 8 |
| REQ-FLOW-021 | 3, 5 |
| REQ-FLOW-022 | 5 |
| REQ-FLOW-023 | 10 |

| Operation | Tasks |
|---|---|
| `listNodeContractVersions` | 4, 8, 11 |
| `createNodeContractVersion` | 4, 8, 11 |
| `getNodeContractVersion` | 4, 8, 11 |
| `createNodeContractDecision` | 4, 8, 11 |
| `listFlowVersions` | 4, 8, 11 |
| `createFlowVersion` | 4, 8, 11 |
| `getFlowVersion` | 4, 8, 11 |
| `createFlowDecision` | 4, 8, 11 |
| `getFlowRun` | 5, 8, 11 |

## Cross-domain references
Requirements of `ocr` that `flows` makes configurable or runs; the node code is in `ocr`:
| Requirement | Where it is covered |
|---|---|
| REQ-OCR-011 (resolution thresholds) | values in the `captureCheck` contract (`flows` 03 bounds, 06 bootstrap defaults); behavior in `ocr` 09 |
| REQ-OCR-013 (portrait rule) | `requirePortrait` in the `captureCheck` contract (`flows` 03, 06); behavior in `ocr` 09 |
| REQ-OCR-016 (images unchanged) | the `imageFingerprint` node is mandatory in the tail (`flows` 03 composition rule 5); node in `ocr` 09 |
| REQ-OCR-018 (PDF/A) | `pdfaLevel` in the `ocr` contract and the mandatory `pdfaValidate` node (`flows` 03, 06); nodes in `ocr` 09 |
| REQ-OCR-019 (output antivirus) | the mandatory `antivirusScan` node (`flows` 03); node in `ocr` 09 |
| REQ-OCR-029 (flow pinned at creation) | `PinActiveFlow` and `StartFlowRun` (`flows` 05); the call and `OCR-503-003` are in `ocr` 10 |

## Technical decisions (not visible in the contract)
1. **Dependency direction between domains.** `flows` is the base. It defines `NodeKind`, the contracts, the composition and bounds rules (pure Python), the port `NodeRunner` and the service `RunFlow` that executes a flow (head, then `modeRouter`, then the branch of the mode, then tail) with a `RunContext` that carries the job, the paths, the mode and the results of the nodes already run. `ocr`, `vision` and `extraction` implement their `NodeRunner`s and import only `src.domains.flows`; they never import each other. What `extraction` needs from `vision` (the regions) arrives in the `RunContext`. `flows` imports none of them. Enforced by import-linter contracts added by the first task of each domain: `flows` does not import the others, the node domains are independent, and so are their `repositories` and `adapters` packages.
2. **Failure policy is applied by the engine, not by the node.** A `NodeRunner` returns a `NodeResult` with `ok` false and reasons; the engine reads the `on_failure` of the contract (`reject`, `fail`, `flag`) and decides the step outcome and whether the job goes on. A runner never raises for an expected failure; it raises `NodeFailure` only for an unexpected one, which the engine records as a `processingError` reason under the same policy. A node timeout (`timeoutSeconds` of the contract, `asyncio.timeout`) gives reason `timeout`.
3. **Runners keep their domain vocabulary out of `flows`.** Reasons travel as `StepReason(code: str, pages: tuple[int, ...])`; the `ocr` domain maps the code strings to its `ReasonCode`. Page facts are not passed between nodes (`captureCheck` inspects the pages again; the cost is small next to the OCR).
4. **Steps and manifest.** `flow_runs` is created with the OCR job (before the job row: no foreign key, so a failed job insert leaves at most a harmless run row with hashes). `flow_run_steps` holds one row per node of the pinned flow in a fixed `position` (head, branch `normalized`, branch `oldHandwriting`, tail); a node that did not run is written `skipped` when the flow ends. The input hash of a step is the job input hash until a node writes the output, the output hash afterwards; the output is hashed once.
5. **Idempotency of the four `POST`s** lives in columns of the tables they write (`idempotency_key`, `request_sha256`, unique with the author or decider), not in a table of its own; a replay answers the stored resource.
6. **Canonical JSON** for every `content_sha256` and `result_sha256`: `json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")`. The migration that creates the bootstrap flow carries its own frozen copy of the same three lines (a migration never changes after release and must not import `src`, `migrations.md` rule 1); a unit test recomputes every bootstrap hash with the code's function and compares it with the one the migration stores, so the two can never drift apart.
7. **Model store.** `APP_MODEL_DIR` is read-only. A weights file is `<sha256>` plus its extension (`.pt`, `.mlmodel`, `.gguf`, any); a prompt file is `<sha256>.txt`. The store answers "is there a file whose name starts with this SHA-256 and whose content hashes to it" (REQ-FLOW-007); it hashes the file when it checks, never trusting the name alone.
8. **Deviation from `jobs.md`** is inherited from `ocr` (in-process workers); nothing new here.
9. **One e2e suite per fresh stack.** The suites of `flows`, `vision` and `extraction` approve new flow versions, and a superseded version never returns. Each domain's e2e folder therefore runs on its own `docker compose up -d --wait` ... `docker compose down -v` cycle (the acceptance commands and `.github/workflows/ci.yml` do this); a suite may not assume that another suite has or has not run.
10. **The nodes that own their timeout** (`vision`, `extraction`) enforce `timeoutSeconds` themselves to record a `timeout` result; the engine's own `asyncio.timeout` is `timeoutSeconds` plus a grace (`RunFlow.grace_seconds`, from `APP_FLOWS_NODE_GRACE_SECONDS`, default 5 s).
11. **Timeouts are never literals in `src/`.** `check_rules.py` (`HARDCODED_TIMEOUT`) fails any `timeout*=<number>`, `asyncio.timeout(<number>)` or `anyio.fail_after(<number>)` outside `src/core/settings.py`. Every timeout of `flows`, `vision`, `extraction` and `ocr` comes from the node contract (`timeoutSeconds`) or from a setting; the tasks name which.
12. **Python 3.13 locally too.** `.python-version` (`3.13`, task 1) keeps the local `.venv` on the interpreter of the image.

## Open questions
None. The decisions of the design are followed as written; the items the design leaves to the owner are in `specs/design/flows/dependencies.md` (follow-ups).

## Final check (after the last task)
`uv run ruff check . && uv run ruff format --check . && uv run mypy src && uv run lint-imports && uv run pytest tests/unit && uv run pytest tests/integration -m integration && uv run python scripts/check_design.py --require-approved && uv run python scripts/check_traceability.py && uv run python scripts/check_rules.py`, then the e2e suite against `docker compose up -d --wait` (task 11).
