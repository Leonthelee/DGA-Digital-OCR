# Coverage of the inputs: flows

Every section of the input is accounted for here, so nothing it says is silently lost.

| Item | Source | Kind | Disposition | Where | Reason |
|---|---|---|---|---|---|
| A vision model to see and verify very old documents, and a flow whose node contracts can be modified inside the flow, almost deterministic | flows-design-conversation.md §1 | other | covered | `README.md` | |
| Detection targets: old handwriting, stamps, seals, signatures, handwritten vs typewritten, damage, tables and plans | flows-design-conversation.md §2 | requirement | elsewhere | `vision` | |
| AGPL license of Ultralytics as a follow-up before production | flows-design-conversation.md §3 | other | elsewhere | `vision` | |
| NVIDIA GPU with 16 GB or more, everything local | flows-design-conversation.md §4 | other | elsewhere | `vision` | |
| Local Mistral as a later node; no cloud OCR; no agent in "YOLO mode" | flows-design-conversation.md §5 | rule | elsewhere | `vision` | |
| Versioned node contracts with parameters, bounds, model, determinism, timeout and failure policy | flows-design-conversation.md §6 | entity | covered | `REQ-FLOW-001` | |
| Flows as ordered lists of node versions, linear first | flows-design-conversation.md §6 | entity | covered | `REQ-FLOW-006` | |
| Draft, validation, approval by a second person, pinning, audit | flows-design-conversation.md §6 | rule | covered | `REQ-FLOW-009` | |
| Almost deterministic: pinned weights, seeds, fixed rasterization, manifest, golden set | flows-design-conversation.md §7 | requirement | covered | `REQ-FLOW-014` | |
| OCR stages become nodes, `/ocr/v1` unchanged, image check mandatory | flows-design-conversation.md §8 | requirement | covered | `REQ-FLOW-018` | |
| The vision node: advisory, classes, rules, locates but does not read | flows-design-conversation.md §9 | requirement | elsewhere | `vision` | |
| Dataset, labeling, split by file, evaluation, thresholds, GPU profile | flows-design-conversation.md §10 | requirement | elsewhere | `vision` | |
| Follow-ups: AGPL, HTR, Mistral, dataset retention | flows-design-conversation.md §11 | other | elsewhere | `vision` | |
| Answers 2026-12-03: bootstrap flow approved by the pull request review; vision classes, thresholds and dataset | flows-design-conversation.md §12 | rule | covered | `REQ-FLOW-013` | |
| Answers 2026-12-03: vision thresholds, tolerance, test weights and dataset storage | flows-design-conversation.md §13 | rule | elsewhere | `vision` | |
| Answers 2026-12-03: retire approved node versions, drafts only rejected, vision defaults, split | flows-design-conversation.md §14 | rule | covered | `REQ-FLOW-019` | |
| Two modes chosen by vision or forced by the caller, branches with their own node versions | flows-design-conversation.md §15 | requirement | covered | `REQ-FLOW-021` | |
| n8n as external orchestrator, workflows versioned and reviewed | flows-design-conversation.md §15 | rule | covered | `REQ-FLOW-023` | |
| HTR text only in the JSON, MongoDB for the JSON, local Mistral agent | flows-design-conversation.md §15 | requirement | elsewhere | `extraction` | |
| Answers of the closing round of the two modes: router 30%, `mode` field of `ocr`; HTR, LLM, screen and MongoDB for `extraction` | flows-design-conversation.md §16 | rule | covered | `REQ-FLOW-021` | |
| Starting values of `htr` and `aiAnalysis`, revised after the first evaluation | flows-design-conversation.md §17 | rule | covered | `dependencies.md` | |
| Answers on the implementation questions of `extraction` and `vision` | flows-design-conversation.md §18 | rule | elsewhere | `extraction` | |
