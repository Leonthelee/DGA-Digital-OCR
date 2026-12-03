# Task 2: domain model, errors, ports and region rules

**Depends on:** 1. **Requirements:** REQ-VIS-003, REQ-VIS-004.

Files under `src/domains/vision/`; frozen dataclasses with `slots=True`, `StrEnum`; standard library only. Imports from `src.domains.flows` are allowed (and only from it).

## Files
- `models.py`:
  - `VisionClass(StrEnum)`: values `handwriting`, `oldHandwriting`, `typewritten`, `stamp`, `seal`, `signature`, `table`, `drawing`, `damage` (this is the sort order of regions by class: the declaration order).
  - `AnnotationState`: `pending`, `completed`, `failed`, `notRun`. `AnnotationReason`: `modelIntegrityFailed`, `deviceUnavailable`, `timeout`, `processingError`. `ReviewFlag`: `handwritingPresent`, `fineDetailSuggested`, `damagePresent`, `authenticityMarksPresent`.
  - `Region(klass: VisionClass, box: tuple[float, float, float, float], confidence: float)`; `PageAnnotation(page: int, regions: tuple[Region, ...], flags: tuple[ReviewFlag, ...])`.
  - `Annotations(job_id, owner, state, reason, node_version, node_content_sha256, model_name, weights_sha256, device, pages, result_sha256, created_at, completed_at)`; `device` is `"cpu"` or `"cuda"`.
  - `DetectorSettings(weights_sha256, model_name, device, seed, raster_dpi, image_size, confidence_threshold, iou_threshold, classes: frozenset[VisionClass])` with `from_contract(node: NodeContractVersion) -> DetectorSettings` (params `rasterDpi`, `imageSize`, `confidenceThreshold`, `iouThreshold`, `classes`; `model` and `determinism` of the contract).
  - `RenderedPage(page: int, width: int, height: int, rgb: bytes)` (no numpy in the domain) and `RawDetection(class_name: str, box_px: tuple[float, float, float, float], confidence: float)`.
- `errors.py`: `ERROR_PREFIX = "VIS"`; `AnnotationsNotFoundError(NotFoundError)` `VIS-404-001` (job missing, other owner or not a UUID: one answer); `AnnotationRegistryUnavailableError(UnavailableError)` `VIS-503-001` with `Retry-After`. The generic `000`/`500-001` come from the shared handlers. Plain exceptions (not HTTP): `ModelIntegrityError`, `DeviceUnavailableError`, `DetectionError`, each mapped to a reason by the node.
- `ports.py`:
  - `AnnotationRepository`: `save(annotations: Annotations) -> None` (insert; one per job; a second save for the same job is ignored), `get(job_id: str) -> Annotations | None`; raises `AnnotationRegistryUnavailableError`.
  - `PageRenderer`: `render(path: Path, dpi: int) -> AsyncIterator[RenderedPage]` (pages as displayed, after `/Rotate`, one at a time).
  - `Detector`: `async prepare(settings: DetectorSettings) -> None` (verifies the weights hash, checks the device, loads the model, applies the determinism settings; raises `ModelIntegrityError` or `DeviceUnavailableError`) and `async detect(page: RenderedPage, settings: DetectorSettings) -> tuple[RawDetection, ...]` (raises `DetectionError`).
- `rules.py` (pure):
  - `normalize_regions(detections: Sequence[RawDetection], width: int, height: int, settings: DetectorSettings) -> tuple[Region, ...]` (REQ-VIS-003): drop a detection whose class name is not a `VisionClass`, whose class is not in `settings.classes`, or whose confidence is below `confidence_threshold`; convert the pixel box to fractions of the page (`left/width`, ...), clamp to 0..1, round to 4 decimals; drop a box that is no longer `left < right` and `top < bottom` after rounding (invariant 3 of `model.md`); round the confidence to 3 decimals; sort by class (declaration order), then `top`, then `left`.
  - `review_flags(regions: Sequence[Region], fine_detail: bool) -> tuple[ReviewFlag, ...]` (REQ-VIS-004), sorted by value: `handwritingPresent` when a `handwriting` or `oldHandwriting` region exists; `fineDetailSuggested` when a `table` or `drawing` exists and `fine_detail` is false; `damagePresent` for `damage`; `authenticityMarksPresent` for `stamp`, `seal` or `signature`. No other flag.
  - `annotations_payload(pages: Sequence[PageAnnotation]) -> list[JsonValue]`: the canonical shape `[{"page": n, "regions": [{"class": "...", "box": [l, t, r, b], "confidence": c}], "flags": ["..."]}]` that is both the `NodeResult.payload` and, hashed with `flows.canonical.result_sha256`, the `result_sha256` of the annotations (decision: the step `resultSha256` equals the annotations `resultSha256`).

## Tests: `tests/unit/domains/vision/`
| Test | Setup → expectation | REQ |
|---|---|---|
| `test_normalize_regions.py` | pixel box to fractions rounded to 4 decimals; confidence rounded to 3; a box beyond the page is clamped; below threshold, class not in the contract and an unknown class name dropped; zero-width box dropped; order by class, top, left | REQ-VIS-003 |
| `test_review_flags.py` | each rule alone, `fineDetailSuggested` off when `fine_detail` is true, no flag on an empty page, two rules together sorted | REQ-VIS-004 |
| `test_models.py` | `DetectorSettings.from_contract` reads every parameter; `annotations_payload` is stable (same input, same `result_sha256`) and uses the key `class` | REQ-VIS-003 |
| `test_errors.py` | codes and statuses of the two classes | REQ-VIS-011 |

## Acceptance
`uv run pytest tests/unit/domains/vision -q && uv run mypy src && uv run lint-imports`
