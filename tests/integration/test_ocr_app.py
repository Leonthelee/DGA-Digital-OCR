"""The ocr application as wired: its domain, readiness checks and background workers."""

import asyncio
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient

from src import container, main

pytestmark = pytest.mark.integration


def test_the_ocr_domain_is_mounted_with_its_swagger(fresh_container) -> None:
    client = TestClient(main.create_app())
    assert client.get("/ocr/v1/docs").status_code == 200
    assert "/jobs" in client.get("/ocr/v1/openapi.json").json()["paths"]


def test_readiness_checks_the_work_folder_and_the_registry_but_never_clamav(fresh_container) -> None:
    assert set(container.get_readiness_checks()) == {"work_folder", "job_registry"}


class CountingProcess:
    """A queue of `jobs` jobs that records how many run at the same moment."""

    def __init__(self, jobs: int) -> None:
        self.left = jobs
        self.running = 0
        self.most = 0
        self.done = 0

    async def execute(self) -> bool:
        if self.left == 0:
            return False
        self.left -= 1
        self.running += 1
        self.most = max(self.most, self.running)
        await asyncio.sleep(0.05)
        self.running -= 1
        self.done += 1
        return True


class Nothing:
    def __init__(self) -> None:
        self.calls = 0

    async def execute(self, *_: object) -> int:
        self.calls += 1
        return 0


@pytest.mark.req("REQ-OCR-025")
@pytest.mark.req("REQ-OCR-027")
async def test_workers_never_run_more_jobs_than_allowed_and_recover_first(fresh_container, monkeypatch) -> None:
    monkeypatch.setenv("APP_OCR_MAX_RUNNING_JOBS", "2")
    monkeypatch.setenv("APP_OCR_POLL_INTERVAL_SECONDS", "0.01")
    process, recover, purge = CountingProcess(jobs=7), Nothing(), Nothing()
    monkeypatch.setattr(main, "get_process_next_job", lambda: process)
    monkeypatch.setattr(main, "get_recover_unfinished_jobs", lambda: recover)
    monkeypatch.setattr(main, "get_purge_expired_results", lambda: purge)

    task = asyncio.create_task(main._run_jobs(datetime.now(UTC)))
    await asyncio.sleep(0.6)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task

    assert recover.calls == 1
    assert (process.done, process.most) == (7, 2)


async def test_a_failing_job_does_not_stop_its_worker(monkeypatch) -> None:
    calls = 0

    async def flaky() -> bool:
        nonlocal calls
        calls += 1
        if calls == 1:
            raise RuntimeError("boom")
        return calls < 3

    worker = asyncio.create_task(main._work(flaky, asyncio.Event(), poll_seconds=0.01))
    await asyncio.sleep(0.1)
    worker.cancel()
    with pytest.raises(asyncio.CancelledError):
        await worker
    assert calls >= 3
