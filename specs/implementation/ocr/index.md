# Implementation spec: ocr

Entry point. Generated from `specs/design/ocr/` (approved 2026-12-03, with change 3 of `specs/design/CHANGELOG.md` applied); regenerate it, never edit it by hand.
Layout chosen for: Claude Sonnet implementing inline. Tasks are grouped by capability (one layer or one adapter each), because the implementer can hold a whole layer at once. Tasks 1 to 8 were implemented before change 3 and are kept as written; tasks 9 and 10 apply change 3.

## How to use this spec
1. Execute the tasks in the order below; each is self-contained. Tasks 9 and 10 belong to the cross-domain order of `specs/implementation/flows/index.md` ("Global order across domains"): task 9 needs `flows` 01 to 09 and `extraction` 01 to 08 done, task 10 needs task 9.
2. Do not touch files a task does not list.
3. A task is done only when its acceptance command passes.
4. Rules that apply to every task: `.claude/rules/`.

## Tasks
| # | Task | Depends on | Delivers |
|---|---|---|---|
| 1 | `tasks/01-foundation.md` | none | Dependencies, settings, image with the OCR programs |
| 2 | `tasks/02-domain-model.md` | 1 | Models, error catalog, ports, capture rules |
| 3 | `tasks/03-services.md` | 2 | Use cases: create, read, result, process, housekeeping |
| 4 | `tasks/04-postgres-registry.md` | 2 | Job registry on Postgres, Alembic migration |
| 5 | `tasks/05-pdf-tools.md` | 2 | Work files, PDF inspector, OCR engine, PDF/A, validator, antivirus |
| 6 | `tasks/06-http-adapter.md` | 3 | Router, schemas, request guard |
| 7 | `tasks/07-wiring.md` | 3, 4, 5, 6 | Container, application, workers, readiness |
| 8 | `tasks/08-compose-e2e.md` | 7 | `docker-compose.yml`, e2e tests, CI |
| 9 | `tasks/09-flow-nodes.md` | 8, `flows` 09, `extraction` 08 | OCR nodes as `NodeRunner`s, thresholds from contracts, `ProcessNextJob` on the flow engine, extraction stored before `completed` |
| 10 | `tasks/10-flow-pinning-and-mode.md` | 9, `flows` 06 | Flow pinned at creation, `mode`, `requested_mode`, `OCR-503-003`, language from the flow, index drift fixed |
| 11 | `tasks/11-hardening.md` | 8 | ClamAV stream closed cleanly; image fingerprint includes `/SMask` and `/Mask` (any time after task 8) |

## Coverage (design to task)
| Requirement | Tasks |
|---|---|
| REQ-OCR-001 | 3, 6, 8, 10 |
| REQ-OCR-002 | 3, 5 |
| REQ-OCR-003 | 3, 5 |
| REQ-OCR-004 | 3, 5 |
| REQ-OCR-005 | 3, 5 |
| REQ-OCR-006 | 3, 6 |
| REQ-OCR-007 | 3, 5 |
| REQ-OCR-008 | 3, 5, 11 |
| REQ-OCR-009 | 3, 4, 10 |
| REQ-OCR-010 | 6, 10 |
| REQ-OCR-011 | 2, 5, 9 |
| REQ-OCR-012 | 2, 5, 9 |
| REQ-OCR-013 | 2, 5, 9 |
| REQ-OCR-014 | 2, 5, 9 |
| REQ-OCR-015 | 5, 8, 9, 10 |
| REQ-OCR-016 | 3, 5, 9, 11 |
| REQ-OCR-017 | 5 |
| REQ-OCR-018 | 3, 5, 9, 10 |
| REQ-OCR-019 | 3, 9 |
| REQ-OCR-020 | 3, 6 |
| REQ-OCR-021 | 3, 6 |
| REQ-OCR-022 | 3, 6 |
| REQ-OCR-023 | 3, 6 |
| REQ-OCR-024 | 6 |
| REQ-OCR-025 | 3, 7 |
| REQ-OCR-026 | 3 |
| REQ-OCR-027 | 3, 4, 5 |
| REQ-OCR-028 | 3 |
| REQ-OCR-029 | 10 |
| REQ-OCR-030 | 9 (the end-to-end proof is `extraction` 11) |

| Operation | Tasks |
|---|---|
| `createOcrJob` | 3, 6, 8, 10 |
| `getOcrJob` | 3, 6, 8 |
| `getOcrJobResult` | 3, 6, 8 |

## Cross-domain references
Requirements of other domains that this domain's tasks help to cover:
| Requirement | Where it is covered | Role of this domain |
|---|---|---|
| REQ-EXT-009 (the record is stored before the job is `completed`) | `extraction` 03 (`StoreExtraction`), 05 (Mongo), 11 (e2e); here `tasks/09-flow-nodes.md` | `ProcessNextJob` calls the `ExtractionRecorder` port after the flow ends `completed` and before `finish`; a failure ends the job `failed` with `processingError` |

