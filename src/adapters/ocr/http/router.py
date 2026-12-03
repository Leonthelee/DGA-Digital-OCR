import base64
from collections.abc import AsyncIterator
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Header, Path, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse

from src.adapters.ocr.http.route import JobUploadRoute
from src.adapters.ocr.http.schemas import JobOut
from src.container import get_create_ocr_job, get_get_ocr_job, get_get_ocr_job_result
from src.domains.ocr.models import NewJobRequest
from src.domains.ocr.services.create_ocr_job import CreateOcrJob
from src.domains.ocr.services.get_ocr_job import GetOcrJob
from src.domains.ocr.services.get_ocr_job_result import GetOcrJobResult
from src.infrastructure.http.schemas import PROBLEM_RESPONSE
from src.infrastructure.http.security import identity

BLOCK_SIZE_BYTES = 1_048_576
SHA256_HEX = r"^[0-9a-fA-F]{64}$"

router = APIRouter(tags=["jobs"])
_uploads = APIRouter(tags=["jobs"], route_class=JobUploadRoute)


def _problems(*statuses: int) -> dict[int | str, dict[str, object]]:
    # The 403 only documents what the BFF answers: this service never emits it (security.md).
    return dict.fromkeys(statuses, PROBLEM_RESPONSE)


async def _blocks(upload: UploadFile) -> AsyncIterator[bytes]:
    while block := await upload.read(BLOCK_SIZE_BYTES):
        yield block


@_uploads.post(
    "/jobs",
    operation_id="createOcrJob",
    summary="Create an OCR job for a PDF",
    description=(
        "Receives one PDF, checks its SHA-256, scans it with ClamAV and queues the job. The capture checks "
        "(resolution, color, orientation) run inside the job. The BFF validates the scope `ocr.jobs:write`; "
        "this service reads the `sub` of the token and binds the job to it."
    ),
    status_code=202,
    response_model=JobOut,
    responses=_problems(400, 401, 403, 409, 413, 415, 500, 503),
)
async def create_ocr_job(  # noqa: PLR0913  # one parameter per field of the contract
    request: Request,
    subject: Annotated[str, identity("ocr.jobs:write")],
    service: Annotated[CreateOcrJob, Depends(get_create_ocr_job)],
    idempotency_key: Annotated[UUID, Header(alias="Idempotency-Key")],
    file: Annotated[UploadFile, File()],
    hash_sha256: Annotated[str, Form(alias="hashSha256", pattern=SHA256_HEX)],
    fine_detail: Annotated[bool, Form(alias="fineDetail")] = False,
) -> JSONResponse:
    job = await service.execute(
        NewJobRequest(
            owner=subject,
            file=_blocks(file),
            declared_hash=hash_sha256,
            fine_detail=fine_detail,
            idempotency_key=str(idempotency_key),
        )
    )
    location = f"{request.scope.get('root_path', '')}/jobs/{job.job_id}"
    return JSONResponse(JobOut.of(job).body(), status_code=202, headers={"Location": location})


@router.get(
    "/jobs/{jobId}",
    operation_id="getOcrJob",
    summary="Read the state of an OCR job",
    description="Only the owner (the `sub` that created it) sees the job; anyone else gets 404. Scope `ocr.jobs:read`.",
    response_model=JobOut,
    responses=_problems(401, 403, 404, 500, 503),
)
async def get_ocr_job(
    subject: Annotated[str, identity("ocr.jobs:read")],
    service: Annotated[GetOcrJob, Depends(get_get_ocr_job)],
    job_id: Annotated[str, Path(alias="jobId")],
) -> JSONResponse:
    job = await service.execute(subject, job_id)
    return JSONResponse(JobOut.of(job).body(), headers={"Cache-Control": "no-store"})


@router.get(
    "/jobs/{jobId}/results",
    operation_id="getOcrJobResult",
    summary="Download the PDF/A with OCR of a completed job",
    description="The PDF/A with its text layer, with its SHA-256 in `Repr-Digest`. Scope `ocr.jobs:read`.",
    response_class=FileResponse,
    responses={
        200: {"description": "PDF/A with text layer", "content": {"application/pdf": {}}},
        **_problems(401, 403, 404, 409, 500, 503),
    },
)
async def get_ocr_job_result(
    subject: Annotated[str, identity("ocr.jobs:read")],
    service: Annotated[GetOcrJobResult, Depends(get_get_ocr_job_result)],
    job_id: Annotated[str, Path(alias="jobId")],
) -> FileResponse:
    result = await service.execute(subject, job_id)
    digest = base64.b64encode(bytes.fromhex(result.sha256)).decode()
    return FileResponse(
        result.path,
        media_type="application/pdf",
        headers={"Repr-Digest": f"sha-256=:{digest}:", "Cache-Control": "no-store"},
    )


router.include_router(_uploads)
