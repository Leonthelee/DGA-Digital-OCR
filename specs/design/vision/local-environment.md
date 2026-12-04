# Local environment: vision

The same `docker compose` stack as `ocr` and `flows`, with test weights in the model store. The override file `docker-compose.gpu.yml` builds the `app` image with CUDA and reserves the owner's NVIDIA GPU; without it, tests use contracts with device `cpu`.

## Services
| Service | Image | Role | Covers | Ports | Depends on | Healthcheck |
|---|---|---|---|---|---|---|
| `app` | `build` | The service under test, with pypdfium2, PyTorch and Ultralytics inside; `docker-compose.gpu.yml` builds the CUDA variant | the API itself | `8006:80` | `postgres`, `clamav` | `GET /vision/v1/healthz/liveness` |
| `postgres` | `postgres:16.4` | Database of the annotations | Annotations | `5433:5432` | none | `pg_isready -U ocr` |
| `clamav` | `clamav/clamav:1.4` | Antivirus of the OCR flow | the `antivirusScan` node | `3311:3310` | none | `clamdcheck.sh` |

## Not emulated
None. The GPU is optional: CI runs the `cpu` contracts; the `cuda` tests (REQ-VIS-006, REQ-VIS-009) run only with `docker-compose.gpu.yml` on the owner's machine and are skipped elsewhere with a visible reason.

## Environment
| Variable | Value | Notes |
|---|---|---|
| `APP_MODEL_DIR` | `/models` | Read-only bind of `tests/fixtures/vision/models`, holding the test weights |
| `APP_VISION_DEVICE_CHECK` | `true` | Checks at startup whether a GPU is usable, for REQ-VIS-006 |

## Seed data
| Data | Used by | How it is loaded |
|---|---|---|
| Test weights trained on synthetic pages, and a `visionLayout` contract `1.0.0` that pins them, plus flow `ocrStandard` `1.1.0` with the node | REQ-VIS-001 to REQ-VIS-010 | Weights built by a deterministic training script on synthetic pages, checked against the committed SHA-256 (`dependencies.md`, decision 12); the contract and flow are proposed and approved through the API by the `author` and `approver` test identities |
| Synthetic pages with handwriting, typewritten text, stamps, seals, signatures, tables, drawings and stains | node and golden set tests | Generated under `tests/fixtures/vision`; no real DGA document |

## Authentication
Unsigned test tokens with `sub`, as in `ocr`: `owner`, `stranger`, `author`, `approver`. A token without `sub` checks the 401.

## How to run
```bash
docker compose up -d --wait
# with the GPU: docker compose -f docker-compose.yml -f docker-compose.gpu.yml up -d --wait
docker compose down -v
```

## Smoke checks
- An OCR job on a synthetic page with a stamp and a table, run with flow `ocrStandard` 1.1.0 → `GET /vision/v1/jobs/{jobId}/annotations` is `completed` with regions `stamp` and `table`, and the flags `authenticityMarksPresent` and `fineDetailSuggested`.
- The same job's OCR result keeps its image fingerprints (`imageFingerprint` step `passed`).
- A contract that pins a hash with no file → `flows` refuses its approval with 422 `FLOW-422-004`.
