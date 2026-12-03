# Task 4: the `htr` and `aiAnalysis` nodes

**Depends on:** 2. **Requirements:** REQ-EXT-001, REQ-EXT-002, REQ-EXT-003, REQ-EXT-004, REQ-EXT-005, REQ-EXT-006, REQ-EXT-007, REQ-EXT-017.

Files under `src/domains/extraction/nodes/`, each a `flows.ports.NodeRunner`. Neither node has a port that writes a PDF (REQ-EXT-002): text goes only into the `NodeResult` payload, which the OCR job later hands to `StoreExtraction`. Both own their timeout (`asyncio.timeout(node.timeout_seconds)`, `flows` index decision 10). Expected failures return `NodeResult(ok=False, ...)`; the `flag` policy of both contracts keeps the job going and the step `flagged`. Logs carry `job_id`, state, reason, counts and hashes, never text, lines, values or quotations (REQ-EXT-017).

## `htr.py`: `HtrNode(renderer: RegionRenderer, recognizer: LineRecognizer)`
`async run(node, context) -> NodeResult`:
1. `settings = HtrSettings.from_contract(node)`.
2. Which regions to read (REQ-EXT-001): the `visionLayout` entry of `context.first_of(NodeKind.VISION_LAYOUT)` when its outcome is `passed`: from its payload (list of pages, each region with `class` and `box`) the regions whose class is in `settings.regions`; a page without such a region is not read. When the entry is absent or not `passed`, every page is read whole (`RegionBox(None, (0, 0, 1, 1))`); the number of pages is the `pageCount` of the `pdfInspect` entry's payload.
3. `await recognizer.prepare(settings)` then, for each crop yielded by `renderer.render(context.output_path, settings.raster_dpi, regions_by_page)` (the PDF/A output; the crop is released after reading): `recognizer.read`; map each `RecognizedLine` to page fractions (`box_px` relative to the crop, crop placed at the region's fractions), round the box to 4 decimals and the confidence to 3, `low_confidence = confidence < min_line_confidence`, `region_class` from the region.
4. Per page sort lines by top, then left (rounded values) and number them from 0 (`index`).
5. Success: `NodeResult(ok=True, payload={"pages": [{"page", "lines": [{"index", "box", "text", "confidence", "lowConfidence", "regionClass"}]}]})`. Same input, contract and device give the same payload bytes (REQ-EXT-004): no clock, no randomness, deterministic ordering.
6. Failures (REQ-EXT-003): `ModelIntegrityError` → `modelIntegrityFailed`; `DeviceUnavailableError` → `deviceUnavailable`; `TimeoutError` → `timeout`; `RecognitionError` or any renderer `OSError` → `processingError`. Each returns `ok=False`, `reasons=(StepReason(reason),)`, `payload={"reason": reason}`; the record then has empty `lines` (task 3).

## `ai_analysis.py`: `AiAnalysisNode(language_model: LanguageModel, text_reader: PdfTextReader)`
`async run(node, context) -> NodeResult`:
1. `settings = AiSettings.from_contract(node)`.
2. `ocr_pages = await text_reader.read_pages(context.output_path)`; the HTR lines per page from the `htr` entry when `passed` and `context.mode` is `oldHandwriting` (payload `pages[].lines`), else none. Text = `rules.build_model_input(...)` (REQ-EXT-005).
3. `prompt = await language_model.prepare(settings)` (verifies the model file and the prompt file by SHA-256, REQ-EXT-007); `raw = await language_model.generate(prompt, text, settings)`; `proposals = rules.parse_proposals(raw, settings.fields)`; `kept, dropped = rules.verify_evidence(proposals, ocr_pages, lines_by_page)` (REQ-EXT-006); log `proposals_dropped` with the count.
4. Success: `NodeResult(ok=True, payload={"proposals": [{"field", "value", "evidence": [{"page", "source", "quote"}]}]})`.
5. Failures: `ModelIntegrityError` → `modelIntegrityFailed`; `InvalidModelOutputError` → `invalidOutput`; `TimeoutError` → `timeout`; `RecognitionError`, `TextReadError`, `OSError` → `processingError`; always `ok=False`, `payload={"reason": reason}`; the state of the OCR job never changes because of this node (REQ-EXT-007).
6. A node `aiAnalysis` is the last node of its branch (composition rule), so it sees the final `htr` result.

## Tests: `tests/unit/domains/extraction/` (fakes for the ports)
| Test | Setup → expectation | REQ |
|---|---|---|
| `test_htr_node.py` | vision `passed` with `handwriting` and `typewritten` regions, contract `regions` = `handwriting` → only the handwriting crops are rendered at the contract's dpi from the output path; lines mapped to page fractions, rounded, ordered, indexed, `lowConfidence` below the threshold | REQ-EXT-001 |
| same file | no vision entry → whole pages (page count from `pdfInspect`); vision `flagged` → whole pages | REQ-EXT-001 |
| same file | the node has no write port and never opens the input path for writing (constructor inspection) | REQ-EXT-002 |
| same file | the four failures map to their reasons with `ok=False` and no lines; a slow recognizer past a 1 s timeout → `timeout` | REQ-EXT-003 |
| same file | two runs over the same fakes give an equal canonical payload hash | REQ-EXT-004 |
| `test_ai_analysis_node.py` | the fake model returns a valid answer → proposals kept; the fake `generate` receives the prompt text of `prepare` and `build_model_input` text, the contract seed and max tokens (spy) | REQ-EXT-005 |
| same file | a field outside `fields`, a proposal whose quote is not in the page, a proposal with an `htr` quote when the mode is `normalized` → dropped, count logged; kept ones intact | REQ-EXT-006 |
| same file | `prepare` raises `ModelIntegrityError` → `modelIntegrityFailed` and `generate` never called; malformed JSON → `invalidOutput`; timeout → `timeout`; the result is `ok=False` (flag) and nothing else changes | REQ-EXT-005, REQ-EXT-007 |
| both files | captured logs contain no fixture text | REQ-EXT-017 |

## Acceptance
`uv run pytest tests/unit/domains/extraction -q && uv run mypy src && uv run lint-imports`
