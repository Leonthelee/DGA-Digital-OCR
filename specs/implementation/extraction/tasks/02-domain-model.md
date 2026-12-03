# Task 2: domain model, errors, ports and rules

**Depends on:** 1. **Requirements:** REQ-EXT-005, REQ-EXT-006 (rules), supports all.

Files under `src/domains/extraction/`; frozen dataclasses with `slots=True`, `StrEnum`; standard library only (`hashlib`, `json`, `re`, `unicodedata`, `uuid`); imports from `src.domains.flows` only.

## Files
- `models.py`:
  - `ExtractionState`: `pendingValidation`, `validated`, `rejected`. `ProposalField`: `documentDate`, `fileNumber`, `parties`, `documentType`, `region`, `summary`. `HtrRegionClass`: `handwriting`, `oldHandwriting`. `EvidenceSource`: `ocr`, `htr`. `NodeState`: `completed`, `failed`. `NodeReason`: `modelIntegrityFailed`, `deviceUnavailable`, `timeout`, `invalidOutput`, `processingError`. `ValidationDecision`: `validated`, `rejected`. `ReviewFlag` values are plain strings copied from the vision payload (`handwritingPresent`, ...), kept as `str` (no import of `vision`).
  - `HtrLine(index, box, text, confidence, low_confidence, region_class: HtrRegionClass | None)`, `PageText(page, ocr_text, lines, flags: tuple[str, ...])`, `NodeSummary(state, reason, node_id, node_version, node_content_sha256, model_name, weights_sha256, result_sha256)`, `Evidence(page, source, quote)`, `Proposal(field, value, evidence)`, `ProposalCorrection(field: str, value: str | None)`, `LineCorrection(page, index, text)`, `NewValidation(decision, comment, proposal_corrections, line_corrections)`, `Validation(decision, validated_by, validated_at, comment, proposal_corrections, line_corrections, validated_sha256, idempotency_key, request_sha256)`, `Extraction(job_id, owner, schema_version, state, mode, flow_id, flow_version, input_sha256, output_sha256, pages, htr, analysis, proposals, validation, content_sha256, created_at)`; `mode` is `"normalized"` or `"oldHandwriting"`.
  - `ExtractionInput(job_id, owner, flow_id, flow_version, mode, input_sha256, output_sha256, output_path: Path, completed: tuple[CompletedNode, ...])` (what the OCR job hands over; `CompletedNode` is the type of `flows`).
  - Settings of the nodes: `HtrSettings(weights_sha256, model_name, device, seed, language, raster_dpi, min_line_confidence, regions: frozenset[HtrRegionClass])` and `AiSettings(weights_sha256, model_name, device, seed, prompt_sha256, max_output_tokens, fields: frozenset[ProposalField])`, each with `from_contract(node)`.
  - `RegionBox(region_class: HtrRegionClass | None, box: tuple[float, float, float, float])` (page fractions; `None` class means the whole page), `RenderedRegion(page, region: RegionBox, width, height, rgb: bytes)`, `RecognizedLine(box_px: tuple[float, float, float, float], text, confidence)` (pixels of the crop).
- `errors.py`: `ERROR_PREFIX = "EXT"`; `MalformedRequestError` (400-001), `ExtractionNotFoundError` (404-001, `NotFoundError`), `ExtractionNotPendingError` (409-001), `OwnerCannotValidateError` (409-002), `IdempotencyConflictError` (409-003), `UnsupportedMediaTypeError` (415-001), `InvalidFieldError` (422-001, `list[FieldIssue]`), `InvalidCorrectionError` (422-002, `list[FieldIssue]`), `ExtractionUnavailableError` (503-001, `Retry-After`). Plain exceptions: `ModelIntegrityError`, `DeviceUnavailableError`, `RecognitionError`, `InvalidModelOutputError`, `TextReadError` (the OCR text of a PDF/A could not be read).
- `ports.py`:
  - `ExtractionRepository`: `add(extraction) -> None` (unique `job_id`; a second add for the same job is ignored), `get(job_id) -> Extraction | None`, `set_validation(job_id, validation: Validation, state: ExtractionState) -> Extraction | None` (atomic: only when the stored state is `pendingValidation`; `None` when it was not); raises `ExtractionUnavailableError`.
  - `PdfTextReader`: `async read_pages(path: Path) -> list[str]` (OCR text of each page of the PDF/A; empty string for a page without text); raises `TextReadError`.
  - `RegionRenderer`: `render(path: Path, dpi: int, regions: Mapping[int, Sequence[RegionBox]]) -> AsyncIterator[RenderedRegion]` (crops of the page as displayed; one at a time).
  - `LineRecognizer`: `async prepare(settings: HtrSettings) -> None` (verifies the weights hash, the device, seeds and loads; raises `ModelIntegrityError` or `DeviceUnavailableError`), `async read(region: RenderedRegion, settings: HtrSettings) -> tuple[RecognizedLine, ...]` (raises `RecognitionError`).
  - `LanguageModel`: `async prepare(settings: AiSettings) -> str` (verifies the model file hash and the prompt file hash; returns the prompt text; raises `ModelIntegrityError`) and `async generate(prompt: str, text: str, settings: AiSettings) -> str` (the raw answer; raises `RecognitionError` on a transport failure or timeout, `TimeoutError` is left to the node).
