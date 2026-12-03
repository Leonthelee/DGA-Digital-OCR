# Task 8: wiring

**Depends on:** 4, 5, 7, `ocr` 10. **Requirements:** REQ-VIS-006 (device check at startup), supports REQ-VIS-001, REQ-VIS-010 end to end.

## Files
- `src/container.py` (add, same style):
  - `get_page_renderer() -> PdfiumRenderer(anyio.CapacityLimiter(settings.ocr_max_running_jobs))`, `get_gpu_turn() -> GpuTurn()`, `get_detector() -> UltralyticsDetector(get_model_store(), get_gpu_turn())`, `get_annotation_repository() -> PostgresAnnotationRepository(postgres.session_factory(get_engine()), settings.retry_after_seconds)`.
  - `get_get_vision_annotations() -> GetVisionAnnotations(runs=get_run_repository(), registry=get_contract_registry(), annotations=get_annotation_repository())`.
  - `get_node_runners()` (of `flows` task 9, extended by `ocr` task 9) gains `NodeKind.VISION_LAYOUT: VisionLayoutNode(renderer=..., detector=..., annotations=..., clock=_now)`.
  - `log_device_check()`: when `settings.vision_device_check` is true, logs `vision_device_check` with `describe_devices()` once (never fails the start).
- `src/main.py`: `DomainRoute(name="vision", error_prefix=VIS_ERROR_PREFIX, router=vision_router, title="Vision API", api_version="1.0.0")` appended to `DOMAINS`; the lifespan calls `log_device_check()` before the workers start.
- Adapt the shared integration tests that list the domains (`test_multi_domain.py`, `test_readiness.py`, `test_error_conventions.py`).

## Tests
- `tests/integration/test_vision_app.py`: the app starts with fakes, `/vision/v1/docs` answers, unknown path `VIS-404-000`.
- `tests/integration/test_openapi_contract.py` passes for `vision`.
- `tests/unit/test_container_vision.py`: `get_node_runners()` has an entry for every kind implemented so far (`modeRouter`, the six of `ocr`, `visionLayout`), and the device check logs once when the setting is true and never when false. `@pytest.mark.req("REQ-VIS-006")` on the second.

## Acceptance
`uv run pytest tests/unit tests/integration -m "not ocr_tools and not vision_tools" -q && uv run mypy src && uv run lint-imports`
