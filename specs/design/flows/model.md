# Domain model: flows

## Entities

### NodeContractVersion
| Attribute | Type | Notes |
|---|---|---|
| `node_id` | text, `^[a-z][a-zA-Z0-9]{1,39}$` | One contract lineage per node id, for example `captureCheck` and `captureCheckOld`; exposed as `nodeId`. |
| `kind` | `NodeKind` | Fixed by the first version of the lineage; every later version must repeat it. |
| `version` | text, semantic version `MAJOR.MINOR.PATCH` | Must be greater than every existing version of the same node id. |
| `state` | `ContractState` | `draft`, `approved`, `rejected` or `retired`. |
| `params` | object | Validated against the bounds of its kind (below). |
| `model` | `ModelRef`, nullable | Required for `visionLayout`, `htr` and `aiAnalysis`; absent for every other kind. |
| `determinism` | `Determinism` | Required for every kind. |
| `timeout_seconds` | integer | 1 to `APP_OCR_JOB_TIMEOUT_SECONDS`. |
| `on_failure` | `FailurePolicy` | Fixed per kind (table below); a contract cannot change it. |
| `content_sha256` | text, 64 lowercase hex | SHA-256 of the canonical JSON (sorted keys, no spaces, UTF-8) of `nodeId`, `kind`, `version`, `params`, `model`, `determinism`, `timeoutSeconds`, `onFailure`. |
| `author` | text | `sub` of who proposed it. Exposed. |
| `comment` | text, 1 to 500 characters | Why the version exists. |
| `created_at` | UTC timestamp | |
| `decision` | `Decision`, nullable | Set when approved or rejected. |
| `retirement` | `Decision`, nullable | Set when an `approved` version is retired (REQ-FLOW-019). |

### FlowVersion
| Attribute | Type | Notes |
|---|---|---|
| `flow_id` | text, `^[a-z][a-zA-Z0-9]{1,39}$` | For example `ocrStandard`. |
| `version` | semantic version | Greater than every existing version of the same flow. |
| `state` | `FlowState` | `draft`, `active`, `superseded` or `rejected`. |
| `head` | ordered list of `NodeRef` | Runs for every job, before the mode is chosen. |
| `branches` | object with `normalized` and `oldHandwriting`, each an ordered list of `NodeRef` | The branch of the chosen mode runs. |
| `tail` | ordered list of `NodeRef` | Runs for every job after its branch. |
| `content_sha256` | text, 64 lowercase hex | SHA-256 of the canonical JSON of `flowId`, `version`, `head`, `branches`, `tail`. |
| `author`, `comment`, `created_at`, `decision` | as in `NodeContractVersion` | |

### NodeRef
`node_id` and `version` of an existing node contract version.

### ModelRef
| Attribute | Type | Notes |
|---|---|---|
| `name` | text | For example `yolo-dga-layout`, `htr-dga-1925`, `mistral-small`. |
| `weights_sha256` | text, 64 lowercase hex | The file with this hash must exist in the model store when the version is approved (REQ-FLOW-007). |
| `license` | text | SPDX identifier, for example `AGPL-3.0-only`, `Apache-2.0`. |

### Determinism
| Attribute | Type | Notes |
|---|---|---|
| `seed` | integer, 0 to 2147483647 | |
| `device` | `cpu` or `cuda` | No silent fallback: a node whose device is missing fails with its own policy. |
| `deterministic` | boolean, must be `true` | Kept explicit so a reviewer sees it. |
| `raster_dpi` | integer, nullable | Only for kinds that render pages (`visionLayout`, `htr`). |

### Decision
`decision` (`approved`, `rejected` or, for node versions only, `retired`), `decided_by` (`sub`, different from `author`), `decided_at` (UTC), `comment` (1 to 500 characters).

### FlowRun (run manifest)
| Attribute | Type | Notes |
|---|---|---|
| `job_id` | UUID | The OCR job; exposed as `jobId`. |
| `owner` | text | `sub` of the OCR job owner. Never exposed. |
| `flow_id`, `flow_version`, `flow_content_sha256` | | Pinned when the OCR job is created (REQ-FLOW-011). |
| `requested_mode` | `auto`, `normalized` or `oldHandwriting` | What the caller sent; `auto` when it sent nothing. |
| `mode` | `normalized` or `oldHandwriting`, nullable | The mode that ran; null until `modeRouter` ends. |
| `mode_decided_by` | `caller`, `router` or `default`, nullable | Who chose the mode (REQ-FLOW-021). |
| `old_handwriting_page_share` | number 0 to 1, nullable | Share of pages with an `oldHandwriting` region, when the vision annotations were available. |
| `input_sha256` | 64 lowercase hex | Same as the OCR job input hash. |
| `steps` | ordered list of `RunStep` | One per node of the flow that started. |
| `output_sha256` | nullable | Same as the OCR job output hash when `completed`. |

### RunStep
`node_id`, `kind`, `node_version`, `node_content_sha256`, `section` (`head`, `branch` or `tail`), `outcome` (`StepOutcome`), `input_sha256`, `output_sha256` (nullable: only nodes that write a file), `result_sha256` (SHA-256 of the canonical JSON of what the node decided, for example the reasons, the annotations, the transcription or the proposals), `started_at`, `ended_at`.