## Technical decisions (not visible in the contract)
1. **OCR without touching images.** `ocrmypdf --output-type pdfa-2 --pdfa-backend internal --optimize 0 --skip-text -l spa` grafts a text layer and keeps the original image streams. Ghostscript is used by OCRmyPDF only to rasterize pages for Tesseract, never to write the output.
2. **PDF/A-2b without Ghostscript.** OCRmyPDF 17's `internal` PDF/A backend adds the PDF/A declarations with pikepdf and passes images through; a file its own validator does not approve ends with exit code 10, mapped to `pdfaValidationFailed`. veraPDF then validates the output independently (REQ-OCR-018). Ghostscript's PDF/A conversion is never used because it may transcode images (REQ-OCR-016).
3. **Images proven unchanged.** For every page, the multiset of SHA-256 of the raw bytes of its image streams must be equal in input and output; otherwise the job fails with `processingError` (REQ-OCR-016). Since task 9 this is the `imageFingerprint` node.
4. **Capture facts from OCRmyPDF.** `ocrmypdf.pdfinfo.PdfInfo` gives per image the effective dpi (from the transformation matrix), bits per component and color components. The largest image of a page is the one with the largest drawn area (decision 14).
5. **Queue in Postgres.** Workers claim jobs with `SELECT ... FOR UPDATE SKIP LOCKED`. `APP_OCR_MAX_RUNNING_JOBS` worker tasks run in the application process (REQ-OCR-025). A new job wakes the workers; they also poll every `APP_OCR_POLL_INTERVAL_SECONDS`.
6. **Restart.** At startup the work folder is emptied (REQ-OCR-027), so jobs left `queued` or `running` lose their files and end `failed` with `processingError`.
7. **Programs run as subprocesses** with a deadline; on timeout the process group is killed and the job ends `failed` with `timeout` (REQ-OCR-026).
8. **New dependencies** (`pikepdf`, `ocrmypdf`, `pillow`): imported only in `src/repositories/ocr/`. Recorded in `.claude/rules/dependencies.md`.
9. **Deviation from `jobs.md`.** The rule sends queue work to NATS JetStream and forbids database polling tables. The owner chose Postgres as the job registry (decision 10) and there is no NATS in this service, so the queue is the registry itself: in-process workers claim rows with `SKIP LOCKED`, woken by an in-process signal and a 1 s poll. Valid for one replica; revisit with NATS if the service needs several.
10. **Startup.** The work folder is emptied before the first request is accepted; jobs a previous process left `queued` or `running` (created before this start) end `failed` with `processingError`. Jobs created by this process are never touched, even if the registry becomes reachable after the first requests.
11. **`Idempotency-Key` is required** (a UUID), as the shared DGA parameter the contract references (design CHANGELOG, change 2).
12. **Pages with fonts that are not embedded** (a digital page, not a scan) cannot become PDF/A without Ghostscript, which is never used (REQ-OCR-016): such a job ends `failed` with `pdfaValidationFailed`.
13. **The job runs as a flow (change 3).** `ProcessNextJob` no longer holds the sequence: it builds a `RunContext` and calls `RunFlow` of `flows` with the version pinned at creation. The six OCR steps (`pdfInspect`, `captureCheck`, `ocr`, `imageFingerprint`, `pdfaValidate`, `antivirusScan`) are `NodeRunner`s in `src/domains/ocr/nodes/`; `ocr` imports only `src.domains.flows` (and never `vision` or `extraction`). The values that were constants or settings now come from the node contracts with the same defaults: `captureCheck` (`minDpi` 300, `fineDetailMinDpi` 600, color modes, `requirePortrait`, tolerance 1 %) into `judge_capture`, `ocr` (`language`, `pdfaLevel`) into the engine and, through the `ocr` step, into the PDF/A validator. `APP_OCR_LANGUAGE` and `APP_OCR_PDFA_LEVEL` are removed (settings, `.env.example`, compose). The bootstrap flow of `flows` (REQ-FLOW-013) makes jobs behave exactly as before.
14. **Language of a job** is read, when the job is created, from the `ocr` node of the pinned flow (first the `normalized` branch), so the `language` of `getOcrJob` needs no new column.
15. **Extraction before `completed` (REQ-OCR-030).** The domain port `ExtractionRecorder` is called by `ProcessNextJob` after the flow ends `completed` and before the job is finished; its implementation is the thin wrapper `repositories/ocr/extraction_recorder.py` that takes the `StoreExtraction` service of `extraction` (the pattern `hexagonal-guide.md` prescribes for another domain of the same repository). A failure ends the job `failed` with `processingError`. The import-linter contracts keep `ocr`, `vision` and `extraction` domains independent; only this wrapper in `repositories/` knows two domains.
16. **The run manifest row is created before the job row** (no foreign key), so a worker that claims the job always finds its run; see decision 4 of `specs/implementation/flows/index.md`.
17. **`OCR-503-003`** (no active flow) is a new code; `OCR-503-002` keeps meaning "registry unavailable".
18. **Timeouts never literal.** Every timeout comes from a contract (`timeoutSeconds` of a node) or from `src/core/settings.py`; `check_rules.py` fails any `timeout=<number>`, `asyncio.timeout(<number>)` or `anyio.fail_after(<number>)` in `src/` outside settings. The nodes of tasks 9 use `OcrLimits.job_timeout_seconds`, never a number.
19. **Index drift fixed.** `ix_ocr_jobs_has_result_completed_at` exists in the first migration but not in the ORM; task 10 adds it to the ORM and a test (`compare_metadata`) keeps ORM and migrations aligned.

## Open questions
None. Follow-ups before production are in `specs/design/ocr/dependencies.md`.

## Final check (after the last task)
`uv run ruff check . && uv run ruff format --check . && uv run mypy src && uv run lint-imports && uv run pytest tests/unit && uv run pytest tests/integration -m integration && uv run python scripts/check_design.py --require-approved && uv run python scripts/check_traceability.py && uv run python scripts/check_rules.py`, then the e2e suite against `docker compose up -d --wait` (task 8, extended by `flows` 11, `vision` 09 and `extraction` 11).
