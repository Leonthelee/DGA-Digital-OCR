# Git and delivery

1. `main` protected: only reviewed PR, green pipeline.
2. **Branches:** `feat/<domain>-<topic>`, `fix/<domain>-<topic>`, `spec/<domain>`. Small single-purpose PRs.
3. **Conventional Commits:** `feat(stations): ...`, `fix(...)`, `spec(...)`, `test(...)`, `refactor(...)`, `chore(...)`. Body: why; reference `REQ-*`.
4. **Design spec changes in own commit/PR before code**; then regenerate and re-verify implementation spec.
5. **Before commit:** `detect_changes`, `ruff`, `mypy`, `lint-imports`, tests from `codegraph affected`. Before PR: full suite, `check_traceability.py`.
6. **Never commit:** `.env`, secrets, `.venv`, `.codegraph/`, `.codebase-memory/`, `.cursor/`, caches.
7. `git push --force` to `main` and `--no-verify` forbidden.
8. **PR review:** contract, traceability, layers, no personal data in logs, no relaxed tests.
9. **Version:** `release.ini` (`version:X.Y.Z`, semver). Bump triggers packaging and deployment; own commit on merge.
