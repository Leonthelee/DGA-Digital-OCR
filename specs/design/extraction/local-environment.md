# Local environment: extraction

The same `docker compose` stack as `ocr`, `flows` and `vision`, plus MongoDB. The real HTR model and language model run only with the `gpu` profile on the owner's machine.

## Services
| Service | Image | Role | Covers | Ports | Depends on | Healthcheck |
|---|---|---|---|---|---|---|
| `app` | `build` | The service under test (all domains) | the API itself | `8006:80` | `postgres`, `clamav`, `mongo` | `GET /extraction/v1/healthz/liveness` |
| `postgres` | `postgres:16.4` | Job registry, contracts and annotations | the other domains | `5433:5432` | none | `pg_isready -U ocr` |
| `clamav` | `clamav/clamav:1.4` | Antivirus of the OCR flow | the `antivirusScan` node | `3311:3310` | none | `clamdcheck.sh` |
| `mongo` | `mongo:7.0` | Database of the records, with authentication | Extraction records | `27018:27017` | none | `mongosh --quiet --eval "db.adminCommand('ping')"` |

## Not emulated
- **Language model runtime:** CI and the default stack use a deterministic stub that answers canned proposals keyed by the SHA-256 of the prompt and the text, so tests do not need a GPU. The real runtime runs only with the `gpu` profile.
- **HTR model:** CI uses a tiny model trained deterministically on synthetic handwriting lines by a script, as the vision test weights (`vision/dependencies.md`, decision 12); the real model runs only with the `gpu` profile.

## Environment
| Variable | Value | Notes |
|---|---|---|
| `APP_MONGO_URL` | `mongodb://extraction:extraction@mongo:27017/extraction?authSource=admin` | Obvious local password |
| `APP_LLM_URL` | `http://localhost:11434` | The stub in the default stack; the local runtime with the `gpu` profile |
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
# with the GPU and the real models: docker compose --profile gpu up -d --wait
docker compose down -v
```

## Smoke checks
- An OCR job forced to `oldHandwriting` on a synthetic handwritten page → `GET /extraction/v1/jobs/{jobId}` is `pendingValidation` with HTR lines on the page and proposals with evidence.
- `owner` validating it → 409 `EXT-409-002`; `validator` validating it with a line correction → 201, `validated`, machine output unchanged.
