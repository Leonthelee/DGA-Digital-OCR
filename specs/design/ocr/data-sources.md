# Data sources: ocr

| Source | Technology | What it holds / what we do | Notes |
|---|---|---|---|
| Job registry | Postgres | Table `ocr_jobs` (one row per job: the attributes of `OcrJob` in `model.md`) and `ocr_job_reasons` (one row per reason, with its pages). Read and write. | Chosen by the owner on 2026-12-02 over an in-memory registry, so jobs survive a restart and the trail can be audited (`dependencies.md`, decision 10). The job files live on the disk of one pod, so the service runs as a single replica unless the work folder becomes a shared volume. Schema by Alembic in `migrations/`. Rows hold no file content, file name or recognized text. Rows are not deleted until the Tabla de Retención Documental sets a period (`dependencies.md`, decision 15). |

**Job files (not a data source).** The input and output PDFs are written to temporary disk under `APP_OCR_WORK_DIR/{jobId}/` and deleted as REQ-OCR-027 says. In the cluster the folder is a volume with a size limit. Needed disk is about (queued plus running jobs) x (maximum file size) x 2.

The antivirus (ClamAV), the OCR engine and the PDF/A validator are external programs, not data sources: see `dependencies.md`.
