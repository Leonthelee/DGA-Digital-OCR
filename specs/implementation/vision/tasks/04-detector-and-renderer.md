# Task 4: page renderer, detector and device check

**Depends on:** 2. **Requirements:** REQ-VIS-001, REQ-VIS-003 (real boxes), REQ-VIS-005, REQ-VIS-006, REQ-VIS-008, REQ-VIS-013, REQ-VIS-017.

Rules to read first: `.claude/rules/coding.md` (async, no blocking calls: heavy work in a thread with a limiter) and `security-coding.md`.

## Files under `src/repositories/vision/`
- `pdfium_renderer.py`: `PdfiumRenderer(limiter: anyio.CapacityLimiter)` implementing `PageRenderer`. `render(path, dpi)` is an async generator: opens the PDF with `pypdfium2.PdfDocument`, and for each page, in a worker thread (`anyio.to_thread.run_sync(..., limiter=limiter)`), renders at `scale = dpi / 72` (pypdfium2 applies `/Rotate`, so the image is the page as displayed), converts to RGB and yields `RenderedPage(page, width, height, rgb bytes)`; the page and the document are closed even when the consumer stops early. Never Ghostscript (REQ-VIS-001). Any pypdfium2 error raises `DetectionError`.
- `src/infrastructure/gpu.py` (shared with `extraction`, no framework import): `GpuTurn` with two `asynccontextmanager`s:
  - `torch_section(device: str)`: takes one process-wide `asyncio.Lock` shared by every PyTorch user (the detector here, Kraken in `extraction`) **for every device, `cpu` included**, because the seeds of `random`, `numpy` and `torch` are process state: with more than one worker, two inferences would overwrite each other's seeds and break determinism (REQ-VIS-008). For `cuda` it also takes the GPU lock (below). Lock order is always torch lock first, then GPU lock.
  - `hold(device: str)`: for `cuda` only, the process-wide GPU `asyncio.Lock`, so one GPU model works at a time (16 GB of VRAM, `extraction` index decision 9; used directly by the Ollama call, which is not PyTorch); for `cpu` it does nothing.
  Unit test `tests/unit/infrastructure/test_gpu.py` (no `REQ` marker): two `torch_section("cpu")` users never overlap; `hold("cpu")` users do; a `torch_section("cuda")` user and a `hold("cuda")` user never overlap; no deadlock when both orders are used by many tasks.
- `ultralytics_detector.py`: `UltralyticsDetector(store: ModelStore, gpu_turn: GpuTurn)` implementing `Detector`. Loading (`prepare`) and every inference (`detect`) run inside `gpu_turn.torch_section(settings.device)`, and `detect` applies the seeds and deterministic settings (step 3 below) at its start, inside the section, so seed and inference are atomic even with several workers:
  - `prepare(settings)`:
    1. Verify the weights (REQ-VIS-005): `path = store.path_of(settings.weights_sha256)`; `FileNotFoundError` raises `ModelIntegrityError`; then hash the file itself in 1 MiB blocks (the store's cache is not trusted here) and compare with `settings.weights_sha256`; a mismatch raises `ModelIntegrityError` and the weights are not loaded.
    2. Device (REQ-VIS-006): for `cuda`, `torch.cuda.is_available()` must be true, else `DeviceUnavailableError`; there is no fallback to `cpu`. For `cpu`, nothing to check.
    3. Determinism (REQ-VIS-008): `random.seed(seed)`, `numpy.random.seed(seed)`, `torch.manual_seed(seed)`, `torch.cuda.manual_seed_all(seed)`, `torch.use_deterministic_algorithms(True)`, `torch.backends.cudnn.deterministic = True`, `torch.backends.cudnn.benchmark = False`. `CUBLAS_WORKSPACE_CONFIG` is set by the image `ENV`; the code never touches `os.environ`.
    4. Load `YOLO(str(path), task="detect")` once per `(weights_sha256, device)` and keep it; check that its class names are a subset of the nine vision names, otherwise log `unknown_class_dropped` per unknown name when detecting. The weights file is a pickle-based PyTorch file: it is loaded only after its SHA-256 matched a hash that a four-eyes `flows` approval pinned, never from any other path (`security-coding.md`).
  - `detect(page, settings)`: one inference at a time (an `asyncio.Lock`; also keeps the output deterministic), in a worker thread: build the array from `page.rgb`, give Ultralytics the BGR order it expects, call `model.predict(source=array, imgsz=settings.image_size, conf=settings.confidence_threshold, iou=settings.iou_threshold, device=settings.device, half=False, verbose=False)` and return `RawDetection(names[cls], (x1, y1, x2, y2), conf)` in pixels of the rendered page; failures raise `DetectionError` `from exc`. Ultralytics is configured so that nothing is downloaded or plotted (`YOLO_OFFLINE` from the image, no `plots`, no `amp` check); a blocked network never changes the result (REQ-VIS-017).
  - No image, array or box list is logged (REQ-VIS-013).
- `device_check.py`: `describe_devices() -> dict[str, object]` returns `{"cuda_available": bool, "device_name": str | None}` from `torch`; used by the container at startup when `APP_VISION_DEVICE_CHECK` is true (task 8), only to log it.

## Tests (marker `vision_tools`: they import torch and ultralytics; they run in the test image, task 9 builds it; on a host without those libraries they are reported as not run, never as passed)
| Test | Setup → expectation | REQ |
|---|---|---|
| `tests/integration/repositories/vision/test_pdfium_renderer.py` | a two-page PDF built with the helpers of `tests/fixtures/ocr/pdfs.py`, page 2 with `/Rotate 90`: pages come in order, sizes are inches times dpi, page 2 has width and height swapped; closing the generator early closes the document | REQ-VIS-001 |
| `tests/integration/repositories/vision/test_ultralytics_detector.py` | an untrained model built with `YOLO("yolov8n.yaml")` and saved as `tmp/<sha256>.pt`: `prepare` loads it; the detections are mapped to `RawDetection` with pixel boxes (monkeypatch `predict` for a canned result) | REQ-VIS-003 |
| same file | one flipped byte in the file → `ModelIntegrityError` and no `YOLO(...)` call (spy); missing file → `ModelIntegrityError` | REQ-VIS-005 |
| same file | `device="cuda"` on a host without GPU → `DeviceUnavailableError` (skipped when `torch.cuda.is_available()`) | REQ-VIS-006 |
| same file | sockets blocked with `tests/network_guard.py`: `prepare` and `detect` still work | REQ-VIS-017 |
| same file | `detect` seeds at its start: with two concurrent `detect` calls on `cpu` (two tasks, a spy on the seeding function) the seeding and the inference of one never interleave with the other's, and two sequential calls with equal input give equal detections | REQ-VIS-008 |
| same file | structlog output of a full run contains no box values and no bytes | REQ-VIS-013 |
| `tests/unit/repositories/vision/test_device_check.py` | `describe_devices` with `torch` replaced by a fake | REQ-VIS-006 |

The determinism of real detections (same `result_sha256` twice) is proven in task 6 with trained weights.

## Acceptance
`uv run pytest tests/unit/repositories/vision -q && uv run mypy src && uv run lint-imports`, and `docker build --target test -t ocr-test . && docker run --rm ocr-test pytest -m vision_tools tests/integration/repositories/vision -q`.
