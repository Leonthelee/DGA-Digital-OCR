# n8n External Orchestration Workflows (`REQ-FLOW-023`)

This directory holds the reviewed, exported n8n workflow definitions for orchestrating `DGA-Digital-OCR` from outside the service runtime.

## Governance and Change Control

- Every change to a workflow JSON in `orchestration/n8n/` must go through a reviewed pull request (`REQ-FLOW-023`).
- Workflows are external orchestrators only: they call **only** the four public API prefixes (`/ocr/v1/`, `/flows/v1/`, `/vision/v1/`, `/extraction/v1/`).
- Workflows must **never** connect directly to PostgreSQL, MongoDB, Redis, or any internal database or shell command.

## Required Configuration in n8n

1. **Environment variable:** set `DGA_API_BASE_URL` to the public gateway/BFF base URL (for example `https://api-gateway.example.invalid`, with no trailing slash).
2. **Credential (`dga-api`):** create an HTTP Bearer Auth credential named `dga-api` in n8n's encrypted credential store. Never store tokens or secrets inside workflow JSON files.
3. **Service-account identity and least-privilege scopes:** configure `dga-api` with a dedicated service-account `sub` that holds only the required scopes:
   - `ocr.jobs:write`
   - `ocr.jobs:read`
   - `flows.runs:read`
   - `extraction.documents:read`

## Importing and Exporting Workflows

1. **Import:** in n8n UI, choose *Import from File* and select `orchestration/n8n/ocr-digitalization.json`, then link the `dga-api` credential on the HTTP Request nodes.
2. **Export before opening a PR:**
   ```bash
   n8n export:workflow --id=<workflow-id> --output=orchestration/n8n/ocr-digitalization.json
   ```
   Before committing, remove any `pinData` property, personal/host URLs, and literal credential values. `tests/unit/orchestration/test_n8n_workflows.py` enforces these invariants in CI.

## License Note

n8n is distributed under the **n8n Sustainable Use License**. Confirm licensing terms with Legal for internal institutional deployment before production (see `specs/design/flows/dependencies.md`).
