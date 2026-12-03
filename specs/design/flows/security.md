# Security: flows

| Operation | Scope | Scope rule |
|---|---|---|
| `listNodeContractVersions` | `flows.contracts:read` | The BFF validates the scope. Contracts hold no personal data; every holder of the scope sees all of them. |
| `getNodeContractVersion` | `flows.contracts:read` | Same as above. |
| `createNodeContractVersion` | `flows.contracts:write` | The BFF validates the scope. The service records `sub` as author. |
| `createNodeContractDecision` | `flows.contracts:approve` | The BFF validates the scope. The service refuses a decision by the author (REQ-FLOW-009). |
| `listFlowVersions` | `flows.contracts:read` | Same as `listNodeContractVersions`. |
| `getFlowVersion` | `flows.contracts:read` | Same as `listNodeContractVersions`. |
| `createFlowVersion` | `flows.contracts:write` | Same as `createNodeContractVersion`. |
| `createFlowDecision` | `flows.contracts:approve` | Same as `createNodeContractDecision`. |
| `getFlowRun` | `flows.runs:read` | Only the owner of the OCR job sees its run; others get 404 `FLOW-404-001` (REQ-FLOW-015). |

`approve` is a separate action from `write` so that the people who propose changes and the people who approve them can be different roles, not only different identities.

## Who validates what
As in `ocr`: KrakenD validates the token, the BFF validates the scopes and answers 403, and this service reads `sub` (for ownership, authorship and four eyes) and never emits 403. The open question of `ocr` applies here too: there is no BFF today, so nothing is exposed with real documents until it is closed (`dependencies.md`).

## n8n
n8n is one more client of the API, with its own identity and scopes; it never reaches the databases. Its workflow files are reviewed like code (REQ-FLOW-023), because a workflow decides where documents and their text go.

## Change control
- A contract change is a proposal (`draft`), a review by another identity, and a decision recorded with both identities and the content hash (REQ-FLOW-009, REQ-FLOW-017).
- Approved content is immutable and identified by its SHA-256, so what was approved is provably what runs (REQ-FLOW-011, REQ-FLOW-012).
- A contract cannot carry code and cannot remove the safety nodes (`model.md`, composition rules), so an approved change can only move parameters within bounds set in this design.
- The model weights are identified by SHA-256; a file that does not match is never loaded (REQ-FLOW-007; `vision`).

## Personal data
Contracts and flows hold no personal data. Run manifests hold hashes, versions, outcomes and times, never file names, content, recognized text or image crops. `author` and `decidedBy` are identities of officials, kept for audit.

## Proposed mapping to ISO/IEC 27001:2022 Annex A
A proposal for the information security officer to review; not a certification.

| Control | How this design addresses it | Requirement |
|---|---|---|
| A.5.3 Segregation of duties | Author and approver are different identities, and `write` and `approve` are different scopes. | REQ-FLOW-009 |
| A.8.9 Configuration management | Node and flow contracts are versioned, immutable once decided, identified by hash. | REQ-FLOW-003, REQ-FLOW-012 |
| A.8.15 Logging | Every proposal and decision is logged and kept. | REQ-FLOW-017 |
| A.8.32 Change management | Proposal, review, decision and pinning of versions to jobs. | REQ-FLOW-009, REQ-FLOW-010, REQ-FLOW-011 |
| A.8.3 Information access restriction | A run is visible only to the owner of its job. | REQ-FLOW-015 |
| A.8.29 Security testing in development and acceptance | The golden set proves that a flow version gives the same results. | REQ-FLOW-014 |
