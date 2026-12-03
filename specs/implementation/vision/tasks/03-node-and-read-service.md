# Task 3: the `visionLayout` node and the read service

**Depends on:** 2. **Requirements:** REQ-VIS-001, REQ-VIS-002, REQ-VIS-007, REQ-VIS-010, REQ-VIS-011, REQ-VIS-013. **Operations:** `getVisionAnnotations`.

## Files under `src/domains/vision/`
- `nodes/vision_layout.py`: `VisionLayoutNode(renderer: PageRenderer, detector: Detector, annotations: AnnotationRepository, clock)`, a `flows.ports.NodeRunner`. `async run(node, context) -> NodeResult`:
  1. `settings = DetectorSettings.from_contract(node)`.
  2. Inside `asyncio.timeout(node.timeout_seconds)` (the node owns its timeout, `flows` index decision 10):
     - `await detector.prepare(settings)`; `ModelIntegrityError` ends with reason `modelIntegrityFailed`, `DeviceUnavailableError` with `deviceUnavailable` (REQ-VIS-005, REQ-VIS-006 live in the repository);
     - for each page of `renderer.render(context.input_path, settings.raster_dpi)` (the input PDF; never the output): `detector.detect`, `normalize_regions`, `review_flags(regions, context.fine_detail)`, collecting `PageAnnotation`s in page order; the rendered page is released as soon as its detections are taken (REQ-VIS-013);
     - build the payload with `annotations_payload`, `result_sha256` with `flows.canonical.result_sha256`.
  3. Success: `annotations.save(Annotations(state=completed, result_sha256, pages, node_version, node_content_sha256, model_name, weights_sha256, device, owner=context.owner, created_at, completed_at))`; return `NodeResult(ok=True, payload=payload)`.
  4. Any failure (`TimeoutError` → `timeout`, `DetectionError`, `OSError` or an unexpected error from the renderer → `processingError`, the two reasons above): save `Annotations(state=failed, reason=..., pages=(), result_sha256=None)` and return `NodeResult(ok=False, reasons=(StepReason(reason),), payload={"reason": reason})`. The `flag` policy of the contract keeps the job going and the step `flagged`; the OCR job ends in the state it would have reached without the node (REQ-VIS-007). If `annotations.save` itself raises, let it escape as `NodeFailure("processingError")`.
  5. The node has no port that writes PDFs: it cannot change the job's file (REQ-VIS-002). Logs carry `job_id`, state, reason, region counts per class and the hashes (REQ-VIS-013), never an image, a box list or a file name.
- `services/get_vision_annotations.py`: `GetVisionAnnotations(runs: RunRepository, registry: ContractRegistry, annotations: AnnotationRepository)`; `async execute(owner: str, job_id: str) -> Annotations`:
  1. A `job_id` that is not a UUID, a run that does not exist or `run.owner != owner` raise `AnnotationsNotFoundError` (VIS-404-001) (REQ-VIS-011).
  2. The pinned flow (`registry.get_flow_version(run.flow_id, run.flow_version)`) and its node versions (`get_node_versions` of the head): when no node of kind `visionLayout` is in the head, answer a synthetic `Annotations(state=notRun, pages=())`.
  3. Stored annotations → return them (`completed` or `failed`).
  4. None stored: a run step of kind `visionLayout` with outcome `skipped` → `notRun`; a step with any other outcome (the node ran but could not save) → `failed` with reason `processingError`; no step yet → `pending` (REQ-VIS-010).
  The synthetic answers carry the job id and no model attributes (`modelName` and the other node fields are `null`; the contract's schema allows it, open `openapi.yaml`).

## Tests: `tests/unit/domains/vision/` with in-test fakes (renderer yields small `RenderedPage`s, detector returns canned detections, repository dict, flows ports as fakes)
| Test | Setup → expectation | REQ |
|---|---|---|
| `test_vision_node.py` | two pages with a stamp and a table → `completed`, payload shape, flags `authenticityMarksPresent` and (job without `fineDetail`) `fineDetailSuggested`, `result_sha256` equals the hash of the payload, saved once | REQ-VIS-001 |
| same file | the renderer is called with the contract's `raster_dpi` and the input path, never the output path; the node has no write port (inspect the constructor arguments) | REQ-VIS-001, REQ-VIS-002 |
| same file | `prepare` raises `ModelIntegrityError` → saved `failed` `modelIntegrityFailed`, `ok=False`, no page rendered; `DeviceUnavailableError` → `deviceUnavailable`; a detector that sleeps past a 1 s contract timeout → `timeout`; `DetectionError` → `processingError` | REQ-VIS-007 |
| same file | the log of a run holds the job id, counts per class and hashes and none of the box values or bytes (capture structlog output) | REQ-VIS-013 |
| `test_get_vision_annotations.py` | completed row returned; job with a flow without the node → `notRun`; step `skipped` → `notRun`; no row and no step → `pending`; step flagged and no row → `failed` `processingError`; stranger, unknown and `"x"` → the same `AnnotationsNotFoundError` | REQ-VIS-010, REQ-VIS-011 |

## Acceptance
`uv run pytest tests/unit/domains/vision -q && uv run mypy src && uv run lint-imports`
