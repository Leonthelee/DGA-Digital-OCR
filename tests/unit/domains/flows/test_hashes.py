import hashlib

import pytest

from src.domains.flows.canonical import canonical_json, result_sha256
from src.domains.flows.contracts import compare_versions, flow_content_sha256, node_content_sha256
from src.domains.flows.models import Determinism, FailurePolicy, FlowBranches, NodeKind, NodeRef

pytestmark = pytest.mark.req("REQ-FLOW-001")

DETERMINISM = Determinism(seed=0, device="cpu", deterministic=True, raster_dpi=None)


def _ocr_hash(params: dict[str, str]) -> str:
    return node_content_sha256("ocr", NodeKind.OCR, "1.0.0", params, None, DETERMINISM, 1800, FailurePolicy.FAIL)


def test_the_key_order_does_not_change_the_hash() -> None:
    assert _ocr_hash({"language": "spa", "pdfaLevel": "2b"}) == _ocr_hash({"pdfaLevel": "2b", "language": "spa"})


def test_one_param_changes_the_hash() -> None:
    assert _ocr_hash({"language": "spa", "pdfaLevel": "2b"}) != _ocr_hash({"language": "spa", "pdfaLevel": "3b"})


def test_a_fixed_vector_pins_the_algorithm() -> None:
    text = (
        '{"determinism":{"deterministic":true,"device":"cpu","rasterDpi":null,"seed":0},"kind":"ocr",'
        '"model":null,"nodeId":"ocr","onFailure":"fail","params":{"language":"spa","pdfaLevel":"2b"},'
        '"timeoutSeconds":1800,"version":"1.0.0"}'
    )
    assert _ocr_hash({"language": "spa", "pdfaLevel": "2b"}) == hashlib.sha256(text.encode()).hexdigest()


def test_canonical_json_keeps_non_ascii_text() -> None:
    text = "Ωmega"  # a non-ASCII letter, written as an escape so the source stays ASCII
    assert canonical_json({"b": text, "a": [1, 2.5]}) == ('{"a":[1,2.5],"b":"' + text + '"}').encode()
    assert result_sha256([1]) == hashlib.sha256(b"[1]").hexdigest()


def test_the_flow_hash_covers_its_shape() -> None:
    head = (NodeRef("pdfInspect", "1.0.0"), NodeRef("modeRouter", "1.0.0"))
    branch = (NodeRef("captureCheck", "1.0.0"), NodeRef("ocr", "1.0.0"))
    tail = (NodeRef("imageFingerprint", "1.0.0"),)
    one = flow_content_sha256("ocrStandard", "1.0.0", head, FlowBranches(branch, branch), tail)
    other = flow_content_sha256("ocrStandard", "1.0.0", head, FlowBranches(branch, branch[:1]), tail)
    assert one != other


@pytest.mark.parametrize(("a", "b", "sign"), [("1.10.0", "1.9.0", 1), ("1.0.0", "1.0.0", 0), ("0.9.9", "1.0.0", -1)])
def test_versions_compare_as_integers(a: str, b: str, sign: int) -> None:
    assert compare_versions(a, b) == sign
