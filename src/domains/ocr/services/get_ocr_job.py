from uuid import UUID

from src.domains.ocr.errors import JobNotFoundError
from src.domains.ocr.models import OcrJob
from src.domains.ocr.ports import JobRepository


def _is_uuid(value: str) -> bool:
    try:
        UUID(value)
    except ValueError:
        return False
    return True


class GetOcrJob:
    """The state of a job, for its owner only (getOcrJob)."""

    def __init__(self, *, jobs: JobRepository) -> None:
        self._jobs = jobs

    async def execute(self, owner: str, job_id: str) -> OcrJob:
        # An invalid id, a missing job and someone else's job share the answer (REQ-OCR-022).
        job = await self._jobs.get(job_id) if _is_uuid(job_id) else None
        if job is None or job.owner != owner:
            raise JobNotFoundError()
        return job
