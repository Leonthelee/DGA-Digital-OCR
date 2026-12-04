# Task 3: contract rules (pure Python)

**Depends on:** 2. **Requirements:** REQ-FLOW-001, REQ-FLOW-002, REQ-FLOW-006, REQ-FLOW-021.

All files are pure functions under `src/domains/flows/`; standard library only (`hashlib`, `json`, `re`).

## Files
- `canonical.py`:
  - `canonical_json(value: JsonValue) -> bytes`: `json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")`.
  - `sha256_hex(data: bytes) -> str`.
  - `result_sha256(payload: JsonValue) -> str`: hash of `canonical_json(payload)` (a payload may be an object or a list).
- `contracts.py`:
  - `ON_FAILURE: Mapping[NodeKind, FailurePolicy]`: `pdfInspect`, `modeRouter`, `ocr`, `imageFingerprint`, `pdfaValidate`, `antivirusScan` are `fail`; `captureCheck` is `reject`; `visionLayout`, `htr`, `aiAnalysis` are `flag`. The body never sets it.
  - `MODEL_KINDS = {visionLayout, htr, aiAnalysis}` (kinds that require `model`; every other kind must not carry it); `RASTER_KINDS = {visionLayout, htr}`.
  - `validate_new_contract(new: NewNodeContract, max_timeout_seconds: int) -> dict[str, JsonValue]`: checks the top-level fields, raises `InvalidFieldError` (FLOW-422-001) with one `FieldIssue` per bad field (JSON Pointer such as `/version`) for: `node_id` not matching `^[a-z][a-zA-Z0-9]{1,39}$`; `version` not `MAJOR.MINOR.PATCH` without leading zeros; `comment` empty or longer than 500; `timeout_seconds` outside 1 to `max_timeout_seconds` (the value of `APP_OCR_JOB_TIMEOUT_SECONDS`); `determinism.deterministic` not `True`; `determinism.seed` outside 0 to 2147483647; `device` not `cpu`/`cuda`; `raster_dpi` present on a kind that does not render pages, or outside 72 to 300 (the `Determinism` range of the contract) on one that does; `model` missing on a `MODEL_KINDS` kind or present on another; `model.weights_sha256` not 64 lowercase hex; for `aiAnalysis`, `params["temperature"]` different from `0`. Then validates the params (next item). Returns the validated params normalized (`int` stays `int`, `float` stays `float`).
  - `validate_params(kind: NodeKind, params: Mapping[str, object]) -> dict[str, JsonValue]`: raises `InvalidParamsError` (FLOW-422-002) with one `FieldIssue` per offending key (`/params/<key>`): unknown key, missing key (every key of the kind is required, there is no implicit default), wrong type (a `bool` is never an `int`; an `int` is accepted for a `number`), or outside bounds. The table is the one of `specs/design/flows/model.md` ("Bounds per node kind"); copy it as data, one `ParamSpec(type, minimum, maximum, choices, multiple_of, min_items, subset_of)` per key, so a bound is changed in one place:

| Kind | Key: bounds |
|---|---|
| `pdfInspect`, `imageFingerprint`, `pdfaValidate`, `antivirusScan` | no keys (an extra key is unknown) |
| `visionLayout` | `rasterDpi` int 72 to 300; `imageSize` int 320 to 2048 and a multiple of 32; `confidenceThreshold` number 0.05 to 0.95; `iouThreshold` number 0.3 to 0.9; `classes` non-empty list without repeats, subset of the nine vision classes (`handwriting`, `oldHandwriting`, `typewritten`, `stamp`, `seal`, `signature`, `table`, `drawing`, `damage`) |
| `modeRouter` | `oldHandwritingPageShare` number 0.01 to 1; `defaultMode` in `normalized`, `oldHandwriting`; `allowCallerMode` bool |
| `captureCheck` | `minDpi` int 300 to 1200; `fineDetailMinDpi` int 600 to 1200 and not lower than `minDpi`; `allowedColorModes` non-empty subset of `gray8`, `rgb24`; `requirePortrait` bool; `dpiTolerancePercent` number 0 to 1 |
| `ocr` | `language` in `spa`; `pdfaLevel` in `2b` |
| `htr` | `language` in `spa`; `rasterDpi` int 150 to 600; `minLineConfidence` number 0 to 1; `regions` non-empty subset of `handwriting`, `oldHandwriting` |
| `aiAnalysis` | `promptSha256` 64 lowercase hex; `temperature` number equal to 0; `maxOutputTokens` int 256 to 4096; `fields` non-empty subset of `documentDate`, `fileNumber`, `parties`, `documentType`, `region`, `summary` |

  - `node_content_sha256(node_id, kind, version, params, model, determinism, timeout_seconds, on_failure) -> str`: SHA-256 of `canonical_json` of the object with the camelCase keys `nodeId`, `kind`, `version`, `params`, `model` (object with `name`, `weightsSha256`, `license`, or `null`), `determinism` (`seed`, `device`, `deterministic`, `rasterDpi`), `timeoutSeconds`, `onFailure`.
  - `flow_content_sha256(flow_id, version, head, branches, tail) -> str`: SHA-256 of the canonical JSON of `flowId`, `version`, `head`, `branches` (`normalized`, `oldHandwriting`), `tail`, where each node ref is `{"nodeId", "version"}`.
  - `compare_versions(a: str, b: str) -> int` and `parse_version(text) -> tuple[int, int, int]` (integers, so `1.10.0` is greater than `1.9.0`).
