"""Claude Code hook (PreToolUse on Bash): enforces .claude/rules/git.md before a command runs.

Blocks force pushes (rule 7) and skipping hooks with `--no-verify` (rule 7). Blocking is exit code 2.
"""

import json
import re
import sys
from typing import Any

FORCE_PUSH = re.compile(r"\bgit\s+push\b[^;&|]*(?:\s--force\b|\s--force-with-lease\b|\s-f\b|\s\+\S+)")
NO_VERIFY = re.compile(r"\bgit\s+(?:commit|push|merge|rebase)\b[^;&|]*\s--no-verify\b")


def violation(command: str) -> str | None:
    if FORCE_PUSH.search(command):
        return "git.md#7: force push is forbidden. Open a PR instead."
    if NO_VERIFY.search(command):
        return "git.md#7: --no-verify is forbidden. Fix what the hooks report."
    return None


def main() -> int:
    event: dict[str, Any] = json.loads(sys.stdin.read() or "{}")
    command = str((event.get("tool_input") or {}).get("command", ""))
    reason = violation(command)
    if reason:
        print(reason, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
