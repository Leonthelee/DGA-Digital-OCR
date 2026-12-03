# Data sources: extraction

| Source | Technology | What it holds / what we do | Notes |
|---|---|---|---|
| Extraction records | Mongo | Collection `extractions`, one document per completed OCR job, keyed by `job_id` (unique index), with the attributes of `model.md` in `snake_case`. Read and write: inserted once, then only `validation` and `state` are set once. | Chosen by the owner on 2026-12-03 (flows-design-conversation.md §15). A `$jsonSchema` validator on the collection enforces the shape of `schema_version` `1.0`. Authentication required, encryption at rest. A new database of this service with its own user, decided by the owner (`dependencies.md`, decision 9). |

**Model store (not a data source).** The HTR weights, the language model file and the prompt files live in `APP_MODEL_DIR`, named by their SHA-256 (`flows`).

**Language model runtime (not a data source).** A local server of the language model, reachable only from this service (`dependencies.md`).
