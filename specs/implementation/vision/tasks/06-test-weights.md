# Task 6: deterministic test weights and synthetic pages

**Depends on:** 4. **Requirements:** REQ-VIS-008 (determinism with real weights), supports REQ-VIS-001 to REQ-VIS-004 tests with real detections.

Design decisions 12 and 13 (`specs/design/vision/dependencies.md`): the CI and local weights come from a tiny model trained deterministically on synthetic pages by a script; only the script and the SHA-256 of its output are committed. No real DGA document is used anywhere.

## Files
- `tests/fixtures/vision/synthetic.py` (Pillow only, pure and seeded): `draw_page(spec: PageSpec, size=(640, 640)) -> tuple[Image, list[Label]]` where a `PageSpec` lists regions of the nine classes with simple, easy-to-learn shapes on a white page (examples: `stamp` a filled dark circle with a ring, `seal` a double ring, `signature` a scribble polyline, `table` a grid of lines, `drawing` crossing diagonal lines in a box, `damage` a large gray blotch, `typewritten` rows of small black rectangles, `handwriting` a wavy line, `oldHandwriting` a wavy line with a slant and a different stroke width) and returns the YOLO labels (class index, normalized center and size). `make_dataset(directory, count, seed)` writes `images/` and `labels/` and a `data.yaml` (class names in `VisionClass` order). `build_pdf(spec, path)` wraps the drawn image as the full-page scan of a one-page PDF with the helper of `tests/fixtures/ocr/pdfs.py` (`scan(...)`), at 300 dpi gray or RGB, so e2e and unit tests can create "a page with a stamp and a table".
- `scripts/build_vision_test_weights.py`: `uv run python scripts/build_vision_test_weights.py [--update]`:
  1. generates a dataset of 300 pages with seed 0 in a temp folder;
  2. trains from scratch (`YOLO("yolov8n.yaml")`, no pretrained file, nothing downloaded) with `device="cpu"`, `imgsz=320`, `epochs` a few dozen, `batch=16`, `seed=0`, `deterministic=True`, `workers=0`, `amp=False`, `plots=False`, `val=False`, `augment`-type options off where Ultralytics allows (no mosaic, no random flips), all fixed in constants of the script;
  3. saves the final weights, computes their SHA-256 and copies them to `tests/fixtures/vision/models/<sha256>.pt`;
  4. compares the SHA-256 with the one in `tests/fixtures/vision/weights.sha256` (committed, one line); different → exit 1 with both values, unless `--update`, which rewrites the file;
  5. prints, for a fixed set of held-out synthetic pages, the classes found, and exits 1 if the stamp and table pages do not give `stamp` and `table`.
  The script runs inside the test image (`docker run --rm -v ...`) so the hash is the one of the project's CPU build (open question 2 of the index). It imports `ultralytics` (allowed in `scripts/`; the `ruff` rule `T201` is already ignored there).
- `tests/fixtures/vision/weights.sha256`: the committed hash (created with `--update` the first time and reviewed).
- `tests/fixtures/vision/contracts.py`: `visionlayout_request(weights_sha256) -> dict`: the JSON body for `createNodeContractVersion` of `visionLayout` `1.0.0` with the lowest bounds that `flows/model.md` allows, which suit the tiny model and keep tests fast (`rasterDpi` 72, `imageSize` 320, `confidenceThreshold` 0.25, `iouThreshold` 0.5, all nine classes; the production defaults of the design are 150 and 1280 and belong to the real contract), `determinism` seed 0, device `cpu`, `model.name` `yolo-dga-layout`, `license` `AGPL-3.0-only`; and `golden_pages()` listing the synthetic PDFs of the golden set of the e2e tests.

## Tests: `tests/integration/repositories/vision/test_trained_weights.py` (marker `vision_tools`; skipped with a visible reason when `tests/fixtures/vision/models/<hash>.pt` does not exist, never reported as passed)
| Test | Setup → expectation | REQ |
|---|---|---|
| committed hash | the file named by `weights.sha256` exists and its content hashes to that name | REQ-VIS-008 |
| detections | `UltralyticsDetector` with the contract of `contracts.py` on the synthetic stamp page and table page finds `stamp` and `table`; `normalize_regions` boxes lie inside the page | REQ-VIS-001, REQ-VIS-003 |
| determinism | the node (real renderer, detector, an in-memory repository) over the same PDF twice gives equal `result_sha256` | REQ-VIS-008 |
| flags | the page with a stamp and a table gives `authenticityMarksPresent` and `fineDetailSuggested` | REQ-VIS-004 |
| `tests/unit/fixtures/test_synthetic.py` (plain unit test, Pillow only) | `draw_page` is deterministic (same spec, same bytes), labels lie in 0..1, `build_pdf` produces a one-page PDF | none |

## Acceptance
Inside the test image, with the models folder mounted so the file survives between runs: `docker run --rm -v "$PWD/tests/fixtures/vision:/app/tests/fixtures/vision" ocr-test python scripts/build_vision_test_weights.py && docker run --rm -v "$PWD/tests/fixtures/vision:/app/tests/fixtures/vision" ocr-test pytest -m vision_tools tests/integration/repositories/vision/test_trained_weights.py -q`; on the host: `uv run pytest tests/unit/fixtures -q`.
