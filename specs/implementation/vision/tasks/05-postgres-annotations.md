# Task 5: annotation repository on Postgres

**Depends on:** 2. **Requirements:** REQ-VIS-010 (stored annotations), supports REQ-VIS-011. **Operations:** `getVisionAnnotations`.

Rules to read first: `data-access.md`, `migrations.md`, `conventions.md`.

## Files
- `src/repositories/vision/orm_models.py` (private): `vision_annotations` (`id` bigint identity PK, `job_id` same type as `ocr_jobs.job_id` with a unique constraint `uq_vision_annotations_job_id`, `owner`, `state` (`completed`, `failed`), `reason` nullable, `node_version`, `node_content_sha256`, `model_name`, `weights_sha256`, `device`, `result_sha256` nullable, `created_at`, `completed_at`; `ck_vision_annotations_state`; failed rows have `reason`, completed rows have `result_sha256`) and `vision_regions` (`id`, `vision_annotation_id` FK `fk_vision_regions_vision_annotation_id` with `ON DELETE CASCADE`, `page`, `region_class` (stored `snake_case`: `old_handwriting`), `left`, `top`, `right`, `bottom` (numeric 6,4), `confidence` (numeric 4,3), `position` (order inside the page)); A third table, `vision_pages` (`id`, `vision_annotation_id` FK, `page`, `flags` as `ARRAY(String)` of `snake_case` values; `uq_vision_pages_vision_annotation_id_page`), is added to the two of `specs/design/vision/data-sources.md` so that a page without regions still exists and keeps its flags; without it the canonical pages could not be rebuilt from the database. `pending` and `notRun` are never stored (they are derived, task 3).
- `src/repositories/vision/postgres_annotations.py`: `PostgresAnnotationRepository(session_factory, retry_after_seconds)` implementing `AnnotationRepository`: `save` inserts the annotation, its pages and regions in one transaction and ignores a second save for the same job (`ON CONFLICT DO NOTHING` on `uq_vision_annotations_job_id`); `get` reads the three tables with explicit loading (`selectinload`), no lazy loading, and returns the domain `Annotations` with pages ordered by `page` and regions in stored `position` (which is the canonical order, so the `result_sha256` can be recomputed from what was read). Mapping `old_handwriting` ↔ `oldHandwriting` in a pure mapper. Driver errors (`OperationalError`, `InterfaceError`, `OSError`, timeouts) raise `AnnotationRegistryUnavailableError` `from exc`.
- `migrations/postgres/versions/202612030300_create_vision_annotations.py` (`down_revision = "202612030200"`): the three tables with `upgrade` and `downgrade`.

## Tests
| Test | Setup → expectation | REQ |
|---|---|---|
| `tests/unit/repositories/vision/test_mapping.py` | the pure mapper in both directions, `old_handwriting` and flags | REQ-VIS-010 |
| `tests/integration/repositories/vision/test_postgres_annotations.py` (marker `integration`, Postgres 16.4 container, all migrations applied, the fixture of `tests/integration/repositories/ocr/conftest.py`) | save and get a completed annotation with three pages (one empty with a flag): equal to what was saved, `payload` hash recomputed from the read data equals `result_sha256`; a failed annotation keeps its reason; a second save is ignored; unknown job → `None`; database down → `AnnotationRegistryUnavailableError`; `upgrade head`, `downgrade -1`, `upgrade head` | REQ-VIS-010 |

## Acceptance
`uv run pytest tests/unit/repositories/vision -q && uv run pytest tests/integration/repositories/vision/test_postgres_annotations.py -m integration -q`
