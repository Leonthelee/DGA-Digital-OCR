# Task 4: contract use cases

**Depends on:** 3. **Requirements:** REQ-FLOW-001, REQ-FLOW-003 to REQ-FLOW-010, REQ-FLOW-015, REQ-FLOW-017, REQ-FLOW-019, REQ-FLOW-020. **Operations:** `createNodeContractVersion`, `getNodeContractVersion`, `listNodeContractVersions`, `createNodeContractDecision`, `createFlowVersion`, `getFlowVersion`, `listFlowVersions`, `createFlowDecision`.

Files under `src/domains/flows/services/`, one class with one `execute` each. Ports by constructor, clock injected (`Callable[[], datetime]`). Log through `src.core.logging.get_logger("flows")` with `structlog` key-values.

## `create_node_contract_version.py`: `CreateNodeContractVersion(registry, max_timeout_seconds, clock)`
`execute(author: str, idempotency_key: str, new: NewNodeContract) -> NodeContractVersion`:
1. Replay (REQ-FLOW-004): `registry.find_node_replay(author, key)`. Same `request_sha256` (SHA-256 of the canonical JSON of the request as received: node id, kind, version, params, model, determinism, timeout, comment) returns the stored version and creates nothing; a different one raises `IdempotencyConflictError` (FLOW-409-005).
2. `validate_new_contract` (FLOW-422-001 / FLOW-422-002).
3. `latest = registry.latest_node_version(node_id)`. A `kind` different from `latest.kind` raises `InvalidFieldError` with the issue `/kind` (FLOW-422-001). A `version` not greater than `latest.version` (`compare_versions`) raises `VersionNotNewerError` (FLOW-409-001); nothing is created (REQ-FLOW-003).
4. Build the version: state `draft`, `on_failure = ON_FAILURE[kind]` (REQ-FLOW-001), `content_sha256 = node_content_sha256(...)`, `author`, `created_at`. `registry.add_node_version(version, key, request_sha256)`. Log `node_contract_created` with `node_id`, `version`, `content_sha256`, `author` (REQ-FLOW-017).

## `create_flow_version.py`: `CreateFlowVersion(registry, clock)`
`execute(author, idempotency_key, new: NewFlow) -> FlowVersion`:
1. Replay as above with `find_flow_replay`.
2. Top-level checks: `flow_id` pattern, `version` format, `comment` 1 to 500, each list non-empty (FLOW-422-001).
3. Resolve every referenced `NodeRef` with `registry.get_node_version`. A missing or `retired` one raises `InvalidFlowError` naming it (FLOW-422-003, REQ-FLOW-006, REQ-FLOW-019). Then `check_composition(new, kinds)`; a broken rule raises `InvalidFlowError` with the rule text.
4. Version greater than `latest_flow_version` else FLOW-409-001. State `draft`, `flow_content_sha256`, `add_flow_version`. Log `flow_version_created`.

## `decide_node_contract.py`: `DecideNodeContractVersion(registry, models: ModelStore, clock)`
`execute(decider, idempotency_key, node_id, version, decision: NewDecision) -> NodeContractVersion`, in this order:
1. `comment` 1 to 500 (FLOW-422-001).
2. Replay: `find_decision_replay("node", (node_id, version), decider, key)`; the same decision and comment returns the version as stored, a different body raises FLOW-409-005.
3. `get_node_version`; none raises `VersionNotFoundError` (FLOW-404-002).
4. `decider == author` raises `AuthorCannotDecideError` (FLOW-409-002; also for `retired`, REQ-FLOW-019).
5. State check: `approved` and `rejected` need state `draft`; `retired` needs `approved`; otherwise `WrongStateError` (FLOW-409-003) (REQ-FLOW-009, REQ-FLOW-019).
6. `approved` on `visionLayout`, `htr` or `aiAnalysis`: `models.has_weights(model.weights_sha256)` must be true, and for `aiAnalysis` also `models.has_prompt(params["promptSha256"])`; otherwise `WeightsNotFoundError` (FLOW-422-004) and the version stays `draft` (REQ-FLOW-007).
7. `retired` with `registry.active_flows_referencing(node_id, version)` true raises `NodeInUseError` (FLOW-409-006).
8. `registry.decide_node_version(...)` records `Decision(decision, decided_by, decided_at, comment)`: `approved` and `rejected` go to `decision`, `retired` to `retirement`; new state `approved`, `rejected` or `retired`. Log `node_contract_decided` with node, version, `content_sha256`, `decided_by`, decision (REQ-FLOW-017). Return the stored version.
There is no delete use case and the registry port has no delete method: a draft that is not wanted is `rejected` (REQ-FLOW-020).

