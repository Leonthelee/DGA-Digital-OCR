# Task 1: foundation

**Depends on:** `flows` 09. **Requirements:** REQ-VIS-017 (no network), enables all.

Rules to read first: `.claude/rules/dependencies.md`, `architecture.md`, `deployment.md`.

## Files
- `pyproject.toml`:
  - `dependencies`: `pypdfium2>=5.15`, `ultralytics>=8.4`, `numpy>=1.26` (the owner verified that ultralytics 8.4.226, torch 2.14.0, torchvision 0.29.2, pypdfium2 5.15.2, pymongo 4.20.2 and kraken 7.2 resolve together on Python 3.13).
  - `[project.optional-dependencies]`: `cpu = ["torch>=2.14", "torchvision>=0.29"]` and `gpu = ["torch>=2.14", "torchvision>=0.29"]`; `[tool.uv.sources]` torch and torchvision each with `[{ index = "pytorch-cpu", extra = "cpu" }, { index = "pytorch-cu126", extra = "gpu" }]`; `[[tool.uv.index]]` entries `pytorch-cpu` (`https://download.pytorch.org/whl/cpu`) and `pytorch-cu126` (`https://download.pytorch.org/whl/cu126`), both `explicit = true`; `[tool.uv] conflicts = [[{ extra = "cpu" }, { extra = "gpu" }]]`; `override-dependencies = ["opencv-python; sys_platform == 'never'", "opencv-python-headless>=4.8"]` so the image carries no GUI libraries.
  - Markers: `vision_tools: needs ultralytics, torch and pypdfium2; runs inside the test image`, `gpu: needs an NVIDIA GPU; skipped elsewhere with a visible reason`.
  - Ruff `banned-api`: `"pandas".msg = "Only a transitive dependency of ultralytics; never imported (dependencies.md)."`.
  - import-linter, new contracts (each lists only modules that exist at this point):
    1. extend `forbidden_modules` of the contract "flows is the base" with `src.domains.vision`;
    2. `type = "independence"`, name "node domains are independent", `modules = ["src.domains.ocr", "src.domains.vision"]` (`extraction` adds itself later);
    3. `type = "independence"`, name "domain repositories are independent", `modules = ["src.repositories.ocr", "src.repositories.flows", "src.repositories.vision"]`;
    4. `type = "independence"`, name "domain adapters are independent", `modules = ["src.adapters.ocr", "src.adapters.flows", "src.adapters.vision"]`;
    5. `type = "forbidden"`, name "only repositories use the vision libraries", `source_modules = ["src.adapters", "src.jobs", "src.infrastructure", "src.core", "src.domains"]`, `forbidden_modules = ["ultralytics", "torch", "torchvision", "pypdfium2", "numpy", "cv2"]`, `allow_indirect_imports = true`.
- `.claude/rules/dependencies.md`: rows `pypdfium2` (renders pages, extracts text; `repositories/`, `training/`), `ultralytics` (YOLO detector, AGPL-3.0: license follow-up in `specs/design/vision/dependencies.md`; `repositories/`, `training/`), `torch`/`torchvision` (CPU build by default; `repositories/`, `training/`), `numpy` (`repositories/`, `training/`). Record the pandas exception with `manage_adr`.
- `Dockerfile`: in `runtime` add `ENV YOLO_OFFLINE=1 CUBLAS_WORKSPACE_CONFIG=:4096:8` and make the documented export command `uv export --no-dev --no-hashes --extra cpu -o requirements.txt`; a new target after `test`, installing the whole CUDA set (the `nvidia-*-cu12` libraries that PyTorch needs, `libcudart.so.12` among them, come as dependencies of the CUDA wheels, so the install must **not** use `--no-deps`):
  ```
  FROM runtime AS gpu
  USER root
  COPY requirements-gpu.txt .
  RUN pip install --no-cache-dir --force-reinstall -r requirements-gpu.txt
  USER 10001
  ```
  `requirements-gpu.txt` is generated beside `requirements.txt` with `uv export --no-dev --no-hashes --extra gpu -o requirements-gpu.txt` (it pins the CUDA 12.6 torch and its `nvidia-*` dependencies; check that the file carries the `--extra-index-url https://download.pytorch.org/whl/cu126` line uv emits for the explicit index, and if it does not, add that flag to the `pip install` line). Both files are build inputs and are git-ignored like `requirements.txt`. Update the comment at the top of the Dockerfile with both export commands. The `.python-version` file (3.13) comes from `flows` task 1. The `test` target also copies `scripts/` and `training/` (needed by the weights script and the training-tool tests; later tasks rely on it).
- `docker-compose.gpu.yml`: override of `app`: `build.target: gpu` and `deploy.resources.reservations.devices: [{driver: nvidia, count: 1, capabilities: [gpu]}]`; a comment says that `extraction` task 11 adds the Ollama replacement of `llm` to this same file. It is the design's way to run the GPU variant (`specs/design/vision/local-environment.md`: `docker compose -f docker-compose.yml -f docker-compose.gpu.yml up -d --wait`); a compose profile cannot change an existing service. Not read by `check_rules.py`.
- `src/core/settings.py`: `vision_device_check: bool = False` (`APP_VISION_DEVICE_CHECK`); `.env.example` line.
- `.gitignore`: `tests/fixtures/vision/models/*` except `.gitkeep`.
- Empty package files: `src/domains/vision/__init__.py`, `src/domains/vision/services/__init__.py`, `src/domains/vision/nodes/__init__.py`, `src/repositories/vision/__init__.py`, `src/adapters/vision/__init__.py`, `src/adapters/vision/http/__init__.py`, `tests/fixtures/vision/__init__.py`, `tests/fixtures/vision/models/.gitkeep`.

## Behavior to verify while doing it
`uv lock && uv sync --extra cpu` must resolve under Python 3.13 (the `.python-version` of `flows` task 1) and keep `requires-python = ">=3.12"` satisfiable; `docker build --target runtime .` must install the four libraries on `python:3.13-slim-bookworm` (the owner verified that they resolve there; this only confirms it in the image). If the CUDA 12.6 wheels of the pinned torch are not published, move `pytorch-cu126` to the nearest published CUDA 12 index and say so in the PR description.

## Tests
`tests/unit/test_vision_settings.py`: `vision_device_check` defaults to `False`, `APP_VISION_DEVICE_CHECK=true` turns it on. The import contracts are verified by the acceptance command (`lint-imports`).

## Acceptance
`uv lock && uv sync --extra cpu && uv run lint-imports && uv run pytest tests/unit/test_vision_settings.py -q && docker build --target runtime -t dga-ocr:dev .`, then `uv export --no-dev --no-hashes --extra gpu -o requirements-gpu.txt` and check that it lists the `nvidia-*` CUDA libraries (`grep -c nvidia requirements-gpu.txt` is not 0).
