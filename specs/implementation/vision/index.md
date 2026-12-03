# Implementation spec: vision

Entry point. Generated from `specs/design/vision/` (approved 2026-12-03); regenerate it, never edit it by hand.
Layout chosen for: Claude Sonnet implementing inline. One task per layer or capability, with signatures, behavior, error codes, tests with their `REQ-*` marker and an executable acceptance command.

## How to use this spec
1. Execute the tasks in the order below; each is self-contained. `vision` needs `flows` 01 to 09 done first (it implements a `NodeRunner` of `flows`); see "Global order across domains" in `specs/implementation/flows/index.md`.
2. Do not touch files a task does not list.
3. A task is done only when its acceptance command passes.
4. Rules that apply to every task: `.claude/rules/` (read the rule file of the area before editing it).
5. JSON names, enums and schemas of the HTTP API are exactly those of `specs/design/vision/openapi.yaml`.

## Tasks
| # | Task | Depends on | Delivers | Global step |
|---|---|---|---|---|
| 1 | `tasks/01-foundation.md` | `flows` 09 | Libraries, CPU and GPU image targets, markers, import contracts, settings | 2 |
| 2 | `tasks/02-domain-model.md` | 1 | Models, errors, ports, region rules, review flags | 2 |
| 3 | `tasks/03-node-and-read-service.md` | 2 | `VisionLayoutNode` and `GetVisionAnnotations` | 2 |
| 4 | `tasks/04-detector-and-renderer.md` | 2 | pypdfium2 renderer, Ultralytics detector, weights check, device check | 2 |
| 5 | `tasks/05-postgres-annotations.md` | 2 | Annotation repository, migration `202612030300` | 2 |
| 6 | `tasks/06-test-weights.md` | 4 | Deterministic test weights and synthetic pages | 2 |
| 7 | `tasks/07-http-adapter.md` | 3 | Router, schemas, request guard | 2 |
| 8 | `tasks/08-wiring.md` | 4, 5, 7, `ocr` 10 | Runner registered in the engine, domain registered, device check at startup | 6 |
| 9 | `tasks/09-compose-e2e.md` | 6, 8 | Compose, seed through the API, e2e, golden set, GPU tests | 8 |
| 10 | `tasks/10-training-tools.md` | 4 | `training/vision/`: export, split, evaluation | 8 |

## Coverage (design to task)
| Requirement | Tasks |
|---|---|
| REQ-VIS-001 | 3, 4, 9 |
| REQ-VIS-002 | 3, 9 |
| REQ-VIS-003 | 2, 4 |
| REQ-VIS-004 | 2 |
| REQ-VIS-005 | 4 |
| REQ-VIS-006 | 4, 9 |
| REQ-VIS-007 | 3, 9 |
| REQ-VIS-008 | 4, 6, 9 |
| REQ-VIS-009 | 9 |
| REQ-VIS-010 | 3, 5, 7, 9 |
| REQ-VIS-011 | 3, 7 |
| REQ-VIS-012 | 7 |
| REQ-VIS-013 | 3, 4 |
| REQ-VIS-014 | 10 |
| REQ-VIS-015 | 10 |
| REQ-VIS-016 | 10 |
| REQ-VIS-017 | 4, 10 |

| Operation | Tasks |
|---|---|
| `getVisionAnnotations` | 3, 5, 7, 9 |