## `decide_flow.py`: `DecideFlowVersion(registry, clock)`
Same steps with `find_flow_replay`-style replay and these differences: decision `retired` raises `InvalidFieldError` (FLOW-422-001) before anything else (REQ-FLOW-009); the version must be `draft` (else FLOW-409-003); approving requires every referenced node version to be `approved` (any other state raises `FlowReferencesUnapprovedNodeError`, FLOW-409-004); approving calls `registry.decide_flow_version(..., new_state="active", supersede=<version of the currently active flow or None>)` so the previous active version becomes `superseded` in the same transaction (REQ-FLOW-010); rejecting leaves the active one untouched.

## Read services
- `get_node_contract_version.py`: `GetNodeContractVersion(registry).execute(node_id, version)`; missing → FLOW-404-002 (REQ-FLOW-005, REQ-FLOW-015).
- `list_node_contract_versions.py`: `ListNodeContractVersions(registry).execute(filter: NodeFilter, page: PageRequest) -> Page[...]` (REQ-FLOW-005); sorted by node id then version descending, the repository's job.
- `get_flow_version.py`, `list_flow_versions.py`: the same for flows (REQ-FLOW-008); filters `flow` and `state`.

## Tests: `tests/unit/domains/flows/` with an in-test fake `ContractRegistry` and `ModelStore`
| Test | Setup → expectation | REQ |
|---|---|---|
| `test_create_node_contract.py` | valid body → `draft`, `on_failure` from the kind, hash equals `node_content_sha256`, author recorded, log event emitted | REQ-FLOW-001, REQ-FLOW-017 |
| same file | version equal to and lower than the latest → `VersionNotNewerError` and nothing added; another kind for an existing node id → 422-001 `/kind`; `1.10.0` after `1.9.0` passes | REQ-FLOW-003, REQ-FLOW-001 |
| same file | replay with the same key and body → same version, one row; same key, other body → 409-005 | REQ-FLOW-004 |
| `test_create_flow_version.py` | valid bootstrap-shaped flow → `draft`; missing node version, `retired` node, composition break → 422-003 with the rule text; version not newer → 409-001; replay | REQ-FLOW-006, REQ-FLOW-019, REQ-FLOW-003, REQ-FLOW-004 |
| `test_decide_node_contract.py` | approve by another identity → `approved`, decision stored; author → 409-002; approve twice → 409-003; reject then approve → 409-003; unknown → 404-002 | REQ-FLOW-009, REQ-FLOW-015 |
| same file | `visionLayout`, `htr`, `aiAnalysis` without a weights file → 422-004 and still `draft`; `aiAnalysis` without a prompt file → 422-004; with both → approved | REQ-FLOW-007 |
| same file | retire an `approved` version by another identity → `retired`, `retirement` set; retire a `draft` → 409-003; by the author → 409-002; referenced by an active flow → 409-006; a new flow referencing it → 422-003 | REQ-FLOW-019 |
| same file | the registry port exposes no method whose name starts with `delete` or `remove` | REQ-FLOW-020 |
| `test_decide_flow.py` | approve → `active`, the previous active becomes `superseded` (one call); a referenced node not `approved` → 409-004; `retired` → 422-001; author → 409-002; reject keeps the active one | REQ-FLOW-010, REQ-FLOW-009 |
| `test_read_services.py` | get found / missing (404-002); list passes filter and page through; order is the fake's | REQ-FLOW-005, REQ-FLOW-008, REQ-FLOW-015 |

## Acceptance
`uv run pytest tests/unit/domains/flows -q && uv run mypy src && uv run lint-imports`
