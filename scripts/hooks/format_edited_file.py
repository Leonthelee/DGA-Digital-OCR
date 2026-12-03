"""Claude Code hook (PostToolUse on Edit and Write): formats and lints the Python file that was just edited.

Runs `ruff format` and `ruff check --fix`. Whatever ruff cannot fix is sent back to the agent (exit code 2 with
the report on stderr) so it fixes it now instead of at commit time. Silent when `uv` is not installed.
"""

import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any


def run_ruff(file_path: Path) -> str:
    subprocess.run(["uv", "run", "ruff", "format", "--quiet", str(file_path)], check=False, capture_output=True)  # noqa: S603, S607
    result = subprocess.run(  # noqa: S603
        ["uv", "run", "ruff", "check", "--fix", "--quiet", str(file_path)],  # noqa: S607
        check=False,
        capture_output=True,
        text=True,
    )
    return result.stdout.strip() if result.returncode else ""


def main() -> int:
    event: dict[str, Any] = json.loads(sys.stdin.read() or "{}")
    file_path = Path(str((event.get("tool_input") or {}).get("file_path", "")))
    if file_path.suffix != ".py" or not file_path.is_file() or shutil.which("uv") is None:
        return 0
    report = run_ruff(file_path)
    if report:
        print(f"ruff found problems in {file_path.name}; fix them:\n{report}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
