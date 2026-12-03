"""Git `commit-msg` hook (through pre-commit): Conventional Commits in English (.claude/rules/git.md#3).

Usage: check_commit_message.py <file with the commit message>
"""

import re
import sys
from pathlib import Path

TYPES = ("feat", "fix", "spec", "test", "refactor", "chore", "docs", "perf", "build", "ci", "revert")
PATTERN = re.compile(rf"^(?:{'|'.join(TYPES)})(?:\([a-z]+\))?!?: \S.*")
EXEMPT = re.compile(r"^(Merge |Revert \"|\[skip ci\])")


def problem(message: str) -> str | None:
    lines = [ln for ln in message.splitlines() if not ln.startswith("#")]
    first = lines[0].strip() if lines else ""
    if EXEMPT.match(first) or PATTERN.match(first):
        return None
    example = "feat(stations): add basin filter"
    return f"Commit message must follow Conventional Commits, for example '{example}'. Types: {', '.join(TYPES)}."


def main() -> int:
    reason = problem(Path(sys.argv[1]).read_text(encoding="utf-8"))
    if reason:
        print(reason, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
