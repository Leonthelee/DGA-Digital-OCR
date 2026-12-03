"""Remove the `hello` reference domain so the repository only contains real domains.

Safe by design:
  - It only acts when `specs/design/hello/README.md` carries the `<!-- DEMO:` marker. A real domain that
    happens to be called `hello` is left untouched.
  - It is idempotent: running it twice is a no-op.

Wiring lines tagged `# demo:hello` and blocks between `# demo:hello:start` and `# demo:hello:end`
are removed from `src/container.py` and `src/main.py`.
"""

import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MARKER_FILE = ROOT / "specs" / "design" / "hello" / "README.md"
MARKER = "<!-- DEMO:"
DEMO_DIRS = [
    "src/domains/hello",
    "src/repositories/hello",
    "src/adapters/hello",
    "tests/unit/domains/hello",
    "tests/integration/repositories/hello",
    "tests/integration/adapters/hello",
    "tests/e2e/hello",
    "specs/design/hello",
    "specs/implementation/hello",
]
DEMO_FILES = ["docker-compose.yml"]
PATCHED_FILES = ["src/container.py", "src/main.py"]
TAG = "# demo:hello"
START = "# demo:hello:start"
END = "# demo:hello:end"


def _strip_demo_lines(text: str) -> str:
    kept: list[str] = []
    inside_block = False
    for line in text.splitlines(keepends=True):
        stripped = line.strip()
        if stripped == START:
            inside_block = True
            continue
        if stripped == END:
            inside_block = False
            continue
        if inside_block or stripped.endswith(TAG):
            continue
        kept.append(line)
    # Collapse the blank lines a removed block can leave behind.
    result = "".join(kept).replace("[\n]", "[]")  # an emptied list such as DOMAINS
    while "\n\n\n\n" in result:
        result = result.replace("\n\n\n\n", "\n\n\n")
    return result.rstrip("\n") + "\n"


def main() -> int:
    if not MARKER_FILE.exists():
        print("No demo domain found (already removed). Nothing to do.")
        return 0
    if MARKER not in MARKER_FILE.read_text(encoding="utf-8"):
        print("`hello` is a real domain (no DEMO marker). Skipping.")
        return 0

    for relative in DEMO_DIRS:
        target = ROOT / relative
        if target.exists():
            shutil.rmtree(target)
            print(f"removed {relative}/")
    for relative in DEMO_FILES:
        target = ROOT / relative
        if target.exists():
            target.unlink()
            print(f"removed {relative}")
    for relative in PATCHED_FILES:
        path = ROOT / relative
        original = path.read_text(encoding="utf-8")
        patched = _strip_demo_lines(original)
        if patched != original:
            path.write_text(patched, encoding="utf-8")
            print(f"patched {relative}")
    print("Demo domain removed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
