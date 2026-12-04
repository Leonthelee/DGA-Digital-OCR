# Local environment: extraction

The same `docker compose` stack as `ocr`, `flows` and `vision`, plus MongoDB and a deterministic stub of the language model. The real HTR model and language model run only with the GPU override file `docker-compose.gpu.yml` on the owner's machine.

## Services
| Service | Image | Role | Covers | Ports | Depends on | Healthcheck |
|---|---|---|---|---|---|---|
| `app` | `build` | The service under test (all domains) | the API itself | `8006:80` | `postgres`, `clamav`, `mongo`, `llm` | `GET /extraction/v1/healthz/liveness` |
| `postgres` | `postgres:16.4` | Job registry, contracts and annotations | the other domains | `5433:5432` | none | `pg_isready -U ocr` |
| `clamav` | `clamav/clamav:1.4` | Antivirus of the OCR flow | the `antivirusScan` node | `3311:3310` | none | `clamdcheck.sh` |
| `llm` | `build` | Deterministic stub of the Ollama API that answers canned proposals keyed by the SHA-256 of the prompt and the text, built from `tests/fixtures/extraction/llm_stub/` | the language model runtime of `aiAnalysis` | `11435:11434` | none | `GET /api/version` |
| `mongo` | `mongo:7.0` | Database of the records, with authentication | Extraction records | `27018:27017` | none | `mongosh --quiet --eval "db.adminCommand('ping')"` |

## Not emulated
- **Language model runtime:** CI and the default stack use the `llm` stub service, so tests do not need a GPU. The real runtime (Ollama with the pinned Mistral model) runs only with `docker-compose.gpu.yml`, which replaces `llm` with Ollama on the NVIDIA GPU.
- **HTR model:** CI uses a tiny model trained deterministically on synthetic handwriting lines by a script, as the vision test weights (`vision/dependencies.md`, decision 12); the real model runs only with `docker-compose.gpu.yml`. If the script does not reproduce the committed SHA-256 in CI, the test weights file itself is committed (synthetic, a few MB, no DGA data; `dependencies.md`, decision 17).

## Environment
| Variable | Value | Notes |
|---|---|---|
| `APP_MONGO_URL` | `mongodb://extraction:extraction@mongo:27017/extraction?authSource=admin` | Obvious local password |
| `APP_LLM_URL` | `http://llm:11434` | The `llm` stub in the default stack; Ollama with `docker-compose.gpu.yml` |
| `APP_MODEL_DIR` | `/models` | Test weights and prompt files |

## Seed data
| Data | Used by | How it is loaded |
|---|---|---|
| `extractions` collection with its unique index and `$jsonSchema` validator | all | A migration step of the e2e setup |
| Synthetic pages with typed text and handwriting, and their expected lines | node tests | Generated under `tests/fixtures/extraction`; no real DGA document |
| `htr` and `aiAnalysis` contracts and flow `ocrStandard` `1.2.0` with both branches | e2e | Proposed and approved through the API by `author` and `approver` |

## Authentication
Unsigned test tokens with `sub`: `owner` (sends documents, as n8n would), `validator` (validates), `stranger`. A token without `sub` checks the 401.

## How to run
```bash
docker compose up -d --wait
# with the GPU and the real models: docker compose -f docker-compose.yml -f docker-compose.gpu.yml up -d --wait
docker compose down -v
```

## Smoke checks
- An OCR job forced to `oldHandwriting` on a synthetic handwritten page → `GET /extraction/v1/jobs/{jobId}` is `pendingValidation` with HTR lines on the page and proposals with evidence.
- `owner` validating it → 409 `EXT-409-002`; `validator` validating it with a line correction → 201, `validated`, machine output unchanged.
