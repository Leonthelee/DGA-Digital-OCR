# Task 5: run engine, pinning and run reading

**Depends on:** 3. **Requirements:** REQ-FLOW-011, REQ-FLOW-012, REQ-FLOW-015, REQ-FLOW-021, REQ-FLOW-022. **Operations:** `getFlowRun`.

Files under `src/domains/flows/`. The engine knows nothing about PDFs, OCR or models: it orders nodes, applies the failure policy and records the manifest. Node behavior lives in the runners of each domain.

## Files
- `errors.py` (add): `PinnedRunMissingError(Exception)`, raised when the engine finds no run row for a job (an internal inconsistency, never an HTTP error).
- `services/pin_active_flow.py`: `PinActiveFlow(registry, flow_id: str)`; `execute() -> PinnedFlow`: `registry.active_flow(flow_id)`; none raises `NoActiveFlowError`; loads its node versions with `registry.get_node_versions(refs)` (one batch). The `ocr` domain calls it when a job is created (REQ-FLOW-011).
- `services/start_flow_run.py`: `StartFlowRun(runs, clock)`; `execute(pinned: PinnedFlow, job_id, owner, requested_mode: RequestedMode, input_sha256) -> None` creates the `FlowRun` (no steps, `mode` `None`) with the flow id, version and `content_sha256` of `pinned.flow`.
- `nodes/mode_router.py`: `ModeRouterNode` (a `NodeRunner`): reads `defaultMode`, `allowCallerMode`, `oldHandwritingPageShare` from `node.params`; takes the vision pages from `context.first_of(NodeKind.VISION_LAYOUT)` only when that entry's outcome is `passed` (its `payload` is the list of annotated pages; each region has the key `class`); calls `choose_mode` (task 3). Returns `NodeResult(ok=True, mode=..., mode_decided_by=..., old_handwriting_page_share=..., payload={"requestedMode", "mode", "modeDecidedBy", "oldHandwritingPageShare"})` (REQ-FLOW-021, REQ-FLOW-022).
- `services/run_flow.py`: `RunFlow(runs: RunRepository, registry: ContractRegistry, hasher: FileHasher, runners: Mapping[NodeKind, NodeRunner], clock, grace_seconds: float)`; `async execute(context: RunContext) -> FlowResult`:
  1. `run = runs.get(context.job_id)` (none raises `PinnedRunMissingError`); load the pinned flow and its node versions with `registry.get_flow_version(run.flow_id, run.flow_version)` and one batch `registry.get_node_versions(...)`. The engine never asks for "the active flow" here: it runs exactly what the job pinned (REQ-FLOW-011, invariant 3).
  2. Positions: the flattened list `head + branches.normalized + branches.old_handwriting + tail`, positions from 0.
  3. Run `head` in order. After the node of kind `modeRouter` ends, set `context.mode` from its result and call `runs.save_mode(job_id, mode, decided_by, share)`; then run the branch of that mode and then `tail`. Every node of the other branch is written `skipped` (REQ-FLOW-021).
  4. For each node: `started_at`; the step input hash is `context.output_sha256` once a node has written the output, else `context.input_sha256`; `runner = runners[node.kind]`; `async with asyncio.timeout(node.timeout_seconds + grace)` around `runner.run(node, context)`, where `grace` is the constructor argument `grace_seconds` (no default in code; the container passes `APP_FLOWS_NODE_GRACE_SECONDS`, never a literal): the nodes that keep their own result when they time out (`vision`, `extraction`) enforce `timeout_seconds` themselves and need those seconds to record it before the engine gives up. `TimeoutError` gives `NodeResult(ok=False, reasons=(StepReason("timeout"),))`; `NodeFailure` gives `StepReason(exc.code)` (default code `processingError`).
  5. A result with `writes_output` true and `ok` true: hash the output once with `hasher.hash_of(context.output_path)`, store it in the context and in the step `output_sha256`.
  6. Outcome by policy (`node.on_failure`): `ok` true → `passed`; `ok` false and `flag` → `flagged`, the flow continues (REQ-FLOW-012); `ok` false and `reject` → `rejected`; `fail` → `failed`; both stop the flow. `result_sha256 = sha256_hex(canonical_json(result.payload))` when the payload is not `None`, else `None`.
  7. After each node: `runs.add_step(...)` and append `CompletedNode` (with the version, `content_sha256`, model name and weights hash of the node's contract) to a new context (`dataclasses.replace`; the context is frozen).
  8. When the flow stops or ends, write every node that did not run as `skipped` (version, content hash, no times, no hashes). `runs.finish(job_id, output_sha256)` (the output hash only when the verdict is `completed`).
  9. Return `FlowResult(verdict, reasons, flow_id, flow_version, mode, completed, output_sha256)` (the flow id and version of the pinned run); `reasons` are those of the node that stopped the flow.
  A failure of a node never raises out of `execute`; only `PinnedRunMissingError` and `RegistryUnavailableError` do.
- `services/get_flow_run.py`: `GetFlowRun(runs)`; `execute(owner: str, job_id: str) -> FlowRun`: a `job_id` that is not a UUID, a missing run or `run.owner != owner` all raise `RunNotFoundError` (FLOW-404-001) (REQ-FLOW-015).
- `ports.py`: already holds `FileHasher.hash_of` and `ContractRegistry.get_node_versions` (task 2); use them.

## Tests: `tests/unit/domains/flows/`
Fakes in the test: registry, run repository (records calls), hasher (returns `"h-" + path name`), runners as small async classes.
| Test | Setup → expectation | REQ |
|---|---|---|
| `test_run_flow.py` | the bootstrap flow with passing runners → verdict `completed`, one step per node in position order, the other branch `skipped`, `finish` called with the output hash | REQ-FLOW-012, REQ-FLOW-021 |
| same file | a runner of a `reject` node returns `ok=False` → verdict `rejected`, later nodes `skipped`, reasons carried; a `fail` node → `failed`; a `flag` node → step `flagged`, flow `completed` | REQ-FLOW-012 |
| same file | a runner raises `NodeFailure("x")` → reason `x`, policy applied; a runner sleeping past `timeout_seconds` (1) with `grace_seconds=0` → reason `timeout` | REQ-FLOW-012 |
| same file | the registry also holds a newer active flow and a newer node version → the engine ran exactly the pinned versions, steps carry the pinned `content_sha256` | REQ-FLOW-011 |
| same file | `requested_mode` `oldHandwriting` with `allowCallerMode` false and vision share below the threshold → `normalized` branch ran, run keeps `requested_mode` `oldHandwriting` and `mode` `normalized`, `mode_decided_by` `router` | REQ-FLOW-022, REQ-FLOW-021 |
| same file | step hashes: input hash before the output exists is the job input hash, after the `ocr` node it is the output hash; `result_sha256` equals the hash of the canonical payload | REQ-FLOW-012 |
| `test_mode_router.py` | the three rules through the node, with vision `passed`, `flagged` and absent | REQ-FLOW-021 |
| `test_pin_and_get_run.py` | `PinActiveFlow` with no active flow → `NoActiveFlowError`; with one → pinned nodes; `GetFlowRun` own run → run; stranger, missing and `"not-a-uuid"` → the same `RunNotFoundError` | REQ-FLOW-011, REQ-FLOW-015 |

## Acceptance
`uv run pytest tests/unit/domains/flows -q && uv run mypy src && uv run lint-imports`
