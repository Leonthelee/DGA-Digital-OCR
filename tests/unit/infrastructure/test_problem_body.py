"""The body of a Problem follows the shared schema: `detail` is a string when it is present (D-12)."""

from src.infrastructure.http.errors import problem_body


def test_a_problem_without_text_has_no_detail_key():
    body = problem_body(status=401, code="DOC-401-001", title="Missing or unreadable token")

    assert "detail" not in body
    assert body["code"] == "DOC-401-001"
    assert body["status"] == 401


def test_a_problem_with_text_keeps_it():
    body = problem_body(status=404, code="DOC-404-004", title="Not found", detail="A file of the list does not exist.")

    assert body["detail"] == "A file of the list does not exist."


def test_errors_appear_only_when_there_are_some():
    assert "errors" not in problem_body(status=422, code="DOC-422-003", title="Too large")
    with_errors = problem_body(
        status=422, code="DOC-422-001", title="Invalid", errors=[{"field": "/nodeIds", "message": "required"}]
    )
    assert with_errors["errors"] == [{"field": "/nodeIds", "message": "required"}]
