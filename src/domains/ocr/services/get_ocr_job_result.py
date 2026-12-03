from src.domains.ocr.errors import JobNotFoundError, ResultNotReadyError
from src.domains.ocr.models import JobResult, JobState
from src.domains.ocr.ports import WorkFiles
from src.domains.ocr.services.get_ocr_job import GetOcrJob


class GetOcrJobResult:
    """The PDF/A of a completed job, for its owner only (getOcrJobResult)."""

    def __init__(self, *, get_job: GetOcrJob, files: WorkFiles) -> None:
        self._get_job = get_job
        self._files = files

    async def execute(self, owner: str, job_id: str) -> JobResult:
        job = await self._get_job.execute(owner, job_id)
        if job.state is not JobState.COMPLETED:
            raise ResultNotReadyError()
        if not job.has_result or job.output_hash_sha256 is None:
            raise JobNotFoundError()  # the result was deleted after its time to live (REQ-OCR-027)
        return JobResult(path=self._files.output_path(job.job_id), sha256=job.output_hash_sha256)
