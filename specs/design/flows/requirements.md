# Requirements: flows

Every requirement has a unique ID `REQ-FLOW-NNN` and is written so it can be verified by a test. `C` stands for `flows-design-conversation.md`; the Source column writes the file name in full because `check_design.py` looks for it.

## Node contracts

| ID | Requirement | Operation(s) | Priority | Source |
|---|---|---|---|---|
| REQ-FLOW-001 | The system must create a node contract version in state `draft` from a JSON body with `kind`, `version`, `params`, `determinism`, `timeoutSeconds`, `comment` and, for `visionLayout`, `htr` and `aiAnalysis` only, `model`; answer `201` with the version, its `contentSha256` and a `Location` header; and record the `sub` of the token as `author`. `onFailure` is set from the kind (`model.md`), never from the body. A `kind` different from the kind of the existing versions of the same node id answers 422 `FLOW-422-001`. | `createNodeContractVersion` | must | flows-design-conversation.md §6 |
| REQ-FLOW-002 | A `params` object with an unknown key, a missing key, a value of the wrong type or a value outside the bounds of its kind (`model.md`, Bounds per node kind) must answer 422 `FLOW-422-002` with one entry per offending field. A body that is not valid JSON answers 400 `FLOW-400-001`; a body that is not `application/json` answers 415 `FLOW-415-001`; a missing or malformed top-level field (`version` not semantic, `comment` empty or longer than 500, `timeoutSeconds` out of range, `determinism.deterministic` not `true`, `model` present on a kind that does not take it or absent on `visionLayout`, `htr` or `aiAnalysis`, `temperature` of `aiAnalysis` not 0) answers 422 `FLOW-422-001`. | `createNodeContractVersion`, `createFlowVersion` | must | flows-design-conversation.md §6 |
| REQ-FLOW-003 | A `version` lower than or equal to an existing version of the same node or flow must answer 409 `FLOW-409-001` and create nothing. | `createNodeContractVersion`, `createFlowVersion` | must | flows-design-conversation.md §6 |
| REQ-FLOW-004 | Every `POST` carries an `Idempotency-Key` (a UUID, shared DGA parameter). The same key with the same body from the same identity must answer the original response and create nothing; the same key with a different body answers 409 `FLOW-409-005`. | `createNodeContractVersion`, `createFlowVersion`, `createNodeContractDecision`, `createFlowDecision` | must | flows-design-conversation.md §6 |
| REQ-FLOW-005 | The system must answer a node contract version with all its attributes, its state and its decision, and must list node contract versions with the shared collection envelope, filterable by `node` and `state`, sorted by node and then by version descending. | `getNodeContractVersion`, `listNodeContractVersions` | must | flows-design-conversation.md §6 |

## Flows

| ID | Requirement | Operation(s) | Priority | Source |
|---|---|---|---|---|
| REQ-FLOW-006 | The system must create a flow version in state `draft` from a JSON body with `version`, `head`, `branches` (`normalized` and `oldHandwriting`), `tail` and `comment`, answering `201`. A flow that breaks a composition rule (`model.md`) or references a node version that does not exist must answer 422 `FLOW-422-003` naming the broken rule. | `createFlowVersion` | must | flows-design-conversation.md §6, §8, §15 |
| REQ-FLOW-007 | Approving a `visionLayout`, `htr` or `aiAnalysis` node version whose `model.weightsSha256` has no file with that SHA-256 in the model store (`APP_MODEL_DIR`), or an `aiAnalysis` version whose `params.promptSha256` has no prompt file with that SHA-256, must answer 422 `FLOW-422-004` and leave the version in `draft`. | `createNodeContractDecision` | must | flows-design-conversation.md §7, §10, §15 |
| REQ-FLOW-008 | The system must answer a flow version with its head, branches, tail and state, and must list flow versions with the shared collection envelope, filterable by `flow` and `state`. | `getFlowVersion`, `listFlowVersions` | must | flows-design-conversation.md §6 |

## Approval (four eyes)

| ID | Requirement | Operation(s) | Priority | Source |
|---|---|---|---|---|
| REQ-FLOW-009 | A decision (`approved` or `rejected`, with a `comment`) on a `draft` version must be recorded with the `sub` of the token as `decidedBy`. A decision by the author of the version must answer 409 `FLOW-409-002`; an `approved` or `rejected` decision on a version that is not `draft` must answer 409 `FLOW-409-003`; a decision `retired` on a flow version answers 422 `FLOW-422-001`. | `createNodeContractDecision`, `createFlowDecision` | must | flows-design-conversation.md §6 |
| REQ-FLOW-019 | A decision `retired` (with a `comment`) on an `approved` node version, by an identity other than its author, must make it `retired` and record the retirement; no new flow version may reference it (422 `FLOW-422-003`). Retiring a version that is not `approved` answers 409 `FLOW-409-003`; by its author, 409 `FLOW-409-002`; a version referenced by the active version of any flow answers 409 `FLOW-409-006`. Jobs already pinned keep running it. | `createNodeContractDecision` | must | flows-design-conversation.md §14 |
| REQ-FLOW-020 | A version in `draft` can never be deleted; a draft that is no longer wanted is `rejected` by another identity, so the trail stays complete. The API offers no delete operation. | `createNodeContractDecision`, `createFlowDecision` | must | flows-design-conversation.md §14 |
| REQ-FLOW-010 | Approving a flow version makes it `active` and the previously active version of the same flow `superseded`, in one transaction. Approving a flow version that references a node version not `approved` must answer 409 `FLOW-409-004`. | `createFlowDecision` | must | flows-design-conversation.md §6 |