## Enumerations
- **`NodeKind`**: `pdfInspect`, `visionLayout`, `modeRouter`, `captureCheck`, `ocr`, `htr`, `aiAnalysis`, `imageFingerprint`, `pdfaValidate`, `antivirusScan`.
- **`ContractState`**: `draft`, `approved`, `rejected`, `retired` (approved once, no new flow may reference it).
- **`FlowState`**: `draft`, `active`, `superseded`, `rejected`.
- **`FailurePolicy`**: `reject` (the job ends `rejected`), `fail` (the job ends `failed`), `flag` (the problem is recorded and the job continues).
- **`StepOutcome`**: `passed`, `flagged`, `rejected`, `failed`, `skipped` (the flow stopped before this node, or the node is in the branch that did not run).

## Bounds per node kind
Defaults are the values of the first versions, created with the bootstrap flow (REQ-FLOW-013) or, for the kinds that need a trained model, proposed with their first contract. Values marked are open questions (`dependencies.md`).

| Kind | Failure policy | Parameters (type, bounds, default) |
|---|---|---|
| `pdfInspect` | `fail` | none |
| `visionLayout` | `flag` | `rasterDpi` integer 72 to 300, default 150; `imageSize` integer 320 to 2048, multiple of 32, default 1280; `confidenceThreshold` number 0.05 to 0.95, default 0.25; `iouThreshold` number 0.3 to 0.9, default 0.5; `classes` non-empty subset of the classes of `vision`, default all |
| `modeRouter` | `fail` | `oldHandwritingPageShare` number 0.01 to 1, default 0.3; `defaultMode` one of `normalized`, `oldHandwriting`, default `normalized`; `allowCallerMode` boolean, default `true` |
| `captureCheck` | `reject` | `minDpi` integer 300 to 1200, default 300; `fineDetailMinDpi` integer 600 to 1200, default 600, never lower than `minDpi`; `allowedColorModes` non-empty subset of `gray8`, `rgb24`, default both; `requirePortrait` boolean, default `true`; `dpiTolerancePercent` number 0 to 1, default 1 |
| `ocr` | `fail` | `language` one of `spa`, default `spa`; `pdfaLevel` one of `2b`, default `2b` |
| `htr` | `flag` | `language` one of `spa`, default `spa`; `rasterDpi` integer 150 to 600, default 300; `minLineConfidence` number 0 to 1, default 0.5; `regions` non-empty subset of `handwriting`, `oldHandwriting`, default both |
| `aiAnalysis` | `flag` | `promptSha256` 64 lowercase hex (a prompt file in the model store); `temperature` number, must be 0; `maxOutputTokens` integer 256 to 4096, default 1024; `fields` non-empty subset of the proposal fields of `extraction`, default all |
| `imageFingerprint` | `fail` | none |
| `pdfaValidate` | `fail` | none |
| `antivirusScan` | `fail` | none |

The lower bounds of `captureCheck` come from the procedure (300 dpi for text, 600 for fine detail, 8-bit gray or 24-bit RGB, portrait: procedimiento-digitalizacion-documental.pdf §8, through REQ-OCR-011 to REQ-OCR-013); a contract can be stricter, never looser, in either mode.

## Flow composition rules
1. `head` is `pdfInspect`, then optionally `visionLayout`, then `modeRouter`.
2. Each branch starts with `captureCheck`, then `ocr`.
3. `htr` is optional and allowed only in `oldHandwriting`, right after `ocr`.
4. `aiAnalysis` is optional in either branch and, when present, is the last node of the branch.
5. `tail` is `imageFingerprint`, `pdfaValidate`, `antivirusScan`, in that order.
6. A node id appears at most once in each path that can run (`head`, one branch, `tail`), and always with the same version in the whole flow. The two branches are alternatives, so they may share a node (the bootstrap flow uses `captureCheck` and `ocr` in both) or use different node ids of the same kind (for example `captureCheck` and `captureCheckOld`).
7. Every referenced node version exists and is not `retired`; to approve the flow, every one is `approved`.

## Choosing the mode (`modeRouter`)
1. When the caller sent `normalized` or `oldHandwriting` and `allowCallerMode` is `true`, that mode runs (`caller`).
2. Otherwise, when the vision annotations are `completed`, the mode is `oldHandwriting` if the share of pages with at least one `oldHandwriting` region is at least `oldHandwritingPageShare`, and `normalized` if not (`router`).
3. Otherwise (no `visionLayout` in the flow, or its annotations `failed`), `defaultMode` runs (`default`).

## State transitions
```
node:  draft ──► approved ──► retired
             └─► rejected
flow:  draft ──► active ──► superseded   (when another version of the same flow becomes active)
             └─► rejected
```
`rejected`, `retired` and `superseded` are final; an `approved` node version can only become `retired`. Only one version of a flow is `active` at a time.

## Invariants
1. A version in any state other than `draft` never changes its content or its `content_sha256`; its state changes only from `approved` to `retired` (node) or from `active` to `superseded` (flow).
2. `decided_by` is never equal to `author`.
3. A job runs exactly the flow version it pinned, with exactly the node versions that flow lists, even if newer versions were approved since.
4. The `content_sha256` recorded in a run equals the one of the version that ran.
5. A job pinned to a flow keeps running the node versions it pinned even if one of them is retired afterwards.
6. Exactly one branch runs per job; the nodes of the other branch are `skipped`.
7. Only `ocr` writes to the PDF. `visionLayout` writes its annotations (`vision`); `htr` and `aiAnalysis` write only to the extraction (`extraction`).
