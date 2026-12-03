"""The Claude Code hooks must block what the rules forbid and let everything else through."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

HOOKS = Path(__file__).resolve().parents[3] / "scripts" / "hooks"


def run(script: str, *args: str, event: dict | None = None, project: Path, env: dict | None = None):
    environment = {**os.environ, "CLAUDE_PROJECT_DIR": str(project), **(env or {})}
    environment.pop("CLAUDE_GRAPH_GATE", None) if env is None else None
    return subprocess.run(  # noqa: S603
        [sys.executable, str(HOOKS / script), *args],
        input=json.dumps(event or {}),
        capture_output=True,
        text=True,
        env=environment,
        check=False,
    )


def bash(command: str) -> dict:
    return {"tool_name": "Bash", "session_id": "s1", "tool_input": {"command": command}}


def used(tool: str) -> dict:
    return {"tool_name": tool, "session_id": "s1"}


# ------------------------------------------------------------------ code graph gate
def test_reading_source_with_bash_is_always_blocked(tmp_path):
    result = run("code_graph_gate.py", "pre", event=bash("cat src/main.py"), project=tmp_path)

    assert result.returncode == 2
    assert "do not read source with Bash" in result.stderr


def test_code_search_is_blocked_until_both_graphs_are_used(tmp_path):
    search = bash("rg handleLogin src")
    assert run("code_graph_gate.py", "pre", event=search, project=tmp_path).returncode == 2

    run("code_graph_gate.py", "record", event=used("mcp__codegraph__codegraph_search"), project=tmp_path)
    only_one = run("code_graph_gate.py", "pre", event=search, project=tmp_path)
    assert only_one.returncode == 2 and "codebase-memory" in only_one.stderr

    run("code_graph_gate.py", "record", event=used("mcp__codebase-memory-mcp__search_graph"), project=tmp_path)
    assert run("code_graph_gate.py", "pre", event=search, project=tmp_path).returncode == 0


def test_each_graph_call_earns_a_limited_number_of_searches(tmp_path):
    for tool in ("mcp__codegraph__codegraph_search", "mcp__codebase-memory-mcp__search_graph"):
        run("code_graph_gate.py", "record", event=used(tool), project=tmp_path)
    search = bash("rg handleLogin src")

    results = [run("code_graph_gate.py", "pre", event=search, project=tmp_path).returncode for _ in range(3)]

    assert results == [0, 0, 2]  # two graph calls earned two searches


@pytest.mark.parametrize(
    "command",
    [
        'grep -rn "literal text with spaces" specs',
        "pytest -q | grep FAIL",
        "git status",
        "uv run pytest tests/unit",
        "grep -r TODO README.md CLAUDE.md",
    ],
)
def test_literal_searches_docs_and_pipes_are_never_blocked(tmp_path, command):
    assert run("code_graph_gate.py", "pre", event=bash(command), project=tmp_path).returncode == 0


def test_the_gate_can_be_turned_off(tmp_path):
    result = run(
        "code_graph_gate.py", "pre", event=bash("cat src/main.py"), project=tmp_path, env={"CLAUDE_GRAPH_GATE": "off"}
    )

    assert result.returncode == 0


@pytest.mark.parametrize(
    "tool,tool_input,expected",
    [
        ("Grep", {"pattern": "handleLogin"}, 2),
        ("Grep", {"pattern": "error: not found"}, 0),
        ("Grep", {"pattern": "handleLogin", "path": "specs/design"}, 0),
        ("Glob", {"pattern": "**/*.py"}, 2),
        ("Glob", {"pattern": "**/*.md"}, 0),
    ],
)
def test_grep_and_glob_tools_follow_the_same_rule(tmp_path, tool, tool_input, expected):
    event = {"tool_name": tool, "session_id": "s1", "tool_input": tool_input}

    assert run("code_graph_gate.py", "pre", event=event, project=tmp_path).returncode == expected


# ------------------------------------------------------------------ protected paths
def _edit(project: Path, relative: str) -> dict:
    return {"tool_name": "Edit", "tool_input": {"file_path": str(project / relative)}}


@pytest.mark.parametrize("relative", [".env", ".git/config", ".codegraph/index.db"])
def test_secrets_and_local_artifacts_cannot_be_edited(tmp_path, relative):
    assert run("protect_paths.py", event=_edit(tmp_path, relative), project=tmp_path).returncode == 2


@pytest.mark.parametrize(
    "relative",
    ["specs/design/hello/requirements.md", ".claude/rules/coding.md", "scripts/check_rules.py", "pyproject.toml"],
)
def test_files_that_define_correctness_need_a_person_to_confirm(tmp_path, relative):
    result = run("protect_paths.py", event=_edit(tmp_path, relative), project=tmp_path)

    assert result.returncode == 0
    assert json.loads(result.stdout)["hookSpecificOutput"]["permissionDecision"] == "ask"


@pytest.mark.parametrize(
    "relative", ["src/main.py", ".env.example", "specs/design/_template/README.md", "tests/unit/a.py"]
)
def test_ordinary_files_are_not_touched(tmp_path, relative):
    result = run("protect_paths.py", event=_edit(tmp_path, relative), project=tmp_path)

    assert result.returncode == 0 and result.stdout == ""


# ------------------------------------------------------------------ git guard
@pytest.mark.parametrize(
    "command",
    [
        "git push --force",
        "git push -f origin main",
        "git push origin +main",
        "git commit --no-verify -m x",
        "git push --no-verify",
    ],
)
def test_force_push_and_no_verify_are_blocked(tmp_path, command):
    assert run("git_guard.py", event=bash(command), project=tmp_path).returncode == 2


@pytest.mark.parametrize("command", ["git push origin feat/stations", "git commit -m 'feat: x'", "git status"])
def test_normal_git_commands_pass(tmp_path, command):
    assert run("git_guard.py", event=bash(command), project=tmp_path).returncode == 0


# ------------------------------------------------------------------ commit message and formatter
@pytest.mark.parametrize(
    "message,expected",
    [
        ("feat(stations): add basin filter\n\nBody.", 0),
        ("fix: handle empty page", 0),
        ("spec(hello)!: change the contract", 0),
        ("Merge branch 'main' into feat/x", 0),
        ("Added some stuff", 1),
        ("feat add filter", 1),
        ("Feat: capitalised type", 1),
    ],
)
def test_commit_messages_must_be_conventional(tmp_path, message, expected):
    file = tmp_path / "COMMIT_EDITMSG"
    file.write_text(message, encoding="utf-8")

    result = subprocess.run(
        [sys.executable, str(HOOKS / "check_commit_message.py"), str(file)], capture_output=True, check=False
    )  # noqa: S603

    assert result.returncode == expected


def test_the_formatter_ignores_files_that_are_not_python(tmp_path):
    event = {"tool_name": "Write", "tool_input": {"file_path": str(tmp_path / "notes.md")}}

    assert run("format_edited_file.py", event=event, project=tmp_path).returncode == 0
