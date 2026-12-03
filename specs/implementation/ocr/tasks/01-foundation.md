# Task 1: foundation

**Depends on:** none. **Requirements:** none directly; enables all.

## Goal
The project builds the `ocr` service, not the template: project metadata, dependencies, settings and a container image that has the OCR programs.

## Files
- `pyproject.toml`: name `dga-digital-ocr`; add `pikepdf>=9`, `ocrmypdf>=16`, `pillow>=10.4`; drop `pyodbc`, `pymongo` (no SQL Server or Mongo here); add an import-linter rule: `pikepdf`, `ocrmypdf`, `PIL` only from `src.repositories`.
- `.claude/rules/dependencies.md`: rows for `pikepdf`, `ocrmypdf`, `pillow` (imported only in `repositories/`).
- `src/core/settings.py`: remove the `documents` settings (Alfresco, uploads, moves, downloads, Mongo, SQL Server). Add, with the defaults of `specs/design/ocr/dependencies.md` decision 12:
  `ocr_work_dir`, `ocr_language` (`spa`), `ocr_pdfa_level` (`2b`), `ocr_max_file_bytes`, `ocr_max_pages`, `ocr_max_running_jobs`, `ocr_job_timeout_seconds`, `ocr_result_ttl_seconds`, `ocr_idempotency_ttl_seconds`, `ocr_poll_interval_seconds` (1), `ocr_engine_threads` (2), `ocr_sweep_interval_seconds` (300), `verapdf_command` (`verapdf`), `ocrmypdf_command` (`ocrmypdf`). Keep ClamAV, Postgres, resilience, observability and `retry_after_seconds`.
- `.env.example`: one line per setting.
- `Dockerfile`: public `python:3.13-slim-bookworm` base by default; apt `tesseract-ocr tesseract-ocr-spa ghostscript` plus a Java runtime and veraPDF CLI installed from its official release; `TMPDIR` under the work folder; non-root user `10001`.
- `release.ini`: `version:0.1.0`.

## Acceptance
`uv lock && uv sync && uv run python -c "from src.core.settings import get_settings; print(get_settings().ocr_max_pages)"` prints `1000`.
