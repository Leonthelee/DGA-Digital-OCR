"""The in-progress list turns named pending work into warnings, keeps everything else failing, and goes stale."""

import importlib.util
from pathlib import Path
from types import ModuleType

import pytest


def _load() -> ModuleType:
    script = Path(__file__).resolve().parents[3] / "scripts" / "in_progress.py"
    spec = importlib.util.spec_from_file_location("in_progress", script)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


in_progress = _load()
WORK = in_progress.InProgress(
    domains=frozenset({"vision"}),
    requirements=frozenset({"REQ-ZZZ-014"}),
    error_codes=frozenset({"ZZZ-503-003"}),
    compose_services=frozenset({"mongo"}),
)


@pytest.mark.parametrize(
    "problem",
    [
        "[vision] REQ-YYY-001 has no test covering it",
        "[zeta] REQ-ZZZ-014 has no test covering it",
        "[errors#11] vision: error code YYY-404-001 has no test",
        "[errors#11] zeta: error code ZZZ-503-003 has no test",
        "[sdd#6] domain 'vision' is specified but src/domains/vision does not exist",
        "[architecture#domains] domain 'vision' is not registered in DOMAINS (src/main.py)",
        "[compose] service `mongo` of the spec is missing in docker-compose.yml",
        "[compose] service `app` does not depend on `mongo` as the spec says",
    ],
)
def test_listed_work_is_pending(problem: str) -> None:
    assert in_progress.is_pending(problem, WORK)


@pytest.mark.parametrize(
    "problem",
    [
        "[zeta] REQ-ZZZ-001 has no test covering it",
        "[vision] REQ-YYY-001 does not appear in specs/implementation/vision/",
        "[errors#11] zeta: error code ZZZ-404-001 has no test",
        "[sdd#6] domain 'extraction' is specified but src/domains/extraction does not exist",
        "[compose] service `llm` of the spec is missing in docker-compose.yml",
        "[conventions#1] tests/x.py:3 is not in English",
    ],
)
def test_everything_else_still_fails(problem: str) -> None:
    assert not in_progress.is_pending(problem, WORK)


def test_split_keeps_both_lists() -> None:
    blocking, pending = in_progress.split(["[zeta] REQ-ZZZ-014 has no test covering it", "[other] x"], WORK)
    assert (blocking, pending) == (["[other] x"], ["[zeta] REQ-ZZZ-014 has no test covering it"])


def test_finished_entries_are_stale() -> None:
    done = in_progress.Done(
        tests_text='@pytest.mark.req("REQ-ZZZ-014") ZZZ-503-003 REQ-YYY-001',
        coded_domains=frozenset({"vision"}),
        registered_domains=frozenset({"vision"}),
        compose_services=frozenset({"mongo"}),
        domain_requirements={"vision": frozenset({"REQ-YYY-001"})},
    )

    stale = in_progress.stale(WORK, done)

    assert len(stale) == 4
    assert all(problem.startswith("[in-progress]") for problem in stale)


def test_unfinished_entries_are_not_stale() -> None:
    done = in_progress.Done("", frozenset(), frozenset(), frozenset(), {"vision": frozenset({"REQ-YYY-001"})})
    assert in_progress.stale(WORK, done) == []


def test_the_file_accepts_only_the_known_keys(tmp_path: Path) -> None:
    folder = tmp_path / "specs" / "implementation"
    folder.mkdir(parents=True)
    (folder / "in_progress.yaml").write_text("domains: [vision]\nwhatever: [x]\n", encoding="utf-8")
    with pytest.raises(ValueError, match="whatever"):
        in_progress.load(tmp_path)
    assert in_progress.load(tmp_path / "nothing") == in_progress.InProgress()
