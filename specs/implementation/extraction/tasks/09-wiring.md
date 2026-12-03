# Task 9: wiring

**Depends on:** 5, 6, 8, `ocr` 10. **Requirements:** REQ-EXT-009 (readiness of the store), supports REQ-EXT-001, REQ-EXT-005, REQ-EXT-010, REQ-EXT-012 end to end.

## Files
- `src/container.py` (add, same style; the store factories already exist from task 6):
  - `get_region_renderer() -> PdfiumRegionRenderer(limiter)`, `get_line_recognizer() -> KrakenRecognizer(get_model_store(), get_gpu_turn())`, `get_ollama_client() -> OllamaClient(settings.llm_url, connect_timeout_seconds=settings.resilience.http.connect_timeout_seconds, read_timeout_seconds=settings.llm_timeout_seconds)`, `get_language_model() -> OllamaLanguageModel(get_ollama_client(), get_model_store(), get_gpu_turn())`.
  - `get_get_extraction()`, `get_create_extraction_validation()` (`CreateExtractionValidation(extractions=..., clock=_now)`).
  - `get_node_runners()` gains `NodeKind.HTR: HtrNode(renderer=get_region_renderer(), recognizer=get_line_recognizer())` and `NodeKind.AI_ANALYSIS: AiAnalysisNode(language_model=get_language_model(), text_reader=get_pdf_text_reader())`.
  - `get_readiness_checks()` gains `"extraction_store"`: `mongo.ping(get_mongo_client(), settings.mongo_database)`; the job registry and work folder checks stay. (MongoDB is critical because a job cannot complete without its record, REQ-OCR-030; the language model runtime is not: its failure is a `flagged` step.)
- `src/main.py`: `DomainRoute(name="extraction", error_prefix=EXT_ERROR_PREFIX, router=extraction_router, title="Extraction API", api_version="1.0.0")` appended to `DOMAINS`.
- Adapt the shared integration tests (`test_multi_domain.py`, `test_readiness.py`, `test_error_conventions.py`) for the new domain and the new readiness check.

## Tests
- `tests/integration/test_extraction_app.py`: the app starts with fakes, `/extraction/v1/docs` answers, unknown path `EXT-404-000`, readiness reports `extraction_store` (down → not ready).
- `tests/integration/test_openapi_contract.py` passes for `extraction`.
- `tests/unit/test_container_extraction.py` (extend): `get_node_runners()` has all ten kinds now (`pdfInspect`, `visionLayout`, `modeRouter`, `captureCheck`, `ocr`, `htr`, `aiAnalysis`, `imageFingerprint`, `pdfaValidate`, `antivirusScan`). `@pytest.mark.req("REQ-EXT-009")` on the readiness check test.

## Acceptance
`uv run pytest tests/unit tests/integration -m "not ocr_tools and not vision_tools and not htr_tools" -q && uv run mypy src && uv run lint-imports`