- `composition.py`: `check_composition(flow: NewFlow, kinds: Mapping[str, NodeKind]) -> str | None`, where `kinds` maps every referenced node id to its kind. Returns the text of the first broken rule or `None` (the service wraps it in `InvalidFlowError`, FLOW-422-003). Rules, in this order and with these names in the text (`model.md`, "Flow composition rules"):
  1. `head`: exactly `pdfInspect`, then optionally `visionLayout`, then `modeRouter`.
  2. Each branch starts with `captureCheck`, then `ocr`.
  3. `htr` is allowed only in `oldHandwriting`, right after `ocr`.
  4. `aiAnalysis` is optional in either branch and, when present, is the last node of the branch.
  5. `tail` is exactly `imageFingerprint`, `pdfaValidate`, `antivirusScan`.
  6. A node id appears at most once in each path that can run (`head`, one branch, `tail`) and always with the same version in the whole flow; the branches may share a node (design change 5) or use different node ids of the same kind.
  A branch is therefore `captureCheck, ocr [, htr (oldHandwriting only)] [, aiAnalysis]`; any other node kind or order is a broken rule 2, 3 or 4.
- `mode.py`: `choose_mode(requested: RequestedMode, allow_caller_mode: bool, default_mode: Mode, share_threshold: float, annotations_pages: Sequence[Mapping[str, JsonValue]] | None) -> ModeChoice` where `ModeChoice(mode, decided_by, share)`. Order of the rules (REQ-FLOW-021, `model.md` "Choosing the mode"): (1) requested is `normalized` or `oldHandwriting` and `allow_caller_mode` → that mode, `caller`, share `None`; (2) else when `annotations_pages` is not `None` (vision `completed`) → share = pages with at least one region whose `class` is `oldHandwriting` divided by the number of pages, rounded to 4 decimals; mode `oldHandwriting` when `share >= share_threshold` else `normalized`; `router`; (3) else `default_mode`, `default`, share `None`. `requested == auto` never takes rule 1.

## Tests: `tests/unit/domains/flows/`
| Test | Setup → expectation | REQ |
|---|---|---|
| `test_bounds.py` | each kind: the default values pass; each key at, below and above its bound; unknown key, missing key, `True` for an int, `minDpi` 299 → one issue naming `/params/minDpi`; `fineDetailMinDpi` lower than `minDpi`; two bad keys → two issues | REQ-FLOW-002 |
| `test_contract_fields.py` | version `1.0`, `01.0.0`, empty and 501-character comment, `timeout_seconds` 0 and above the maximum, `deterministic=False`, `model` on `captureCheck`, missing on `htr`, `temperature` 0.1 → `InvalidFieldError` with the right pointer; a valid contract passes; `ON_FAILURE` per kind ignores any body value | REQ-FLOW-001, REQ-FLOW-002 |
| `test_hashes.py` | same content in another key order → same hash; changing one param changes the hash; a fixed vector (computed once by hand with `hashlib`) pins the algorithm; `1.10.0` greater than `1.9.0` | REQ-FLOW-001 |
| `test_composition.py` | the bootstrap shape passes; with `visionLayout`; `htr` in `normalized` fails (rule 3); `aiAnalysis` not last fails (rule 4); tail with a missing or swapped node fails (rule 5); the same node id with two versions fails (rule 6); two branches sharing `captureCheck` and `ocr` pass, and so do `captureCheck` and `captureCheckOld` | REQ-FLOW-006 |
| `test_mode.py` | caller `oldHandwriting` with `allow_caller_mode` true → `caller`; with false and annotations 3 of 10 pages (share 0.3, threshold 0.3) → `oldHandwriting`, `router`; 2 of 10 → `normalized`; annotations `None` → `defaultMode`, `default`; `auto` ignores rule 1 | REQ-FLOW-021 |

## Acceptance
`uv run pytest tests/unit/domains/flows -q && uv run mypy src && uv run lint-imports`
