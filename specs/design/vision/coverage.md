# Coverage of the inputs: vision

Every section of the input is accounted for here, so nothing it says is silently lost.

| Item | Source | Kind | Disposition | Where | Reason |
|---|---|---|---|---|---|
| A vision model to see and verify very old documents | flows-design-conversation.md §1 | other | covered | `README.md` | |
| Old freehand writing, stamps, seals, signatures, handwritten vs typewritten, damage, tables and plans | flows-design-conversation.md §2 | requirement | covered | `REQ-VIS-003` | |
| AGPL license of Ultralytics as a follow-up before production | flows-design-conversation.md §3 | other | covered | `dependencies.md` | |
| NVIDIA GPU with 16 GB or more, everything local | flows-design-conversation.md §4 | other | covered | `REQ-VIS-006` | |
| Local Mistral as a later node; no cloud OCR; no agent in "YOLO mode" | flows-design-conversation.md §5 | rule | covered | `dependencies.md` | |
| Versioned node contracts, flows, four eyes, pinning | flows-design-conversation.md §6 | rule | elsewhere | `flows` | |
| Almost deterministic: pinned weights, seeds, rasterization without Ghostscript, golden set | flows-design-conversation.md §7 | requirement | covered | `REQ-VIS-008` | |
| OCR stages become nodes, `/ocr/v1` unchanged | flows-design-conversation.md §8 | requirement | elsewhere | `flows` | |
| Advisory node, classes, review rules, locates but does not read | flows-design-conversation.md §9 | requirement | covered | `REQ-VIS-004` | |
| Local labeling with Label Studio, split by file, mAP per class, owner thresholds, weights pinned, GPU profile | flows-design-conversation.md §10 | requirement | covered | `REQ-VIS-015` | |
| Follow-ups: AGPL, HTR, Mistral, dataset retention | flows-design-conversation.md §11 | other | covered | `dependencies.md` | |
| Answers 2026-12-03: two handwriting classes, thresholds, first dataset size, bootstrap approval by pull request review | flows-design-conversation.md §12 | rule | covered | `REQ-VIS-016` | |
| Answers 2026-12-03: threshold for typewritten, cross-device tolerance, synthetic test weights, dataset on an encrypted disk | flows-design-conversation.md §13 | rule | covered | `REQ-VIS-009` | |
| Answers 2026-12-03: vision defaults kept and revised after the first evaluation; split 70 / 15 / 15 | flows-design-conversation.md §14 | rule | covered | `REQ-VIS-015` | |
| Two modes: the `oldHandwriting` regions choose the mode; HTR, AI and the JSON belong to other domains | flows-design-conversation.md §15 | rule | elsewhere | `flows` | |
| Answers of the closing round of the two modes (HTR, LLM, screen, MongoDB, router) | flows-design-conversation.md §16 | rule | elsewhere | `extraction` | |
| Starting values of `htr` and `aiAnalysis` | flows-design-conversation.md §17 | rule | elsewhere | `flows` | |
| GPU override file and test weights fallback | flows-design-conversation.md §18 | rule | covered | `dependencies.md` | |
