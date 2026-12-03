# Task 9: wiring

**Depends on:** 6, 7, 8. **Requirements:** REQ-FLOW-011, REQ-FLOW-016 (reachable end to end), supports every operation.

## Files
- `src/container.py` (add; same style: `lru_cache` factories, no logic):
  - `get_contract_registry() -> PostgresContractRegistry` (`postgres.session_factory(get_engine())`, `settings.retry_after_seconds`), `get_run_repository() -> PostgresRunRepository`, `get_model_store() -> DiskModelStore(Path(settings.model_dir))`, `get_file_hasher() -> DiskFileHasher`.
  - Services: `get_create_node_contract_version()`, `get_get_node_contract_version()`, `get_list_node_contract_versions()`, `get_decide_node_contract_version()`, `get_create_flow_version()`, `get_get_flow_version()`, `get_list_flow_versions()`, `get_decide_flow_version()`, `get_get_flow_run()`. `max_timeout_seconds` is `settings.ocr_job_timeout_seconds` as an `int`.
  - `get_pin_active_flow()` (`PinActiveFlow(registry, settings.flows_ocr_flow_id)`), `get_start_flow_run()`.
  - `get_node_runners() -> dict[NodeKind, NodeRunner]`: for now only `NodeKind.MODE_ROUTER: ModeRouterNode()`; `ocr` task 9, `vision` task 8 and `extraction` task 9 each add the runners of their kinds here. `get_run_flow() -> RunFlow(runs=..., registry=..., hasher=..., runners=get_node_runners(), clock=_now, grace_seconds=settings.flows_node_grace_seconds)`.
- `src/main.py`: import `router as flows_router` from `src.adapters.flows.http.router` and `ERROR_PREFIX as FLOW_ERROR_PREFIX` from `src.domains.flows.errors`; append to `DOMAINS`: `DomainRoute(name="flows", error_prefix=FLOW_ERROR_PREFIX, router=flows_router, title="Flows API", api_version="1.0.0")` (info of `specs/design/flows/openapi.yaml`). Readiness stays as is: the contract registry shares the Postgres engine already checked by `job_registry`.
- Adapt the shared integration tests that list the domains (`tests/integration/test_multi_domain.py`, `test_readiness.py`, `test_error_conventions.py`) so they know `flows` as well as `ocr`.

## Tests
- `tests/integration/test_flows_app.py`: the app starts with fakes for the registry and runs, `/flows/v1/docs` and `/flows/v1/openapi.json` answer, `/flows/v1/healthz/liveness` is 200, an unknown path answers `FLOW-404-000`, a wrong method `FLOW-405-000`. `@pytest.mark.req("REQ-FLOW-016")` on the 401 check of a protected route through the whole app.
- `tests/integration/test_openapi_contract.py` passes for `flows` (routes, methods, `operationId`, parameters, response codes, schema shape).

## Acceptance
`uv run pytest tests/unit tests/integration -m "not ocr_tools" -q && uv run mypy src && uv run lint-imports`
