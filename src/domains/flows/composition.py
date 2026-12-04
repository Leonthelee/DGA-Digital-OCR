"""Flow composition rules (specs/design/flows/model.md, "Flow composition rules")."""

from collections.abc import Mapping, Sequence

from src.domains.flows.models import NewFlow, NodeKind, NodeRef

_HEADS = (
    (NodeKind.PDF_INSPECT, NodeKind.MODE_ROUTER),
    (NodeKind.PDF_INSPECT, NodeKind.VISION_LAYOUT, NodeKind.MODE_ROUTER),
)
_TAIL = (NodeKind.IMAGE_FINGERPRINT, NodeKind.PDFA_VALIDATE, NodeKind.ANTIVIRUS_SCAN)

RULE_HEAD = "rule 1 (head): exactly pdfInspect, optionally visionLayout, then modeRouter"
RULE_BRANCH_START = "rule 2 (branch): each branch starts with captureCheck, then ocr"
RULE_HTR = "rule 3 (htr): htr is allowed only in oldHandwriting, right after ocr"
RULE_AI = "rule 4 (aiAnalysis): aiAnalysis is optional and, when present, the last node of the branch"
RULE_TAIL = "rule 5 (tail): exactly imageFingerprint, pdfaValidate, antivirusScan"
RULE_UNIQUE = "rule 6 (unique nodes): a node id appears once per path that can run, with one version in the flow"


def _kinds_of(refs: Sequence[NodeRef], kinds: Mapping[str, NodeKind]) -> tuple[NodeKind, ...]:
    return tuple(kinds[ref.node_id] for ref in refs)


def _branch_problem(branch: tuple[NodeKind, ...], allows_htr: bool) -> str | None:
    if branch[:2] != (NodeKind.CAPTURE_CHECK, NodeKind.OCR):
        return RULE_BRANCH_START
    rest = branch[2:]
    if NodeKind.HTR in rest and (not allows_htr or rest[0] != NodeKind.HTR or rest.count(NodeKind.HTR) > 1):
        return RULE_HTR
    after_htr = rest[1:] if rest[:1] == (NodeKind.HTR,) else rest
    if NodeKind.AI_ANALYSIS in after_htr and after_htr != (NodeKind.AI_ANALYSIS,):
        return RULE_AI
    if after_htr not in {(), (NodeKind.AI_ANALYSIS,)}:
        return RULE_BRANCH_START  # a node kind that has no place in a branch
    return None


def check_composition(flow: NewFlow, kinds: Mapping[str, NodeKind]) -> str | None:
    """The text of the first broken rule, or None. `kinds` maps every referenced node id to its kind."""
    if _kinds_of(flow.head, kinds) not in _HEADS:
        return RULE_HEAD
    for branch, allows_htr in ((flow.branches.normalized, False), (flow.branches.old_handwriting, True)):
        problem = _branch_problem(_kinds_of(branch, kinds), allows_htr)
        if problem:
            return problem
    if _kinds_of(flow.tail, kinds) != _TAIL:
        return RULE_TAIL
    return RULE_UNIQUE if _repeats_a_node(flow) else None


def _repeats_a_node(flow: NewFlow) -> bool:
    """A node id twice in a path that can run, or with two versions anywhere (the branches may share a node)."""
    for branch in (flow.branches.normalized, flow.branches.old_handwriting):
        ids = [ref.node_id for ref in (*flow.head, *branch, *flow.tail)]
        if len(ids) != len(set(ids)):
            return True
    every = (*flow.head, *flow.branches.normalized, *flow.branches.old_handwriting, *flow.tail)
    return len({ref.node_id for ref in every}) != len(set(every))
