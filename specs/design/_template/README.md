# Design spec: <domain>

Entry point. Copy this folder to `specs/design/<domain>/` and fill in each file. People write and review these files; the agent only reads them. Split by topic so each file stays short and reviewable.

## Purpose
<What this domain does and why it exists.>

## Scope
In scope: <...>. Out of scope: <...>.

## Glossary
- **<term>:** <definition>

## Sources
Input files this spec was built from. Write `None` if it was written from scratch. One bullet per file, path in backticks:
- `<path/to/input>`: <what it contributed>

When sources are listed, every requirement must cite one of them in the Source column of `requirements.md`.

## Files
| File | Content |
|---|---|
| `requirements.md` | `REQ-<DOM>-NNN` requirements |
| `model.md` | Domain model, invariants, business rules |
| `security.md` | Scopes and scope rules per operation |
| `data-sources.md` | Data sources and technology |
| `errors.md` | Error catalog (RFC 9457) |
| `dependencies.md` | Other domains and open questions |
| `local-environment.md` | The `docker compose` stack to run and test the app locally |
| `coverage.md` | Only when Sources are listed: where every item of the inputs went |
| `openapi.yaml` | HTTP contract (OpenAPI 3.1) |

Add more files when a topic grows (for example `flows.md` or `reports.md`); mention them in this table.

## Status
<draft | reviewed | approved>
