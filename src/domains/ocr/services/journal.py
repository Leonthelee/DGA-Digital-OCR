"""The audit trail of a job (REQ-OCR-028): every state change, never a file name, its content or recognized text."""

from src.core.logging import get_logger
from src.domains.ocr.models import JobOutcome, JobState, OcrJob

_log = get_logger("ocr_jobs")


def record_state(job: OcrJob, state: JobState, outcome: JobOutcome | None = None) -> None:
    _log.info(
        "ocr_job_state_changed",
        job_id=job.job_id,
        owner=job.owner,
        state=state.value,
        reasons=[{"code": r.code.value, "pages": list(r.pages)} for r in (outcome.reasons if outcome else ())],
        input_hash_sha256=job.input_hash_sha256,
        output_hash_sha256=outcome.output_hash_sha256 if outcome else None,
    )
