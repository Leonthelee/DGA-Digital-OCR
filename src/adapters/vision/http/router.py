from typing import Annotated

from fastapi import APIRouter, Depends, Path
from fastapi.responses import JSONResponse

from src.adapters.vision.http.schemas import AnnotationsOut
from src.container import get_get_vision_annotations
from src.domains.vision.services.get_vision_annotations import GetVisionAnnotations
from src.infrastructure.http.schemas import PROBLEM_RESPONSE
from src.infrastructure.http.security import identity

router = APIRouter(tags=["annotations"])


@router.get(
    "/jobs/{jobId}/annotations",
    operation_id="getVisionAnnotations",
    summary="Read the vision annotations of an OCR job",
    description="Only the owner of the OCR job sees them; anyone else gets 404. Scope `vision.annotations:read`.",
    response_model=AnnotationsOut,
    # The 403 only documents what the BFF answers: this service never emits it.
    responses=dict.fromkeys((401, 403, 404, 500, 503), PROBLEM_RESPONSE),
)
async def get_vision_annotations(
    subject: Annotated[str, identity("vision.annotations:read")],
    service: Annotated[GetVisionAnnotations, Depends(get_get_vision_annotations)],
    job_id: Annotated[str, Path(alias="jobId")],  # a plain string: a non-UUID answers 404 (REQ-VIS-011)
) -> JSONResponse:
    annotations = await service.execute(subject, job_id)
    return JSONResponse(AnnotationsOut.of(annotations).body(), headers={"Cache-Control": "no-store"})