## Technical decisions (not visible in the contract)
1. **Dependency direction.** `vision` imports only `src.domains.flows`; it never imports `ocr` or `extraction` (`flows` index, decision 1). It learns the job owner and whether the job's flow has the node from the flows run manifest (`RunRepository`) and the registry (`ContractRegistry`), both ports of `flows`.
2. **Heavy libraries only in `src/repositories/vision/` and `training/`**: `ultralytics`, `torch`, `torchvision`, `pypdfium2`. Enforced by import-linter (task 1). `ultralytics` brings `pandas` as a transitive dependency; the application never imports it (ruff bans `pandas`), recorded with `manage_adr` as the exception `dependencies.md` asks for.
3. **One image for CPU and GPU, two targets.** The default `runtime` target installs the CPU build of PyTorch (`uv export --extra cpu`; the lightest option that runs the detector: about 200 MB of wheel against about 2.5 GB of CUDA libraries) and `opencv-python-headless` (no GUI libraries), enough for the tests with synthetic weights. A new Dockerfile target `gpu` starts from `runtime` and replaces torch and torchvision with the CUDA 12.6 wheels. `pyproject.toml` declares two mutually exclusive extras, `cpu` and `gpu`, each selecting the PyTorch index through `[tool.uv.sources]` (the pattern uv documents for PyTorch), plus `conflicts`. Developers on Windows or macOS run `uv sync` (the default PyPI build is already CPU).
4. **No network at run time (REQ-VIS-017).** Ultralytics settings are set so nothing downloads: no pretrained weights (models are built from `yolov8n.yaml` and loaded from `APP_MODEL_DIR`), `plots=False`, `amp=False`, `YOLO_OFFLINE=1` in the image environment, and `tests/network_guard.py` blocks sockets in unit tests.
5. **Determinism (REQ-VIS-008).** Before every run the node sets `torch.manual_seed(seed)`, `random.seed`, NumPy seed from the contract and `torch.use_deterministic_algorithms(True)`; `CUBLAS_WORKSPACE_CONFIG=:4096:8` is set in the image `ENV` (the code never writes `os.environ`). Inference runs with batch size 1, one page at a time, `half=False`.
6. **Pages are rendered one at a time** as RGB bytes and dropped after detection; no image reaches disk, logs or the database (REQ-VIS-013).
7. **Timeout.** The node enforces its contract `timeoutSeconds` itself so it can store `failed` with `timeout` (the engine allows a grace period, `flows` index, decision 10).
8. **GPU variant.** `docker-compose.gpu.yml` (an override file, `docker compose -f docker-compose.yml -f docker-compose.gpu.yml up -d --wait`) builds the `gpu` target for `app` and reserves the NVIDIA device. See open question 1.
9. **Test weights** come from `scripts/build_vision_test_weights.py` (a tiny YOLO trained from scratch on synthetic pages with fixed seeds, CPU only), written to `tests/fixtures/vision/models/<sha256>.pt` (git-ignored); only the script and `tests/fixtures/vision/weights.sha256` are committed (design decision 12).
10. **Class names** in a weights file must be the nine names of the design; a detection whose class name is not one of them is dropped and counted in the log (`unknown_class_dropped`).

11. **Timeouts never literal** (`flows` index, decision 11): the node uses the contract's `timeoutSeconds`; nothing in `src/repositories/vision/` carries a numeric timeout.
12. **One PyTorch inference at a time per process, on every device.** `GpuTurn.torch_section` (task 4) serializes seeding and inference for `cpu` as well as `cuda`, because the global seeds are process state; Kraken in `extraction` uses the same lock. Throughput on `cpu` is therefore one page at a time per process; the parallelism of OCR jobs is unaffected (`ocr` workers do other work meanwhile).

## Cross-domain references
Requirements of other domains that the tasks of `vision` help to cover:
| Requirement | Where it is covered |
|---|---|
| REQ-FLOW-007 (approval refused when the weights file is missing) | `flows` 04 and 07; end to end in `vision` 09 (`FLOW-422-004` row) |
| REQ-FLOW-014 (golden set determinism) | `flows` 11; the `visionLayout` tolerance part in `vision` 09 |
| REQ-FLOW-021 (the mode router reads the vision regions) | `flows` 03 and 05; the payload shape is produced in `vision` 02 and 03 |
| REQ-EXT-019 and REQ-VIS-015 (split by file number) | `extraction` 10 reuses the split of `vision` 10 |

## Open questions
1. **GPU profile versus override file.** `specs/design/vision/local-environment.md` and `extraction/local-environment.md` say `docker compose --profile gpu up -d --wait`. A compose profile can only enable extra services; it cannot make the existing `app` service build another target or reserve a GPU, and `check_rules.py` rejects any compose service that is not in a `local-environment.md`. This spec therefore uses an override file (`docker-compose.gpu.yml`, not checked by `check_rules.py`). The owner should either accept this (and the design text becomes "with `-f docker-compose.gpu.yml`") or add a GPU service to the design. Implementers: follow the override file; do not add a service to `docker-compose.yml`.
2. **Bit-for-bit reproducibility of the test weights across machines.** Training on CPU with fixed seeds is deterministic on one machine and image, but PyTorch does not promise the same bytes across CPU architectures. The committed SHA-256 is that of the weights built inside the project's CPU image (task 6 builds and checks it there). If the owner's laptop and the CI runner produce different bytes, the implementer must stop and ask whether to commit the weights file (small, synthetic, no personal data) instead of its hash; decision 12 of the design says hash only.
3. **Python 3.13 and the libraries.** `deployment.md` pins `python:3.13-slim-bookworm`. Task 1 verifies that `ultralytics`, `torch`, `torchvision` and `pypdfium2` install on it; if one does not, stop and ask the owner (the options are a Python 3.12 base image, which changes the deployment rule, or a different library).

## Final check (after the last task)
`uv run ruff check . && uv run ruff format --check . && uv run mypy src && uv run lint-imports && uv run pytest tests/unit && uv run pytest tests/integration -m integration && uv run python scripts/check_design.py --require-approved && uv run python scripts/check_traceability.py && uv run python scripts/check_rules.py`, then the `vision_tools` tests in the test image and the e2e suite `tests/e2e/vision` against a fresh `docker compose up -d --wait` (task 9).
