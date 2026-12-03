import hashlib
from collections.abc import AsyncIterator
from pathlib import Path

import pytest

from src.domains.ocr.errors import FileTooLargeError
from src.repositories.ocr.disk_work_files import DiskWorkFiles

pytestmark = pytest.mark.integration

JOB = "6f1c2a52-3c1d-4d55-9e3a-2b2c1d0e9f10"


async def blocks(*parts: bytes) -> AsyncIterator[bytes]:
    for part in parts:
        yield part


@pytest.mark.req("REQ-OCR-002")
async def test_the_input_is_stored_while_it_is_hashed(tmp_path: Path) -> None:
    files = DiskWorkFiles(tmp_path)
    stored = await files.store_input(JOB, blocks(b"%PDF-", b"1.7 page"), max_bytes=100)
    assert stored.sha256 == hashlib.sha256(b"%PDF-1.7 page").hexdigest()
    assert stored.size_bytes == 13
    assert files.input_path(JOB).read_bytes() == b"%PDF-1.7 page"
    assert await files.hash_of(files.input_path(JOB)) == stored.sha256


@pytest.mark.req("REQ-OCR-006")
async def test_a_file_past_the_limit_is_refused_and_nothing_is_kept(tmp_path: Path) -> None:
    files = DiskWorkFiles(tmp_path)
    with pytest.raises(FileTooLargeError):
        await files.store_input(JOB, blocks(b"x" * 60, b"x" * 60), max_bytes=100)
    assert not (tmp_path / JOB).exists()


@pytest.mark.req("REQ-OCR-027")
async def test_inputs_jobs_and_leftovers_are_deleted(tmp_path: Path) -> None:
    files = DiskWorkFiles(tmp_path)
    await files.store_input(JOB, blocks(b"%PDF"), max_bytes=100)
    files.output_path(JOB).write_bytes(b"%PDF out")
    await files.delete_input(JOB)
    assert not files.input_path(JOB).exists() and files.output_path(JOB).exists()
    await files.delete_job(JOB)
    assert not (tmp_path / JOB).exists()
    (tmp_path / "left-behind").mkdir()
    (tmp_path / "stray.tmp").write_bytes(b"x")
    await files.clear_all()
    assert not any(tmp_path.iterdir())  # noqa: ASYNC240  # a test assertion, not service code


async def test_the_work_folder_reports_it_is_writable(tmp_path: Path) -> None:
    await DiskWorkFiles(tmp_path / "work").check_writable()
    assert not any((tmp_path / "work").iterdir())  # noqa: ASYNC240  # a test assertion, not service code


async def test_blocks_stream_a_file(tmp_path: Path) -> None:
    files = DiskWorkFiles(tmp_path)
    path = tmp_path / "f.pdf"
    path.write_bytes(b"a" * 3_000_000)
    assert b"".join([block async for block in files.blocks(path)]) == b"a" * 3_000_000
