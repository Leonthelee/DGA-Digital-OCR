# Task 1: foundation

**Depends on:** `flows` 09, `vision` 01. **Requirements:** REQ-EXT-018 (no network), enables all.

Rules to read first: `dependencies.md`, `architecture.md`, `configuration.md`, `data-access.md`.

## Files
- `pyproject.toml`:
  - `dependencies`: `pymongo>=4.20` (native async API, `AsyncMongoClient`; it is an approved library, removed from the project in `ocr` task 1 because no Mongo was used then), `kraken>=7.2,<8` (design decision 12; verified by the owner: 7.2 declares `Requires-Python >=3.10,<3.15` and resolves on Python 3.13 together with ultralytics 8.4.226, torch 2.14.0, torchvision 0.29.2, pypdfium2 5.15.2 and pymongo 4.20.2; use `pymongo>=4.20` and keep the lower bounds of `vision` task 1).
  - Marker: `htr_tools: needs kraken and pypdfium2; runs inside the test image`.
  - import-linter: extend `forbidden_modules` of "flows is the base" with `src.domains.extraction`; add `src.domains.extraction` to the `modules` of "node domains are independent" and `src.repositories.extraction` / `src.adapters.extraction` to the two independence contracts of `vision` task 1; add `kraken` to `forbidden_modules` of "only repositories use the vision libraries" (rename it "only repositories use the heavy model libraries" if you wish, keep one contract); a new contract "httpx only in infrastructure" (`dependencies.md`): `forbidden`, `source_modules = ["src.adapters", "src.repositories", "src.domains", "src.core", "src.jobs"]`, `forbidden_modules = ["httpx"]`, `allow_indirect_imports = true`. Remove nothing.
- `.claude/rules/dependencies.md`: rows `kraken` (HTR engine, Apache-2.0; `repositories/`, `training/`), and note that `httpx` is also used by `infrastructure/datasources/ollama.py`; `pymongo` row stays.
- `src/core/settings.py`: `mongo_url: SecretStr = SecretStr("")` (`APP_MONGO_URL`), `mongo_database: str = "extraction"`, `mongo_pool_size: int = Field(default=10, ge=1)`, `llm_url: str = "http://localhost:11434"` (`APP_LLM_URL`; only the scheme, host and port, no path), `llm_timeout_seconds: float = Field(default=300, gt=0)` (one generation; `resilience.http` covers connect and retries), `extraction_collection` is a constant in the repository, not a setting. `.env.example`: one line per new setting (`APP_MONGO_URL=` empty, never a real value).
- `Dockerfile`: nothing new for `kraken` (it is in the base dependencies); the `gpu` target keeps the CUDA torch of `vision`.
- Empty package files: `src/domains/extraction/__init__.py`, `src/domains/extraction/services/__init__.py`, `src/domains/extraction/nodes/__init__.py`, `src/repositories/extraction/__init__.py`, `src/adapters/extraction/__init__.py`, `src/adapters/extraction/http/__init__.py`, `tests/fixtures/extraction/__init__.py`, `migrations/mongo/__init__.py`, `migrations/mongo/versions/__init__.py`.
- `src/infrastructure/datasources/mongo.py` is task 5; `src/infrastructure/datasources/ollama.py` is task 6.

## Behavior to verify while doing it: the Kraken 7 API
The version resolves on Python 3.13 (design decision 12), so tasks 4 to 7 are not blocked. What remains to verify is the **signatures** of the API the recognizer uses; do not rely on memory:
1. `uv lock` with the `.python-version` of `flows` task 1 resolves `kraken>=7.2,<8` with the `torch` of the `cpu` and `gpu` extras; if a transitive pin conflicts with the `vision` bounds, choose compatible bounds, never drop the extras.
2. In the image (`docker build --target runtime .`) run a short script that prints `inspect.signature` of: `kraken.binarization.nlbin`, `kraken.pageseg.segment`, the current recognition entry point `RecognitionTaskModel` (its module, how it is built from a model file, and how it is called on an image with line bounds), and confirms that `kraken.rpred.mm_rpred` is the deprecated one ("Use `RecognitionTaskModel` instead", removed in Kraken 8) and is **not** used.
3. Put the exact import names and the signatures found in a short comment at the top of `kraken_recognizer.py` (task 6) and write the printed output in this task's PR description. If a piece does not behave as task 6 describes (for example the confidence is exposed per character in a different attribute), adapt the call, not the behavior: verify weights, segment lines, recognize, mean confidence per line.
4. Only if `RecognitionTaskModel` cannot load a model file produced by the training script of task 7, stop and report to the owner; it would be a design question about the HTR engine.

## Tests
`tests/unit/test_extraction_settings.py`: defaults (`mongo_database` `extraction`, `llm_url`), `mongo_url` is a `SecretStr` and never appears in `repr(settings)`. No `REQ` marker (infrastructure).

## Acceptance
`uv lock && uv sync --extra cpu && uv run lint-imports && uv run pytest tests/unit/test_extraction_settings.py -q && docker build --target runtime -t dga-ocr:dev .`
