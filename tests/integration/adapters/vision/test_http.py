"""The vision HTTP adapter with its service replaced by a fake: statuses, bodies, headers and Problem codes."""

from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from typing import Any

import pytest
from fastapi.testclient import TestClient
from httpx import Response

from src import container
from src.adapters.vision.http.router import router
from src.domains.vision.errors import (
    ERROR_PREFIX,
    AnnotationRegistryUnavailableError,
    AnnotationsNotFoundError,
)
from src.domains.vision.models import (
    AnnotationReason,
    Annotations,
    AnnotationState,
    PageAnnotation,
    Region,
    ReviewFlag,
    VisionClass,
)
from src.infrastructure.http.domain_app import DomainRoute
from src.main import create_app

pytestmark = pytest.mark.integration

JOB = "6b1f0e2a-3c4d-4e5f-8a9b-0c1d2e3f4a5b"
PATH = f"/vision/v1/jobs/{JOB}/annotations"
SCOPE = "vision.annotations:read"
SHA = "a" * 64
RETRY_AFTER = 7


def _annotations(state: AnnotationState, **changes: Any) -> Annotations:
    fields: dict[str, Any] = {
        "job_id": JOB,
        "owner": "user-1",
        "state": state,
        "reason": None,
        "node_version": None,
        "node_content_sha256": None,
        "model_name": None,
        "weights_sha256": None,
        "device": None,
        "pages": (),
        "result_sha256": None,
        "created_at": None,
        "completed_at": None,
    }
    return Annotations(**{**fields, **changes})


COMPLETED = _annotations(
    AnnotationState.COMPLETED,
    node_version="1.0.0",
    node_content_sha256=SHA,
    model_name="layout-yolo",
    weights_sha256="b" * 64,
    device="cpu",
    result_sha256="c" * 64,
    created_at=datetime(2026, 12, 3, 9, 0, tzinfo=UTC),
    completed_at=datetime(2026, 12, 3, 9, 1, tzinfo=UTC),
    pages=(
        PageAnnotation(
            page=1,
            regions=(Region(VisionClass.OLD_HANDWRITING, (0.1, 0.2, 0.5, 0.6), 0.9),),
            flags=(ReviewFlag.HANDWRITING_PRESENT, ReviewFlag.FINE_DETAIL_SUGGESTED),
        ),
        PageAnnotation(page=2, regions=(), flags=()),
    ),
)


class FakeService:
    def __init__(self, answer: Annotations | Exception) -> None:
        self._answer = answer
        self.calls: list[tuple[str, str]] = []

    async def execute(self, owner: str, job_id: str) -> Annotations:
        self.calls.append((owner, job_id))
        if isinstance(self._answer, Exception):
            raise self._answer
        return self._answer


@pytest.fixture
def serve(fresh_container: None) -> Iterator[Callable[[Annotations | Exception], tuple[TestClient, FakeService]]]:
    def _serve(answer: Annotations | Exception) -> tuple[TestClient, FakeService]:
        fake = FakeService(answer)
        # `vision` is registered in `DOMAINS` by task 8; here the app mounts only the adapter under test.
        route = DomainRoute(
            name="vision", error_prefix=ERROR_PREFIX, router=router, title="Vision API", api_version="1.0.0"
        )
        app = create_app([route])
        app.state.domain_apps["vision"].dependency_overrides[container.get_get_vision_annotations] = lambda: fake
        return TestClient(app, raise_server_exceptions=False), fake

    yield _serve


def assert_problem(response: Response, status: int, code: str) -> dict[str, Any]:
    assert response.status_code == status, response.text
    assert response.headers["content-type"].startswith("application/problem+json")
    assert response.headers.get("cache-control") == "no-store"
    problem: dict[str, Any] = response.json()
    assert (problem["status"], problem["code"]) == (status, code)
    assert {"type", "title", "trace"} <= set(problem)
    return problem


