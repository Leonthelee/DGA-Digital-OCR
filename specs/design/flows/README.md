# Design spec: flows

Entry point. People write and review these files; the agent only reads them. Split by topic so each file stays short and reviewable.

## Purpose
Turn the fixed stages of the OCR job into a **flow of nodes, each ruled by a versioned contract** that people can change inside the same flow, under change control, so that what every node does is fixed by its contract and almost deterministic (flows-design-conversation.md §1, §6, §7).

A contract sets **parameters of behavior that the code already implements** (thresholds, resolutions, model weights, timeouts). It never carries code: the kinds of node are fixed in the service, so a contract change cannot introduce new behavior, only choose among bounded values. This is what makes an edit safe to approve and a run reproducible.

## Scope
In scope: node contracts and their versions, flows and their versions, the approval of a version by a second person, the pinning of a flow version to each OCR job when it is created, and the run manifest of each job (which versions ran, with which hashes and outcomes).

Out of scope: the behavior of each node, which belongs to its domain (`ocr` for capture checks, OCR, image fingerprints, PDF/A and antivirus; `vision` for the layout detection; `extraction` for handwriting transcription, AI analysis and the document JSON); the training of models; a graphical flow editor, which is n8n (flows-design-conversation.md §15); branches other than the two modes.

## Key decisions
- **One flow, two modes.** A common head (`pdfInspect`, `visionLayout`, `modeRouter`), a branch per mode (`normalized` for normalized PDFs, `oldHandwriting` for old handwritten documents) and a mandatory tail. The vision model decides the mode; the caller can force it (flows-design-conversation.md §15).
- **n8n orchestrates from outside.** It calls the public API to create jobs, wait for them, route to human validation and take the results to Alfresco and MongoDB; it never changes how a node works (§15).
- **Contracts are data, behavior is code.** Each node kind is implemented once; a contract only parameterizes it within bounds.
- **Four eyes.** A version is proposed as `draft` and only another identity can approve it (flows-design-conversation.md §6).
- **Never changed while running.** A job pins the active flow version when it is created; later approvals affect only later jobs.
- **Approved versions are immutable.** A change is always a new, higher version; history is never rewritten.
- **The safety nodes cannot be edited away.** Every flow must end with the OCR, image fingerprint, PDF/A validation and antivirus nodes, so no contract change can switch off REQ-OCR-016, REQ-OCR-018 or REQ-OCR-019.
- **Same API for OCR, plus one optional field.** `/ocr/v1` keeps every operation and answer; `createOcrJob` gains an optional `mode` to force a mode (flows-design-conversation.md §8, §15).

## Glossary
- **Node kind:** one stage the service knows how to run: `pdfInspect`, `visionLayout`, `modeRouter`, `captureCheck`, `ocr`, `htr`, `aiAnalysis`, `imageFingerprint`, `pdfaValidate`, `antivirusScan`.
- **Node id:** the name of one contract lineage of a kind, for example `captureCheck` and `captureCheckOld`; each mode can use its own.
- **Node contract:** the parameters of one node, with its version, model and determinism settings (`model.md`).
- **Mode:** `normalized` or `oldHandwriting`; the branch a job runs.
- **Flow:** a head, two branches and a tail of node contract versions that an OCR job runs.
- **Active flow version:** the approved version of a flow that new jobs pin.
- **Run manifest:** the record of one job: flow version, each node version, hashes and outcome per node.
- **Golden set:** fixed test PDFs whose manifests are compared across runs to prove determinism.
- **Four eyes:** the author of a version cannot approve it.

## Sources
Input files this spec was built from:
- `specs/inputs/flows-design-conversation.md`: what the owner and the agent agreed on 2026-12-03 (purpose, detection targets, license, hardware, contracts, determinism, follow-ups).

## Files
| File | Content |
|---|---|
| `requirements.md` | `REQ-FLOW-NNN` requirements |
| `model.md` | Node contracts, flows, versions, states, run manifest, bounds per node kind |
| `security.md` | Scopes, four eyes, audit, proposed ISO/IEC 27001 mapping |
| `data-sources.md` | Contract registry and run manifests in Postgres |
| `errors.md` | Error catalog (RFC 9457) |
| `dependencies.md` | Other domains, decisions and open questions |
| `local-environment.md` | The `docker compose` stack to run and test the app locally |
| `coverage.md` | Where every section of the input went |
| `openapi.yaml` | HTTP contract (OpenAPI 3.1) |

## Status
approved (owner, 2026-12-03)
