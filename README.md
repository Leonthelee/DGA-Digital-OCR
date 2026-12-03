# DGA Digital OCR

Service that adds a searchable Spanish text layer (OCR) to scanned PDFs **without changing their images**, after checking the capture specifications of the DGA digitization procedure (resolution, color mode, orientation), and hands back a PDF/A-2b for human quality control and the advanced electronic signature (FEA) of the Ministro de Fe.

Built with SDD: the design spec rules (`specs/design/ocr/`, approved), the implementation spec derives from it (`specs/implementation/ocr/`), and the code is verified against both.

## How it works

```
POST /ocr/v1/jobs           202 + jobId     hash check, ClamAV, PDF checks (encrypted, signed, pages)
GET  /ocr/v1/jobs/{jobId}   state           queued → running → completed | rejected | failed
GET  /ocr/v1/jobs/{jobId}/results           the PDF/A, with its SHA-256 in Repr-Digest
```

A worker runs each job: capture checks on the main image of every page (300 dpi, or 600 with `fineDetail`; 8-bit gray or 24-bit RGB; portrait), OCR with OCRmyPDF and Tesseract in Spanish, PDF/A-2b without Ghostscript, proof that the image streams are byte-identical, veraPDF validation and a ClamAV scan of the output.

## Run it locally

Requires Docker and `uv`.

```bash
uv sync
uv export --no-dev --no-hashes -o requirements.txt
docker compose up -d --wait --build
uv run pytest tests/e2e -m e2e -q     # also creates the schema with Alembic
```

Swagger at `http://localhost:8006/ocr/v1/docs`. Stop with `docker compose down -v`.

## Checks

```bash
uv run ruff check . && uv run ruff format --check . && uv run mypy src && uv run lint-imports
uv run pytest tests/unit tests/integration -m "not ocr_tools"      # integration starts Postgres (testcontainers)
docker build --target test -t dga-ocr:test . && docker run --rm dga-ocr:test   # OCR and veraPDF tests
uv run python scripts/check_design.py --require-approved && uv run python scripts/check_traceability.py && uv run python scripts/check_rules.py
```

## Before production

See the follow-ups in `specs/design/ocr/dependencies.md`: who checks the scopes (no BFF today), licenses of the OCR programs, which system sends the scans, the SNIA editor, deployment manifests and recalibrating the limits with real scans.
