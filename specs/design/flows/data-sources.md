# Data sources: flows

| Source | Technology | What it holds / what we do | Notes |
|---|---|---|---|
| Contract registry | Postgres | Tables `node_contract_versions`, `flow_versions`, `flow_version_nodes` and `contract_decisions`. Read and write; rows are inserted; `state` changes only by a recorded decision (`draft` to `approved` or `rejected`, `approved` to `retired`, `active` to `superseded`). | Same database as the OCR job registry (`ocr/data-sources.md`). Schema by Alembic in `migrations/`; the first migration creates the bootstrap flow (REQ-FLOW-013). Rows are never deleted (REQ-FLOW-017) until the Tabla de Retención Documental sets a period. |
| Run manifests | Postgres | Tables `flow_runs` (one per OCR job, created with the job) and `flow_run_steps` (one per node that started). | Hashes, versions, outcomes and times only. Kept as long as the OCR job row. |

**Model store (not a data source).** Weight files live in `APP_MODEL_DIR`, a read-only volume, named by their SHA-256: weights of `visionLayout` and `htr`, the language model of `aiAnalysis` and its prompt files. The service only reads them; people add them after training or review (`vision`, `extraction`).