- `rules.py` (pure):
  - `normalize_text(text) -> str`: NFC, whitespace runs to one space, trimmed.
  - `quote_found(quote, page_text) -> bool`: `normalize_text(quote)` is a substring of `normalize_text(page_text)` (case and accents kept).
  - `build_model_input(ocr_pages: Sequence[str], lines_by_page: Mapping[int, Sequence[HtrLine]]) -> str`: the user message of index decision 6.
  - `parse_proposals(raw: str, fields: frozenset[ProposalField]) -> list[Proposal]`: `json.loads` the raw answer (failure, a non-object, a missing `proposals` list, a `value` outside 1 to 500 characters, an evidence list that is empty, a `quote` outside 1 to 200, a `source` other than `ocr`/`htr`, a `page` below 1, or an unknown extra key raises `InvalidModelOutputError`); a proposal whose `field` is not a `ProposalField` value is also invalid output, while a valid field outside `fields` is simply not returned (REQ-EXT-006).
  - `verify_evidence(proposals, ocr_pages, lines_by_page) -> tuple[list[Proposal], int]`: keeps proposals whose every evidence quote is found on the cited page and source (`htr` text = the page's lines joined by a space in index order) and returns the number dropped (index decision 7).
  - `proposal_schema() -> dict[str, JsonValue]`: the JSON Schema sent as Ollama's `format` (object with `proposals` array of `{field (enum), value, evidence[{page, source, quote}]}`, `additionalProperties: false`).
  - `machine_output(pages, proposals, htr, analysis) -> dict[str, JsonValue]` and `content_sha256(...)`: canonical JSON of the machine output with `snake_case` keys (`pages`, `proposals`, `htr`, `analysis`), hashed with `flows.canonical`; `apply_corrections(extraction, new_validation) -> dict[str, JsonValue]` and `validated_sha256(...)`: the record after corrections (the corrections replace a line's text or a proposal's value, or drop the proposal when the value is `None`, a correction for a field with no proposal adds one with empty evidence list) hashed the same way.
  - `validate_corrections(extraction, new_validation) -> list[FieldIssue]`: a `proposal_corrections.field` that is not a `ProposalField`, or a `line_corrections` `(page, index)` that is not in the record, gives a `FieldIssue` with the pointer (`/proposalCorrections/0/field`, `/lineCorrections/1`).

## Tests: `tests/unit/domains/extraction/`
| Test | Setup → expectation | REQ |
|---|---|---|
| `test_rules_evidence.py` | `quote_found` ignores whitespace runs and line breaks, keeps case and accents (`Fecha` is not `fecha`); `verify_evidence` drops a proposal with one missing quote and counts it; keeps the others | REQ-EXT-006 |
| `test_rules_parse.py` | a valid answer parses; each invalid shape raises `InvalidModelOutputError`; a valid field outside the contract's `fields` is dropped, not an error; `proposal_schema` lists the six fields | REQ-EXT-005, REQ-EXT-006 |
| `test_rules_input.py` | `build_model_input` layout with and without HTR lines, deterministic; SHA-256 of the text is stable | REQ-EXT-005 |
| `test_rules_hash.py` | `content_sha256` is independent of key order and changes with one text change; `validated_sha256` differs from it after a correction; corrections applied as described | REQ-EXT-012 |
| `test_rules_corrections.py` | `validate_corrections` pointers for a bad field and a missing line | REQ-EXT-014 |
| `test_errors.py` | codes and statuses | REQ-EXT-010 |

## Acceptance
`uv run pytest tests/unit/domains/extraction -q && uv run mypy src && uv run lint-imports`
