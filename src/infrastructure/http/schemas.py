from pydantic import BaseModel


class FieldErrorOut(BaseModel):
    field: str
    message: str


class ProblemOut(BaseModel):
    """Error RFC 9457 (application/problem+json)."""

    type: str
    title: str
    status: int
    detail: str | None = None
    code: str
    trace: str | None = None
    errors: list[FieldErrorOut] | None = None


# Documents the error responses of a route (RFC 9457 media type).
PROBLEM_RESPONSE: dict[str, object] = {
    "model": ProblemOut,
    "content": {"application/problem+json": {"schema": {"$ref": "#/components/schemas/ProblemOut"}}},
}