## Running

| ID | Requirement | Operation(s) | Priority | Source |
|---|---|---|---|---|
| REQ-FLOW-011 | When an OCR job is created, the system must pin the active version of the flow `APP_FLOWS_OCR_FLOW_ID` to it; the job runs exactly that flow version and its node versions, even if other versions are approved before it runs. With no active version, the OCR job creation answers 503 `OCR-503-003` (REQ-OCR-029). | `getFlowRun` | must | flows-design-conversation.md §6 |
| REQ-FLOW-012 | Each job must have a run manifest with the flow version and its `contentSha256`, the input hash and, for every node that started, its version, `contentSha256`, outcome, input hash, output hash when it writes a file, `resultSha256` and times. Nodes after the one that stopped the job are `skipped`. A node with policy `flag` that fails records `flagged` and the job continues. | `getFlowRun` | must | flows-design-conversation.md §7 |
| REQ-FLOW-013 | The first migration must create the bootstrap flow `ocrStandard` version `1.0.0`, active, with the node versions `1.0.0` of `pdfInspect`, `modeRouter`, `captureCheck`, `ocr`, `imageFingerprint`, `pdfaValidate` and `antivirusScan` set to the defaults of `model.md`; both branches are `captureCheck` then `ocr`, so that OCR jobs behave exactly as before this domain existed whatever the mode. Its `author` and `decidedBy` are `migration` and `reviewer` respectively, recorded as a reviewed change in the repository. | `getFlowVersion` | must | flows-design-conversation.md §8, §12 |
| REQ-FLOW-021 | The `modeRouter` node must choose the mode by the rules of `model.md` (Choosing the mode) and record `requestedMode`, `mode`, `modeDecidedBy` and `oldHandwritingPageShare` in the manifest; exactly one branch runs and every node of the other branch is `skipped`. | `getFlowRun` | must | flows-design-conversation.md §15 |
| REQ-FLOW-022 | A job created with `mode` `normalized` or `oldHandwriting` on a flow whose `modeRouter` has `allowCallerMode` `false` must run the mode the router chooses, and the manifest must keep the requested mode next to the mode that ran. | `getFlowRun` | must | flows-design-conversation.md §15 |
| REQ-FLOW-023 | n8n workflows that call this service must live in `orchestration/n8n/` as exported JSON, changed only by reviewed pull requests, and must call only the public operations of the contracts; no workflow reads or writes the databases of the service. | `getFlowRun` | should | flows-design-conversation.md §15 |
| REQ-FLOW-014 | Processing every PDF of the golden set twice with the same flow version must give run manifests whose `resultSha256` and `output_sha256` are equal step by step for every node whose kind is not `visionLayout`, `htr` or `aiAnalysis` (their tolerance is set in `vision` and `extraction`), and the same `mode`. | `getFlowRun` | must | flows-design-conversation.md §7, §15 |

## Reading a run, security and audit

| ID | Requirement | Operation(s) | Priority | Source |
|---|---|---|---|---|
| REQ-FLOW-015 | A run manifest is visible only to the owner of its OCR job. A run that does not exist, belongs to someone else, or a `jobId` that is not a UUID answers 404 `FLOW-404-001`. A node or flow version that does not exist answers 404 `FLOW-404-002`. | `getFlowRun`, `getNodeContractVersion`, `getFlowVersion`, `createNodeContractDecision`, `createFlowDecision` | must | flows-design-conversation.md §6 |
| REQ-FLOW-016 | A request without a readable token, or whose token has no `sub`, must answer 401 `FLOW-401-001`. | all | must | flows-design-conversation.md §6 |
| REQ-FLOW-017 | Every creation and decision must be logged with the node or flow, the version, the `contentSha256`, the `sub` and the decision, and kept in the registry; versions and decisions are never deleted or updated in place. | `createNodeContractVersion`, `createFlowVersion`, `createNodeContractDecision`, `createFlowDecision` | must | flows-design-conversation.md §6 |
| REQ-FLOW-018 | The `/ocr/v1` contract keeps every operation, field and answer, and its end-to-end tests keep passing, once the OCR job runs as a flow; the only change is the optional `mode` field of `createOcrJob` (`auto` by default). | `getFlowRun` | must | flows-design-conversation.md §8 |
