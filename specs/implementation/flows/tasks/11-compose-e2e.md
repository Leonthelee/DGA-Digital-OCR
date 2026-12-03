# Task 11: local stack entries, e2e tests and golden-set determinism

**Depends on:** 9, and, for the manifest and golden-set tests, `ocr` task 10. **Requirements:** REQ-FLOW-001 to REQ-FLOW-003, REQ-FLOW-009, REQ-FLOW-013, REQ-FLOW-014, REQ-FLOW-018, REQ-FLOW-019. **Operations:** all nine.

`docker-compose.yml` is one file for all domains. Run this task after `ocr` task 10; the services that `vision` and `extraction` add are their own tasks (`vision` 09, `extraction` 11). What `flows` adds to the stack (`specs/design/flows/local-environment.md`):

## Files
- `docker-compose.yml`:
  - `app` environment: add `APP_FLOWS_OCR_FLOW_ID: ocrStandard` and `APP_MODEL_DIR: /models`; remove `APP_OCR_LANGUAGE` and `APP_OCR_PDFA_LEVEL` (`ocr` task 10 removed the settings).
  - `app` volumes: `./tests/fixtures/vision/models:/models:ro` (the read-only model store; the folder exists from `vision` task 6, create it empty with a `.gitkeep` here if it does not).
  - Services, ports, `depends_on` and healthchecks otherwise as they are: the design lists the same three services (`app`, `postgres`, `clamav`). `check_rules.py` compares the file with the four `local-environment.md` files.
- `tests/e2e/flows/test_contracts.py` (marker `e2e`, against `http://localhost:8006`, tokens minted by `make_token` for `author`, `approver`, `owner`, `stranger`): the smoke checks of `local-environment.md` and one test per documented error:
  | Test | Expectation | REQ |
  |---|---|---|
  | bootstrap | `GET /flows/v1/flows/ocrStandard/versions/1.0.0` → 200, state `active`, `author` `migration`, `decision.decidedBy` `reviewer`, nodes as REQ-FLOW-013 | REQ-FLOW-013 |
  | propose and decide | `author` proposes `captureCheck` 1.1.0 with `minDpi` 400 → 201 `draft`, `Location`, `onFailure` `reject`; `author` approving → 409 `FLOW-409-002`; `approver` approving → `approved`; approving again → 409 `FLOW-409-003` | REQ-FLOW-001, REQ-FLOW-009 |
  | versions | a version equal to or lower than the latest → 409 `FLOW-409-001`; another kind for an existing node id → 422 `FLOW-422-001` | REQ-FLOW-003, REQ-FLOW-001 |
  | params | `minDpi` 299, an unknown key, a missing key → 422 `FLOW-422-002` with the pointers | REQ-FLOW-002 |
  | retire | retire an `approved` unused version by `approver` → `retired`; a flow that references it → 422 `FLOW-422-003`; the version the active flow uses → 409 `FLOW-409-006`; a draft → 409 `FLOW-409-003` | REQ-FLOW-019 |
  | flow | propose `ocrStandard` 1.0.1 using `captureCheck` 1.1.0, approve it with the other identity → `active`, 1.0.0 `superseded`; the next job pins 1.0.1. A superseded version never returns, so this test lives in its own file `tests/e2e/flows/test_zz_flow_change.py`, runs last, and every other e2e suite reads the active version of `ocrStandard` instead of assuming `1.0.0` (a fresh stack per run: `docker compose down -v`) | REQ-FLOW-010, REQ-FLOW-011 |
  | the other errors | 401 (no token, token without `sub`), 404 `FLOW-404-002`, 415, 400, `FLOW-422-004` is covered in `vision` task 9 (needs a contract with weights) | REQ-FLOW-015, REQ-FLOW-016 |
  | contract of `ocr` unchanged | the existing `tests/e2e/ocr/test_jobs.py` passes against the new stack without edits except the new `mode` field | REQ-FLOW-018 |
- `tests/e2e/flows/test_runs.py`: an OCR job as `owner` on the 300 dpi gray scan → `GET /flows/v1/runs/{jobId}` shows `ocrStandard` 1.0.0, the `flowContentSha256` equal to the flow's `contentSha256`, one step per node with `skipped` for the unused branch, hashes present on `ocr` (`outputSha256`) and on the tail; `stranger` and a non-UUID → 404 `FLOW-404-001` (REQ-FLOW-012, REQ-FLOW-015); a job sent with `mode` `oldHandwriting` on the bootstrap flow (`allowCallerMode` true, both branches equal) runs and the manifest keeps `requestedMode` `oldHandwriting` and `mode` `oldHandwriting`, `modeDecidedBy` `caller` (REQ-FLOW-022); a job pinned before a flow change keeps its version after it (REQ-FLOW-011).
- `tests/e2e/flows/test_golden_set.py`: the golden set is the PDFs of `tests/fixtures/ocr/pdfs.py` that complete (300 dpi gray scan, RGB scan, page with a table, text-only page, 600 dpi with `fineDetail`); each is processed twice with the same flow version; for every step whose kind is not `visionLayout`, `htr` or `aiAnalysis` the `resultSha256` and `outputSha256` are equal between the two runs, and the `mode` is the same. `@pytest.mark.req("REQ-FLOW-014")`.

- `.github/workflows/ci.yml`: replace the single e2e step by one step per domain folder (`tests/e2e/ocr`, `tests/e2e/flows`, later `vision` and `extraction`), each on its own `docker compose up -d --wait` and `docker compose down -v` (flows index, decision 9); `scripts/check_rules.py` reads this file.

## Acceptance
`docker compose config -q && uv run python scripts/check_rules.py`, then `docker compose up -d --wait && uv run pytest tests/e2e/flows -m e2e -q && docker compose down -v`.
