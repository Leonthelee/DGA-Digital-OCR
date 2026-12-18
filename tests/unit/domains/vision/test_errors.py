import pytest

from src.core.errors import ProblemError
from src.domains.vision import errors

pytestmark = pytest.mark.req("REQ-VIS-011")


def test_annotations_not_found_is_vis_404_001() -> None:
    error = errors.AnnotationsNotFoundError()

    assert (error.status, error.code) == (404, "VIS-404-001")
    assert error.title
    assert isinstance(error, ProblemError)


def test_registry_unavailable_is_vis_503_001_with_retry_after() -> None:
    error = errors.AnnotationRegistryUnavailableError(9)

    assert (error.status, error.code, error.retry_after_seconds) == (503, "VIS-503-001", 9)
    assert error.title
