# Dependencies and open questions: flows

## Other domains
- **`ocr`** (same repository): its job runs as a flow. The OCR job creation pins the active flow version (REQ-FLOW-011) and the job worker runs the nodes in order. The `/ocr/v1` contract does not change (REQ-FLOW-018). The behavior of the nodes `pdfInspect`, `captureCheck`, `ocr`, `imageFingerprint`, `pdfaValidate` and `antivirusScan` stays defined by the requirements of `ocr`; their contracts here only hold the values those requirements made configurable.
- **`vision`** (same repository): defines the `visionLayout` node, its classes and its determinism tolerance; `modeRouter` reads its `oldHandwriting` regions.
- **`extraction`** (same repository): defines the `htr` and `aiAnalysis` nodes and the document JSON kept in MongoDB.
- **n8n** (outside this repository's runtime): external orchestrator. It calls `createOcrJob` (with `mode` when forcing it), polls the job, reads the extraction, routes to human validation, uploads the PDF/A with `documents` and the validated JSON to its destination. Its workflow files live in `orchestration/n8n/` (REQ-FLOW-023).
- **KrakenD** and **BFF**: as in `security.md`.

## Decisions
Decisions 1 to 7 were proposed by the agent in the plan the owner approved on 2026-12-03 (flows-design-conversation.md §6 to §8).

1. Contracts parameterize node kinds implemented in code; they never carry code.
2. One contract lineage per node kind (`nodeId` is the kind).
3. Versions are proposed as `draft` and decided by another identity (four eyes); `write` and `approve` are separate scopes.
4. Decided versions are immutable and identified by the SHA-256 of their canonical JSON.
5. A job pins the active flow version when it is created.
6. The safety nodes (`ocr`, `imageFingerprint`, `pdfaValidate`, `antivirusScan`) are mandatory and last; their failure policy cannot change.
7. Flows have one head, two branches (`normalized`, `oldHandwriting`) and one tail; no other branching (§15).
8. **Owner, 2026-12-03:** the bootstrap flow (REQ-FLOW-013) is approved by the review of the pull request that adds its migration, by a person other than its author; `decidedBy` records `reviewer` (flows-design-conversation.md §12).
9. **Owner, 2026-12-03:** an `approved` node version can be `retired` by another identity, so no new flow uses it (REQ-FLOW-019, §14).
12. **Owner, 2026-12-03:** the vision model chooses the mode and the caller can force it (§15).
13. **Owner, 2026-12-03:** n8n is an external orchestrator; contracts, four eyes and audit stay in this service (§15).
14. Node ids are free names of one kind, so each mode has its own contract versions (§15).
15. **Owner, 2026-12-03:** `modeRouter` starts with `oldHandwritingPageShare` 0.3 (§16).
16. **Owner, 2026-12-03:** the optional `mode` field of `createOcrJob` is added to the approved `ocr` design as change 3 of `specs/design/CHANGELOG.md` when `flows`, `vision` and `extraction` are approved (§16).
17. **Owner, 2026-12-03:** the first `htr` and `aiAnalysis` contracts use `rasterDpi` 300, `minLineConfidence` 0.5 and `maxOutputTokens` 1024, revised after the first evaluation through four eyes (§17).
10. **Owner, 2026-12-03:** drafts are never deleted, only rejected by another identity (REQ-FLOW-020, §14).
11. **Owner, 2026-12-03:** the first `visionLayout` contract uses `rasterDpi` 150, `imageSize` 1280, `confidenceThreshold` 0.25 and `iouThreshold` 0.5; after the first evaluation they are revised with a new version through four eyes (§14).

## Follow-ups outside the design
| Follow-up | Owner | When | Related |
|---|---|---|---|
| **Blocking before production.** Decide who checks the scopes `flows.contracts:read`, `flows.contracts:write`, `flows.contracts:approve` and `flows.runs:read` (no BFF today, same as `ocr`). | Owner and KrakenD team | Before exposing real documents | `security.md` |
| Decide which roles of the organization hold `write` and `approve`. | Owner and information security officer | Before production | `security.md` |
| Confirm the license of n8n (Sustainable Use License) for internal use at the DGA. | Owner and legal | Before production | Decision 13 |
| Give n8n its own identity (a service account `sub`) with only the scopes it needs. | Owner and KrakenD team | Before production | `security.md` |

## Open questions
None.
