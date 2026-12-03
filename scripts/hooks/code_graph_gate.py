"""Claude Code hook: enforces the code-graph rules of CLAUDE.md for people without the global hook.

Two modes, selected by the first argument:
  pre     PreToolUse on Bash, Grep and Glob. Blocks reading source with cat/head/sed, and searching code with
          rg/grep -r/find until a graph tool was used. Each graph call earns up to MAX_EARNED searches, and both
          servers (codegraph and codebase-memory) must have been used at least once.
  record  PostToolUse on the graph MCP tools. Records the use.

Blocking is exit code 2 with the reason on stderr. `CLAUDE_GRAPH_GATE=off` disables it.
Literal-text searches (strings with spaces or punctuation, docs and configs) and filtering another command's output
with a pipe are never blocked.
"""

import json
import os
import re
import sys
from pathlib import Path
from typing import Any

MAX_EARNED = 5
SERVERS = {"mcp__codegraph__": "codegraph", "mcp__codebase-memory-mcp__": "codebase-memory"}
SOURCE_EXT = r"(?:py|js|ts|tsx|jsx|go|rs|java|kt|c|cc|cpp|h|hpp|cs|rb|php)"
READ_SOURCE = re.compile(rf"(?:^|[;&]\s*)(?:cat|head|tail|sed\s+-n|awk|less|more|bat)\b[^;&|]*\.{SOURCE_EXT}\b")
SEARCH = re.compile(r"(?:^|[;&(]\s*)(?:rg|ag|ack|git\s+grep|grep\s+(?:-\w*[rR]\w*|--recursive)|find\s+\S+\s+-i?name)\b")
DOC_HINTS = ("specs", ".claude", "docs", "readme", "claude.md", ".md", ".yaml", ".yml", ".toml", ".json", ".example")
IDENTIFIER = re.compile(r"^[A-Za-z_][\w.*|\\()?+\[\]]*$")
SOURCE_GLOB = re.compile(rf"\*\.{SOURCE_EXT}\b")


def project_dir() -> Path:
    return Path(os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd())


def _state_path(session_id: str) -> Path:
    return project_dir() / ".claude" / ".state" / f"graph_gate_{session_id or 'default'}.json"


def _load(session_id: str) -> dict[str, Any]:
    path = _state_path(session_id)
    if path.is_file():
        return dict(json.loads(path.read_text(encoding="utf-8")))
    return {"servers": [], "earned": 0}


def _save(session_id: str, state: dict[str, Any]) -> None:
    path = _state_path(session_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state), encoding="utf-8")


def record(event: dict[str, Any]) -> int:
    session = str(event.get("session_id", ""))
    tool = str(event.get("tool_name", ""))
    server = next((name for prefix, name in SERVERS.items() if tool.startswith(prefix)), None)
    if server is None:
        return 0
    state = _load(session)
    state["servers"] = sorted({*state["servers"], server})
    state["earned"] = min(int(state["earned"]) + 1, MAX_EARNED)
    _save(session, state)
    return 0


CODE_PATH = re.compile(rf"^(?:src|tests|scripts|migrations)(?:/|$)|\.{SOURCE_EXT}$")


def _targets_docs_only(command: str) -> bool:
    """True when the command searches documents or configs and names no code path."""
    words = [w.strip("\"'") for w in re.split(r"\s+", command)[1:] if w and not w.startswith("-")]
    touches_code = any(CODE_PATH.search(w) for w in words)
    touches_docs = any(h in w.lower() for w in words for h in DOC_HINTS)
    return touches_docs and not touches_code


def _is_code_search_command(command: str) -> bool:
    return bool(SEARCH.search(command)) and not _targets_docs_only(command)


def _is_code_search_tool(tool: str, tool_input: dict[str, Any]) -> bool:
    pattern = str(tool_input.get("pattern", ""))
    where = str(tool_input.get("path", "")) + str(tool_input.get("glob", ""))
    if any(h in where.lower() for h in DOC_HINTS):
        return False
    if tool == "Glob":
        return bool(SOURCE_GLOB.search(pattern))
    return bool(IDENTIFIER.match(pattern)) or bool(SOURCE_GLOB.search(where))


def _deny(message: str) -> int:
    print(message, file=sys.stderr)
    return 2


def _spend(session: str, what: str) -> int:
    state = _load(session)
    missing = sorted({"codegraph", "codebase-memory"} - set(state["servers"]))
    if missing:
        return _deny(
            f"Rule: use both code graphs before searching code with {what}. Not used yet: {', '.join(missing)}."
        )
    if int(state["earned"]) <= 0:
        return _deny(
            f"Rule: ask the graph (codegraph_search/context/callers/impact, search_graph, trace_path) before {what}."
        )
    state["earned"] = int(state["earned"]) - 1
    _save(session, state)
    return 0


def pre(event: dict[str, Any]) -> int:
    if os.environ.get("CLAUDE_GRAPH_GATE", "").lower() == "off":
        return 0
    tool = str(event.get("tool_name", ""))
    tool_input = event.get("tool_input") or {}
    session = str(event.get("session_id", ""))
    if tool == "Bash":
        command = str(tool_input.get("command", ""))
        if READ_SOURCE.search(command):
            return _deny(
                "Rule: do not read source with Bash. Use get_code_snippet, codegraph_node or Read with offset/limit."
            )
        if _is_code_search_command(command):
            return _spend(session, "a Bash code search")
    elif tool in {"Grep", "Glob"} and _is_code_search_tool(tool, tool_input):
        return _spend(session, f"the {tool} tool")
    return 0


def main() -> int:
    mode = sys.argv[1] if len(sys.argv) > 1 else "pre"
    event = json.loads(sys.stdin.read() or "{}")
    return record(event) if mode == "record" else pre(event)


if __name__ == "__main__":
    sys.exit(main())
