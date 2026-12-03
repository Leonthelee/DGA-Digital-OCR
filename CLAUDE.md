# Canonical API: repository instructions

FastAPI service for one or several domains of the canonical APIs, built with **SDD**: design specs rule, code is derived from them and verified against them. Everything in this repository is in **English**, except the root presentation documents (`README.md`, `CHANGELOG.md`, `SECURITY.md`, `AUTHORS.md`), which are in Spanish (`conventions.md#1`).

## Hard rules: code graphs (mandatory, also for sub-agents)

Answer every question about code (where is X, who calls it, what breaks, how does a module work) with the two MCP servers, picking the one that fits. Their schemas are deferred: load them with `ToolSearch` (`select:...`) first. Do not re-verify their results with grep.

| Question | Tool |
|---|---|
| Where is X defined / its signature | `codegraph_search`, `codegraph_node` |
| Context for a task (first choice) | `codegraph_context` |
| Who calls X / what X calls / blast radius | `codegraph_callers`, `codegraph_callees`, `codegraph_impact` |
| Explore an unfamiliar module | `codegraph_explore` (heavy), `codegraph_files` |
| Architecture, layers, hotspots | `get_architecture` |
| Call chains, data flow | `trace_path` |
| Structural patterns | `query_graph`, `search_graph` |
| Text in code, ranked by the graph | `search_code` |
| Exact source of a symbol | `get_code_snippet`, `codegraph_node` |
| What changed and its impact (before commit/review) | `detect_changes` |
| Which tests to run | `codegraph affected <files>` |

1. **Index both tools at the start** (and in every git worktree): `codegraph init -i` / `codegraph sync`, and `index_repository` (`repo_path` = repository root, `mode: "moderate"`). Index first if either is missing.
2. **Bash is not a code search or reading tool:** no `rg`, `grep -r`, `find -name`, `cat`/`head`/`sed -n` on source. Use the graphs, or `Read` with offset/limit for the file you edit. Grep/Glob/Read only for literal text, configs and documents (including `specs/`).
3. **Fallback is allowed:** make one real graph attempt first (`codegraph sync` if the area changed), then the narrowest command, and leave one line: `fallback: the graph found no X because Y`.
4. Before changing a symbol: `codegraph_impact` + `codegraph_callers`. Before reviewing or committing: `detect_changes`.
5. After a block of edits or creating/moving files: `codegraph sync` (`index_repository` if many files changed).
6. Record architecture decisions and non-obvious findings with `manage_adr`.
7. Never commit `.codegraph/`, `.codebase-memory/`, `.cursor/`. Every "I found X" must come from a graph or a `Read`.

Project hooks (`.claude/settings.json`, `scripts/hooks/`) enforce rules 2 and 3 for people without the global hook; `CLAUDE_GRAPH_GATE=off` disables them.

## Project rules (`.claude/rules/`)

`conventions.md`, `sdd.md` and `git.md` are always loaded. The others load **automatically when you read or edit a matching file**; sub-agents and workflow agents may not get them, and an edit of an unread file may run before its rule loads. So **`Read` the matching rule file before planning or writing in that area.**

| Rule file | Area (read it before touching) | In one line |
|---|---|---|
| `hexagonal-guide` | any `src/` | How the architecture is used; 9 steps to add an endpoint; where each thing goes |
| `architecture` | `src/`, `pyproject.toml` | Layers, import contracts, one repo with one or several domains |
| `coding`, `patterns` | `src/`, `tests/`, `scripts/` | Typing, async, UTC datetimes, errors; allowed patterns, decorators for cross-cutting only |
| `errors`, `security-coding` | `src/`, `specs/design/` | RFC 9457 codes; token, scopes, input validation, secrets, personal data |
| `api-design`, `openapi` | `adapters/`, `infrastructure/http/`, `specs/` | Plural English paths, no hyphens, methods, statuses; contract is the source of truth |
| `data-access`, `caching` | `repositories/`, `datasources/`, `cache/` | Mongo/Postgres/SQL Server rules; LRU and Redis |
| `resilience` | `repositories/`, `infrastructure/`, `settings.py` | Timeouts, retries, breaker, bulkhead, request deadline; env-configurable defaults |
| `jobs`, `migrations` | `src/jobs/`, `migrations/`, `deployment/` | K8s CronJob and NATS JetStream; separate migrations folder |
| `observability`, `configuration` | `infrastructure/http/`, `logging.py`, `settings.py` | Logs, correlation, metrics, health; settings and secrets |
| `dependencies`, `deployment` | `pyproject.toml`, `deployment/`, CI | Approved libraries and where to import them; container, GitOps, NodePorts |
| `testing` | `tests/` | Unit, integration, e2e; `@pytest.mark.req` |
| `enforcement` | `scripts/`, `.claude/`, CI | Which tool or check enforces each rule |

## Workflow

- **Build the whole API:** `build-api` (`.claude/workflows/build-api.js`); its first phase removes the `hello` demo.
- **By phase:** skills `sdd-write-design` (`/sdd-write-design <domain> [input paths]`: reads inputs and interviews you; resumes a draft), `sdd-design-to-impl`, `sdd-implement`, `sdd-verify`, `openapi-contract`.
- Never implement without an approved implementation spec in `specs/implementation/<domain>/`.
- `hello` is a complete reference slice; remove it by hand with `uv run python scripts/remove_demo.py`.

## Commands

```bash
uv sync
uv run ruff check . && uv run ruff format --check .
uv run mypy src
uv run lint-imports                       # layer contracts
uv run pytest tests/unit
uv run pytest tests/integration -m integration
uv run pytest tests/e2e -m e2e
uv run python scripts/check_design.py [--require-approved]
uv run python scripts/check_traceability.py
uv run python scripts/check_rules.py      # mechanical project rules (see enforcement.md)
uv run uvicorn src.main:app --reload      # Swagger at /<domain>/v1/docs, metrics at /metrics
```
