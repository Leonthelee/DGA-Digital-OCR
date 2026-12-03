from dataclasses import replace

import pytest

from src.domains.flows.composition import (
    RULE_AI,
    RULE_BRANCH_START,
    RULE_HEAD,
    RULE_HTR,
    RULE_TAIL,
    RULE_UNIQUE,
    check_composition,
)
from src.domains.flows.models import FlowBranches, NewFlow, NodeKind, NodeRef

pytestmark = pytest.mark.req("REQ-FLOW-006")

KINDS = {
    "pdfInspect": NodeKind.PDF_INSPECT,
    "visionLayout": NodeKind.VISION_LAYOUT,
    "modeRouter": NodeKind.MODE_ROUTER,
    "captureCheck": NodeKind.CAPTURE_CHECK,
    "captureCheckOld": NodeKind.CAPTURE_CHECK,
    "ocr": NodeKind.OCR,
    "ocrOld": NodeKind.OCR,
    "htr": NodeKind.HTR,
    "aiAnalysis": NodeKind.AI_ANALYSIS,
    "aiAnalysisOld": NodeKind.AI_ANALYSIS,
    "imageFingerprint": NodeKind.IMAGE_FINGERPRINT,
    "pdfaValidate": NodeKind.PDFA_VALIDATE,
    "antivirusScan": NodeKind.ANTIVIRUS_SCAN,
}
HEAD = ("pdfInspect", "modeRouter")
TAIL = ("imageFingerprint", "pdfaValidate", "antivirusScan")


def _flow(
    normalized: tuple[str, ...] = ("captureCheck", "ocr"),
    old: tuple[str, ...] = ("captureCheckOld", "ocrOld"),
    head: tuple[str, ...] = HEAD,
    tail: tuple[str, ...] = TAIL,
) -> NewFlow:
    def refs(ids: tuple[str, ...]) -> tuple[NodeRef, ...]:
        return tuple(NodeRef(node_id, "1.0.0") for node_id in ids)

    return NewFlow("ocrStandard", "1.0.0", refs(head), FlowBranches(refs(normalized), refs(old)), refs(tail), "c")


def test_the_bootstrap_shape_passes() -> None:
    assert check_composition(_flow(old=("captureCheck", "ocr")), KINDS) is None  # both branches share the nodes
    assert check_composition(_flow(), KINDS) is None


def test_the_full_shape_passes() -> None:
    flow = _flow(
        normalized=("captureCheck", "ocr", "aiAnalysis"),
        old=("captureCheckOld", "ocrOld", "htr", "aiAnalysisOld"),
        head=("pdfInspect", "visionLayout", "modeRouter"),
    )
    assert check_composition(flow, KINDS) is None


@pytest.mark.parametrize("head", [("modeRouter",), ("pdfInspect",), ("visionLayout", "pdfInspect", "modeRouter")])
def test_head_rule(head: tuple[str, ...]) -> None:
    assert check_composition(_flow(head=head), KINDS) == RULE_HEAD


@pytest.mark.parametrize(
    "branch", [("ocr",), ("ocr", "captureCheck"), ("captureCheck",), ("captureCheck", "ocr", "pdfaValidate")]
)
def test_branch_start_rule(branch: tuple[str, ...]) -> None:
    assert check_composition(_flow(normalized=branch), KINDS) == RULE_BRANCH_START


def test_htr_only_in_old_handwriting_right_after_ocr() -> None:
    assert check_composition(_flow(normalized=("captureCheck", "ocr", "htr")), KINDS) == RULE_HTR
    assert check_composition(_flow(old=("captureCheckOld", "ocrOld", "aiAnalysis", "htr")), KINDS) in {
        RULE_HTR,
        RULE_AI,
    }


def test_ai_analysis_is_last() -> None:
    old = ("captureCheckOld", "ocrOld", "aiAnalysisOld", "htr")
    assert check_composition(_flow(old=old), KINDS) == RULE_HTR
    normalized = ("captureCheck", "ocr", "aiAnalysis", "aiAnalysisOld")
    assert check_composition(_flow(normalized=normalized), KINDS) == RULE_AI


@pytest.mark.parametrize(
    "tail", [("imageFingerprint", "pdfaValidate"), ("pdfaValidate", "imageFingerprint", "antivirusScan")]
)
def test_tail_rule(tail: tuple[str, ...]) -> None:
    assert check_composition(_flow(tail=tail), KINDS) == RULE_TAIL


def test_a_node_id_has_one_version_in_the_flow() -> None:
    flow = _flow(old=("captureCheck", "ocr"))
    old = (flow.branches.old_handwriting[0], NodeRef("ocr", "1.1.0"))
    assert check_composition(replace(flow, branches=FlowBranches(flow.branches.normalized, old)), KINDS) == RULE_UNIQUE
