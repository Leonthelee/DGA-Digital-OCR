---
paths:
  - "scripts/**"
  - ".pre-commit-config.yaml"
  - ".github/workflows/**"
  - ".claude/**"
  - "pyproject.toml"
---

# How the rules are enforced

A rule nothing checks is a suggestion. Each rule has the strongest mechanism that can check it:

| Layer | Strength | Runs |
|---|---|---|
| Tools: `ruff`, `mypy`, `lint-imports`, `pytest`, `check_design.py`, `check_traceability.py`, `check_rules.py` | **Guarantee**: fails deterministically | `sdd-verify`, `Verify` and `Compliance` phases of `build-api`, CI |
| Runtime validation (settings, `DomainRoute`) | **Guarantee**: the app does not start | Every startup and test |
| `pre-commit` and `.github/workflows/ci.yml` | **Guarantee** for people: commit, push or merge refused | Same commands as the workflow (`check_rules.py` verifies parity) |
| Claude Code hooks (`.claude/settings.json`, `scripts/hooks/`) | **Guarantee** while editing: call blocked or needs confirmation | Every agent tool call here |
| Agent audit (`Compliance` phase) | **Best effort**: one reviewer per rule group, fix loop | `build-api`, on demand |

## What each mechanism enforces
| Mechanism | Rules |
|---|---|
| `ruff` `DTZ` | `coding#8`: timezone-aware datetimes, all UTC |
| `ruff` `T20`, `ERA`, `BLE` | `coding#16` no `print()` or commented-out code; `coding#17` no blind `except Exception` |
| `ruff` `TID` | `dependencies` forbidden libraries; `configuration#1` no `os.environ` outside settings; `coding#3` absolute imports |
| `ruff` `C90`, `S` | `coding#15` bounded complexity; `security-coding#16` common security mistakes |
| `mypy --strict` | `coding#1`, `coding#2`: complete typing |
| `lint-imports` | `architecture` contracts 1 to 7; `dependencies` which layer may import which library |
| `check_rules.py` | `api-design#1, 3, 4, 6, 8, 11, 14, 15`; `errors#2, 6, 11`; `conventions#1` and naming; `coding#15` generic modules; `configuration#3`; `resilience#1` hard-coded timeouts; `testing#6`; `sdd#1, 6` and `DOMAINS` registration |
| `check_rules.py` (repo) | `deployment/` is not analysed (the team commits its manifest values; `security-coding#10` and `configuration#8` are not checked there); `git#9` `release.ini`; CI and pre-commit run every check; hooks exist; rule files: valid `paths:` frontmatter, contiguous numbering, listed in `CLAUDE.md`, context budget |
| `check_design.py` | `sdd`: design spec complete and consistent (files, no placeholders, operation ↔ requirement ↔ scope ↔ error status ↔ data source, unique `REQ-*` prefix); `--require-approved` blocks drafts and open questions |
| `check_design.py` (local environment) + `check_rules.py` | `local-environment.md`: `app` service, ports, no cycles, every data source emulated or justified; `docker-compose.yml` matches it (services, ports, `depends_on`, healthchecks) |
| `check_design.py` (inputs) | When a spec lists input files: each input contract is compared with `openapi.yaml` (operations, parameters, codes, schema shapes, scopes); every section of a markdown input is cited in `coverage.md`; exclusions need the owner's decision; no `open` items once approved |
| `check_traceability.py` | `sdd`: every `REQ-*` and `operationId` covered by the implementation spec; every `REQ-*` by a test |
| `specs/implementation/in_progress.yaml` (`scripts/in_progress.py`) | Approved work not coded yet (domains, `REQ-*`, error codes, compose services): `check_traceability.py`, `check_rules.py` and the contract and catalog tests report it as pending, not failing; a finished entry fails as stale, so the list only shrinks |
| `pytest` | `openapi#6` contract conformance; `resilience#2` settings; `observability` health, metrics, correlation; multi-domain behavior |
| `pre-commit` | `git#3` Conventional Commits; `git#6` no `.env` or local artifacts; same checks; unit tests on push |
| Claude hooks | graph rules 2 and 3 (`code_graph_gate.py`); `git#7` (`git_guard.py`); `protect_paths.py`: `.env` denied, design specs, rules, checks, hooks, `pyproject.toml`, CI need a person's confirmation; `format_edited_file.py` runs `ruff` after each edit |

## Only the agent audit covers
Judgment rules; the audit reports concrete violations with `file:line`:
- `patterns`; `hexagonal-guide` and `architecture` code rules (logic in the right layer).
- `data-access` (N+1, projections, pagination); `caching`; `resilience` behavior (idempotent-only retries, declared degradation).
- `security-coding` (scope rules in the service, no personal data in logs); `observability` content.
- `jobs`, `migrations` (idempotency, windows not "now", backward compatibility); `git` branches and review; `deployment` resources and probes.

## Context cost
`CLAUDE.md`, `conventions.md`, `sdd.md`, `git.md` load every session; every other rule file has `paths:` frontmatter and loads when a matching file is read or edited. `check_rules.py` keeps the always-loaded part under 16,000 bytes and each rule file under 6,000. Adding a rule means scoping it or shortening something.

## Honest limits
- The audit can miss or over-report: it lowers risk, it proves nothing. When it finds the same kind of violation twice, add a `check_rules.py` check or a `ruff` rule.
- `check_rules.py` is heuristic on purpose (`PLURAL_EXCEPTIONS`). Extend it on a false positive; never silence a rule with a blanket ignore.
