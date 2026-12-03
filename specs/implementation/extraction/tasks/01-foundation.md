# Task 1: foundation

**Depends on:** `flows` 09, `vision` 01. **Requirements:** REQ-EXT-018 (no network), enables all.

Rules to read first: `dependencies.md`, `architecture.md`, `configuration.md`, `data-access.md`.

## Files
- `pyproject.toml`:
  - `dependencies`: `pymongo>=4.13` (native async API, `AsyncMongoClient`; it is an approved library, removed from the project in `ocr` task 1 because no Mongo was used then), `kraken` with the lower bound found in "Which Kraken resolves on Python 3.13" below (5.x declares `<3.13`, so the bound is probably `>=6`; verify it).
  - Marker: `htr_tools: needs kraken and pypdfium2; runs inside the test image`.
  - import-linter: extend `forbidden_modules` of "flows is the base" with `src.domains.extraction`; add `src.domains.extraction` to the `modules` of "node domains are independent" and `src.repositories.extraction` / `src.adapters.extraction` to the two independence contracts of `vision` task 1; add `kraken` to `forbidden_modules` of "only repositories use the vision libraries" (rename it "only repositories use the heavy model libraries" if you wish, keep one contract); a new contract "httpx only in infrastructure" (`dependencies.md`): `forbidden`, `source_modules = ["src.adapters", "src.repositories", "src.domains", "src.core", "src.jobs"]`, `forbidden_modules = ["httpx"]`, `allow_indirect_imports = true`. Remove nothing.
- `.claude/rules/dependencies.md`: rows `kraken` (HTR engine, Apache-2.0; `repositories/`, `training/`), and note that `httpx` is also used by `infrastructure/datasources/ollama.py`; `pymongo` row stays.
- `src/core/settings.py`: `mongo_url: SecretStr = SecretStr("")` (`APP_MONGO_URL`), `mongo_database: str = "extraction"`, `mongo_pool_size: int = Field(default=10, ge=1)`, `llm_url: str = "http://localhost:11434"` (`APP_LLM_URL`; only the scheme, host and port, no path), `llm_timeout_seconds: float = Field(default=300, gt=0)` (one generation; `resilience.http` covers connect and retries), `extraction_collection` is a constant in the repository, not a setting. `.env.example`: one line per new setting (`APP_MONGO_URL=` empty, never a real value).
- `Dockerfile`: nothing new for `kraken` (it is in the base dependencies); the `gpu` target keeps the CUDA torch of `vision`.
- Empty package files: `src/domains/extraction/__init__.py`, `src/domains/extraction/services/__init__.py`, `src/domains/extraction/nodes/__init__.py`, `src/repositories/extraction/__init__.py`, `src/adapters/extraction/__init__.py`, `src/adapters/extraction/http/__init__.py`, `tests/fixtures/extraction/__init__.py`, `migrations/mongo/__init__.py`, `migrations/mongo/versions/__init__.py`.
- `src/infrastructure/datasources/mongo.py` is task 5; `src/infrastructure/datasources/ollama.py` is task 6.

## Behavior to verify while doing it: which Kraken resolves on Python 3.13
Do not assume a version. A review reported that Kraken 5.x declares `Requires-Python <3.13` and that 6.x supports 3.13 with possible API changes; check it with the tool, not with memory:
1. With `.python-version` at `3.13` (`flows` task 1), try `uv lock` with `kraken>=6` first, then with `kraken>=5.2`; keep the lowest lower bound that resolves under 3.13 together with `torch` of the `cpu` and `gpu` extras (Kraken pins its own `torch` range: a conflict with the `vision` pins must be resolved by choosing compatible bounds, not by dropping the extras).
2. Write the chosen bound in `pyproject.toml`, and in this task's PR description the version `uv lock` selected.
3. In the image (`docker build --target runtime .`, then `python -c ...`) check that the pieces `KrakenRecognizer` needs exist in that version: loading a recognition model (`kraken.lib.models.load_any`), binarization (`kraken.binarization.nlbin`), line segmentation (`kraken.pageseg.segment` classical or the equivalent of that version) and prediction (`kraken.rpred.rpred`). Record the exact import names in a comment of `kraken_recognizer.py` (task 6) and adapt the task's description of the calls if the version's API differs; the behavior (verify weights, segment lines, recognize, mean confidence per line) does not change.
4. If **no** Kraken version resolves on 3.13, or the pieces above do not exist, stop and report: the index's open question 3 (the owner chooses between a Python 3.12 base image, which changes `deployment.md`, and another HTR engine, which changes the design). Do not continue with tasks 4 to 7 until it is answered.

## Tests
`tests/unit/test_extraction_settings.py`: defaults (`mongo_database` `extraction`, `llm_url`), `mongo_url` is a `SecretStr` and never appears in `repr(settings)`. No `REQ` marker (infrastructure).

## Acceptance
`uv lock && uv sync --extra cpu && uv run lint-imports && uv run pytest tests/unit/test_extraction_settings.py -q && docker build --target runtime -t dga-ocr:dev .`
