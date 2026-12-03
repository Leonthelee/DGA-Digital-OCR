# Local environment: flows

The same `docker compose` stack as `ocr` (`specs/design/ocr/local-environment.md`): the domains share the application and the Postgres database. This file adds what `flows` needs.

## Services
| Service | Image | Role | Covers | Ports | Depends on | Healthcheck |
|---|---|---|---|---|---|---|
| `app` | `build` | The service under test (all domains) | the API itself | `8006:80` | `postgres`, `clamav` | `GET /flows/v1/healthz/liveness` |
| `postgres` | `postgres:16.4` | Database of the contract registry and run manifests | Contract registry, Run manifests | `5433:5432` | none | `pg_isready -U ocr` |
| `clamav` | `clamav/clamav:1.4` | Antivirus of the OCR flow | the `antivirusScan` node | `3311:3310` | none | `clamdcheck.sh` |

## Not emulated
None.

## Environment
| Variable | Value | Notes |
|---|---|---|
| `APP_FLOWS_OCR_FLOW_ID` | `ocrStandard` | The flow whose active version OCR jobs pin (REQ-FLOW-011) |
| `APP_MODEL_DIR` | `/models` | Read-only volume with test weights (see `vision/local-environment.md`) |

## Seed data
| Data | Used by | How it is loaded |
|---|---|---|
| Bootstrap flow `ocrStandard` 1.0.0 and its node versions | all | The Alembic migration (REQ-FLOW-013) run by the e2e setup |
| Golden set: the test PDFs of `ocr` | REQ-FLOW-014 | Generated under `tests/fixtures/ocr` |

## Authentication
Unsigned test tokens with `sub`, as in `ocr`. Identities: `author` (proposes versions), `approver` (decides them), `owner` and `stranger` (OCR jobs and runs). A token without `sub` checks the 401.

## How to run
```bash
docker compose up -d --wait
# run the e2e tests against the stack
docker compose down -v
```

## Smoke checks
- `GET http://localhost:8006/flows/v1/flows/ocrStandard/versions/1.0.0` → 200, state `active`.
- An OCR job created as `owner` → `GET /flows/v1/runs/{jobId}` shows `ocrStandard` 1.0.0 and one step per node.
- `author` proposes `captureCheck` 1.1.0 with `minDpi` 400; `author` approving it → 409 `FLOW-409-002`; `approver` approving it → `approved`.
