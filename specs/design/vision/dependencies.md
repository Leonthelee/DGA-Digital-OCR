# Dependencies and open questions: vision

## Other domains
- **`flows`** (same repository): the `visionLayout` node contract (parameters, model, determinism) and the run manifest. `flows` refuses to approve a contract whose weights are not in the model store.
- **`flows`, `modeRouter`**: chooses the `oldHandwriting` mode from the share of pages with an `oldHandwriting` region; the annotations are the input of that decision (flows-design-conversation.md §15).
- **`extraction`**: `htr` reads the `handwriting` and `oldHandwriting` regions found here, and each page of the record copies its review flags.
- **`ocr`** (same repository): the job, its owner and its input. The `imageFingerprint` node of the OCR flow proves that this node changed nothing.

External programs and libraries:
- **Ultralytics YOLO** (AGPL-3.0) for detection, with PyTorch and CUDA on the GPU image. Imported only in `src/repositories/vision/` and in `training/`.
- **pypdfium2** (Apache-2.0 / BSD-3-Clause) to render pages, in the service and in the export tool.
- **Label Studio** (Apache-2.0), run locally by people to label pages; not part of the service image.
- **NVIDIA Container Toolkit** on the host, for the GPU override file `docker-compose.gpu.yml`.

## Decisions
1. **Owner, 2026-12-03:** the detector covers old freehand writing (1925 on), stamps, seals and signatures, handwritten versus typewritten text, damage, and tables and plans (flows-design-conversation.md §2).
2. **Owner, 2026-12-03:** the AGPL license of Ultralytics is a follow-up before production; it is used locally meanwhile (§3).
3. **Owner, 2026-12-03:** the local machine has an NVIDIA GPU with 16 GB or more; everything runs locally (§4).
4. The node is advisory, never changes the PDF, and its failure never fails the job (§9, proposal accepted with the plan).
5. Weights are pinned by SHA-256; no fallback between devices (§7, proposal accepted with the plan).
6. The dataset is split by file number and labeled locally with Label Studio (§10, proposal accepted with the plan).
7. Mistral OCR (cloud) is not used and no agent runs in "YOLO mode" (§5).
8. **Owner, 2026-12-03:** old handwriting is its own class, `oldHandwriting`, apart from `handwriting`, from the start (§12).
9. **Owner, 2026-12-03:** acceptance thresholds on the test split: mAP at IoU 0.5 of at least 0.80 for `signature`, `stamp`, `seal`, `table` and `drawing`; recall of at least 0.90 for `handwriting`, `oldHandwriting` and `damage` (§12). `typewritten` must reach recall of at least 0.90 too (§13).
10. **Owner, 2026-12-03:** the first labeling covers about 1,500 pages from at least 100 files spread over the decades, with every class present at least 200 times (§12).
11. **Owner, 2026-12-03:** the cross-device tolerance of the golden set is IoU of at least 0.95 and confidence difference of at most 0.02 per matched region, with the same classes per page; on the same device the output stays byte-identical (§13).
12. **Owner, 2026-12-03:** the test weights for CI and the local stack come from a tiny model trained deterministically on synthetic pages by a script; only the script and the SHA-256 of its output are committed (§13).
13. **Owner, 2026-12-03:** the labeled dataset lives on an encrypted disk (BitLocker) of the owner's machine, outside the repository and outside any image; only its manifest of hashes is committed (§13).
14. **Owner, 2026-12-03:** the first `visionLayout` contract uses the defaults of `flows/model.md` and is revised after the first evaluation (§14).
15. **Owner, 2026-12-03:** the dataset is split 70 / 15 / 15 by file number (§14).
16. **Owner, 2026-12-03:** the CUDA image runs with the override file `docker-compose.gpu.yml`, not a compose profile (§18).
17. **Owner, 2026-12-03:** if CI cannot reproduce the committed SHA-256 of the test weights, the synthetic weights file itself is committed (§18).

## Follow-ups outside the design
| Follow-up | Owner | When | Related |
|---|---|---|---|
| License of Ultralytics YOLO (AGPL-3.0): commercial license or an Apache-licensed detector (for example RT-DETR) behind the same node contract. | Owner and legal | Before production | Decision 2 |
| An HTR node to transcribe old handwriting where `handwritingPresent` is set. | Owner | After the first model | `README.md` |
| A node with a local Mistral model that reads the OCR text and proposes metadata, never changing the PDF. | Owner | After the first model | flows-design-conversation.md §5 |
| Retention and custody of the labeled dataset, which holds images of official documents. | Owner and Unidad de Gestión Documental | Before labeling real files | `security.md` |
| **Blocking before production.** Who checks the scope `vision.annotations:read` (no BFF today). | Owner and KrakenD team | Before exposing real documents | `security.md` |

## Open questions
None.