@pytest.mark.req("REQ-VIS-010")
def test_completed_annotations(serve: Any, auth: Callable[..., dict[str, str]]) -> None:
    client, fake = serve(COMPLETED)

    response = client.get(PATH, headers=auth(SCOPE))

    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    body = response.json()
    assert "owner" not in body
    assert "createdAt" not in body
    assert body == {
        "jobId": JOB,
        "state": "completed",
        "reason": None,
        "nodeVersion": "1.0.0",
        "nodeContentSha256": SHA,
        "modelName": "layout-yolo",
        "weightsSha256": "b" * 64,
        "device": "cpu",
        "resultSha256": "c" * 64,
        "pages": [
            {
                "page": 1,
                "regions": [{"class": "oldHandwriting", "box": [0.1, 0.2, 0.5, 0.6], "confidence": 0.9}],
                "flags": ["handwritingPresent", "fineDetailSuggested"],
            },
            {"page": 2, "regions": [], "flags": []},
        ],
        "completedAt": "2026-12-03T09:01:00Z",
    }
    assert fake.calls == [("user-1", JOB)]


@pytest.mark.req("REQ-VIS-010")
@pytest.mark.parametrize(
    ("answer", "state", "reason"),
    [
        (_annotations(AnnotationState.PENDING), "pending", None),
        (_annotations(AnnotationState.NOT_RUN), "notRun", None),
        (_annotations(AnnotationState.FAILED, reason=AnnotationReason.TIMEOUT), "failed", "timeout"),
    ],
)
def test_derived_and_failed_states(
    serve: Any, auth: Callable[..., dict[str, str]], answer: Annotations, state: str, reason: str | None
) -> None:
    client, _ = serve(answer)

    body = client.get(PATH, headers=auth(SCOPE)).json()

    assert (body["state"], body["reason"], body["pages"]) == (state, reason, [])
    assert (body["nodeVersion"], body["modelName"], body["device"], body["completedAt"]) == (None, None, None, None)
    assert set(body) >= {"nodeContentSha256", "weightsSha256", "resultSha256"}  # present as null, not omitted


@pytest.mark.req("REQ-VIS-012")
def test_missing_token_or_subject_answers_401(serve: Any, make_token: Callable[..., str]) -> None:
    client, fake = serve(COMPLETED)

    assert_problem(client.get(PATH), 401, "VIS-401-001")
    token_without_subject = make_token(SCOPE, subject="")
    assert_problem(client.get(PATH, headers={"Authorization": f"Bearer {token_without_subject}"}), 401, "VIS-401-001")
    assert fake.calls == []


@pytest.mark.req("REQ-VIS-011")
def test_not_found_has_one_answer(serve: Any, auth: Callable[..., dict[str, str]]) -> None:
    client, _ = serve(AnnotationsNotFoundError())

    bodies = [client.get(f"/vision/v1/jobs/{job}/annotations", headers=auth(SCOPE)) for job in (JOB, "not-a-uuid")]

    problems = [assert_problem(response, 404, "VIS-404-001") for response in bodies]
    assert problems[0]["detail"] == problems[1]["detail"]
    assert problems[0]["title"] == problems[1]["title"]


@pytest.mark.req("REQ-VIS-010")
def test_registry_unavailable_answers_503(serve: Any, auth: Callable[..., dict[str, str]]) -> None:
    client, _ = serve(AnnotationRegistryUnavailableError(RETRY_AFTER))

    response = client.get(PATH, headers=auth(SCOPE))

    assert_problem(response, 503, "VIS-503-001")
    assert response.headers["retry-after"] == str(RETRY_AFTER)


@pytest.mark.req("REQ-VIS-010")
def test_generic_errors(serve: Any, auth: Callable[..., dict[str, str]]) -> None:
    client, _ = serve(COMPLETED)

    assert_problem(client.get("/vision/v1/unknown", headers=auth(SCOPE)), 404, "VIS-404-000")
    assert_problem(client.post(PATH, headers=auth(SCOPE)), 405, "VIS-405-000")
