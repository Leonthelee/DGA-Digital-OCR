# Task 7: model store

**Depends on:** 2. **Requirements:** REQ-FLOW-007.

## Files
- `src/repositories/flows/disk_model_store.py`: `DiskModelStore(root: Path)` implementing `ModelStore` (task 2) over `APP_MODEL_DIR`, read-only:
  - `has_weights(sha256) -> bool`: true when a regular file whose name starts with `<sha256>` (the name is exactly the hash or the hash plus an extension) exists directly in `root` and the SHA-256 of its content equals `sha256`. The hash is computed in a worker thread (`anyio.to_thread.run_sync`) in blocks of 1 MiB; a file whose content does not match is never reported as present. Results are cached per `(name, size, mtime_ns)` so a repeated check does not rehash a multi-gigabyte file.
  - `has_prompt(sha256) -> bool`: the same for `<sha256>.txt`.
  - `path_of(sha256) -> Path` and `prompt_path_of(sha256) -> Path`: the verified path; they raise `FileNotFoundError` when `has_*` would be false. `vision` and `extraction` use these to load the weights after they verify them themselves (`REQ-VIS-005`, `REQ-EXT-003`); the store never writes.
  - `digest_of(weights_sha256) -> str`: reads `<weights_sha256>.digest` (the operator writes it after `ollama create`, see `extraction` index decision 14), strips whitespace and an optional `sha256:` prefix, lowercases, and returns it when it is 64 hex; a missing file or other content raises `FileNotFoundError`. The file is operator-registered data (it is not hash-verified like the weights).
  - Input is validated as 64 lowercase hex before touching the file system (no path traversal); anything else is `False`.
- `src/repositories/flows/disk_file_hasher.py`: `DiskFileHasher` implementing `FileHasher` (task 2): `hash_of(path)` streams the file in 1 MiB blocks in a worker thread.
- `tests/fixtures/` needs nothing here: tests create temp files.

## Tests: `tests/integration/repositories/flows/test_disk_model_store.py` (marker `integration`, uses `tmp_path`, no container)
| Test | Setup → expectation | REQ |
|---|---|---|
| present | file named `<sha>.pt` with matching content → true; `path_of` returns it | REQ-FLOW-007 |
| wrong content | file named `<sha>.pt` with other content → false | REQ-FLOW-007 |
| missing and bad input | no file → false; `"../x"`, uppercase hex, 63 digits → false, nothing opened | REQ-FLOW-007 |
| prompt | `<sha>.txt` matching → `has_prompt` true; `.pt` with that name is not a prompt | REQ-FLOW-007 |
| digest | `<sha>.digest` with `sha256:ABC...` (64 hex, upper case, trailing newline) → lowercase hex without prefix; a file with 10 characters, a missing file → `FileNotFoundError` | REQ-EXT-007 |
| cache | the second check of an unchanged file does not read it again (count reads through a subclass hook or `monkeypatch` on the hashing function) | REQ-FLOW-007 |
| hasher | `DiskFileHasher` gives the `hashlib.sha256` of a 3 MiB file | REQ-FLOW-012 |

## Acceptance
`uv run pytest tests/integration/repositories/flows/test_disk_model_store.py -m integration -q && uv run mypy src && uv run lint-imports`
