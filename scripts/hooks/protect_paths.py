"""Claude Code hook (PreToolUse on Edit and Write): protects what an agent must not change on its own.

- DENY: secrets and local artifacts (`.env`, `.git/`, `.codegraph/`, `.codebase-memory/`, `.cursor/`).
- ASK (the person confirms): design specs, rules, checks and hooks, `pyproject.toml`. These define what "correct"
  means, so an agent must not edit them silently to make a failure disappear.
"""

import json
import os
import sys
from fnmatch import fnmatch
from pathlib import Path
from typing import Any

DENY = (".env", ".git/*", ".codegraph/*", ".codebase-memory/*", ".cursor/*")
ASK = (
    "specs/design/*",
    ".claude/rules/*",
    ".claude/settings.json",
    ".claude/skills/*",
    ".claude/workflows/*",
    "scripts/check_*.py",
    "scripts/hooks/*",
    "pyproject.toml",
    ".pre-commit-config.yaml",
    ".github/workflows/ci.yml",
)
ASK_EXCEPTIONS = ("specs/design/_template/*",)
REASONS = {
    "specs/design/*": "Design specs are written by people (SDD). Confirm this edit.",
    ".claude/rules/*": "Rules are changed by people, not to make a violation disappear. Confirm this edit.",
    "scripts/check_*.py": "Checks must not be weakened to make a failure pass. Confirm this edit.",
    "pyproject.toml": "Dependencies and tool settings change in their own PR (dependencies.md). Confirm this edit.",
}


def _relative(file_path: str) -> str:
    base = Path(os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()).resolve()
    path = Path(file_path)
    try:
        return path.resolve().relative_to(base).as_posix()
    except ValueError:
        return path.as_posix()


def _matching(relative: str, patterns: tuple[str, ...]) -> str | None:
    return next((p for p in patterns if fnmatch(relative, p)), None)


def decide(relative: str) -> tuple[str, str] | None:
    if _matching(relative, DENY):
        return "deny", f"{relative} is a secret or a local artifact and is never edited by an agent."
    pattern = _matching(relative, ASK)
    if pattern and not _matching(relative, ASK_EXCEPTIONS):
        return "ask", REASONS.get(pattern, f"{relative} defines how the project is verified. Confirm this edit.")
    return None


def main() -> int:
    event: dict[str, Any] = json.loads(sys.stdin.read() or "{}")
    file_path = str((event.get("tool_input") or {}).get("file_path", ""))
    decision = decide(_relative(file_path)) if file_path else None
    if decision is None:
        return 0
    verdict, reason = decision
    if verdict == "deny":
        print(reason, file=sys.stderr)
        return 2
    output = {
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "ask",
            "permissionDecisionReason": reason,
        }
    }
    print(json.dumps(output))
    return 0


if __name__ == "__main__":
    sys.exit(main())
