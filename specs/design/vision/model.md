# Domain model: vision

## Classes
| Class | What it marks | Source |
|---|---|---|
| `handwriting` | Text written by hand in a modern hand | flows-design-conversation.md §2 |
| `oldHandwriting` | Old freehand writing of the early decades of the DGA (1925 on), labeled apart because its letter forms differ | flows-design-conversation.md §2, §12 |
| `typewritten` | Typewritten or printed text | flows-design-conversation.md §2 |
| `stamp` | Ink stamp (timbre) | flows-design-conversation.md §2 |
| `seal` | Seal (sello), embossed or inked | flows-design-conversation.md §2 |
| `signature` | Handwritten signature | flows-design-conversation.md §2 |
| `table` | Table | flows-design-conversation.md §2 |
| `drawing` | Plan, map or technical drawing (plano, croquis) | flows-design-conversation.md §2 |
| `damage` | Stain, tear, missing piece, faded ink or illegible area | flows-design-conversation.md §2 |

The owner chose two classes for handwriting from the start (flows-design-conversation.md §12). Labelers decide between them by the letter forms, not by the date of the file; the decade of the file is kept in the dataset to check that choice.

## Entities

### Annotations (one per OCR job whose flow has `visionLayout`)
| Attribute | Type | Notes |
|---|---|---|
| `job_id` | UUID | The OCR job; exposed as `jobId`. |
| `owner` | text | `sub` of the OCR job owner. Never exposed. |
| `state` | `AnnotationState` | See below. |
| `reason` | `AnnotationReason`, nullable | Only when `failed`. |
| `node_version`, `node_content_sha256` | | The `visionLayout` contract that ran (`flows`). |
| `model_name`, `weights_sha256` | | From the contract. |
| `device` | `cpu` or `cuda` | From the contract. |
| `pages` | list of `PageAnnotation` | Every page of the input, in order. |
| `result_sha256` | 64 lowercase hex, nullable | SHA-256 of the canonical JSON of `pages`; the `resultSha256` of the run step. |
| `created_at`, `completed_at` | UTC timestamps | |

### PageAnnotation
`page` (integer from 1), `regions` (list of `Region`, sorted by class, then top, then left), `flags` (set of `ReviewFlag`, sorted).

### Region
| Attribute | Type | Notes |
|---|---|---|
| `class` | one of the classes above | |
| `box` | four numbers `[left, top, right, bottom]` | Fractions of the page as displayed (after `/Rotate`), from 0 to 1, rounded to 4 decimals. |
| `confidence` | number 0 to 1, 3 decimals | At or above the contract's `confidenceThreshold`. |

## Enumerations
- **`AnnotationState`**: `pending` (the node has not run yet), `completed`, `failed`, `notRun` (the job ended before the node, for example `rejected` by `captureCheck`).
- **`AnnotationReason`**: `modelIntegrityFailed` (the weights file does not match its SHA-256), `deviceUnavailable` (the contract asks `cuda` and no GPU is available), `timeout`, `processingError`.
- **`ReviewFlag`**:

| Flag | Rule | Meaning for the human quality control |
|---|---|---|
| `handwritingPresent` | At least one `handwriting` or `oldHandwriting` region | The OCR text of this page is not reliable; read the image |
| `fineDetailSuggested` | At least one `table` or `drawing` region and the job was sent without `fineDetail` | The procedure asks 600 dpi for fine detail (procedimiento-digitalizacion-documental.pdf §8); consider capturing again |
| `damagePresent` | At least one `damage` region | Check legibility against the paper original |
| `authenticityMarksPresent` | At least one `stamp`, `seal` or `signature` region | Check that stamps, seals and signatures are complete and legible |

## State transitions
```
pending ──► completed
        ├─► failed
        └─► notRun
```

## Dataset and evaluation (training tools, outside the service)
- **Labeled page:** a page image exported at the contract's `rasterDpi`, with its regions, its file number (expediente) and its decade when known.
- **Dataset manifest:** for every page, the SHA-256 of the image and of its labels, the split, and the file number; plus the SHA-256 of the manifest itself.
- **Split:** train, validation and test by file number, so all pages of a file are in one split; proportions 70 / 15 / 15 (`dependencies.md`, decision 15).
- **Evaluation report:** per class, precision, recall, mAP at IoU 0.5 and mAP at IoU 0.5 to 0.95 on the test split, with the dataset manifest hash and the weights hash.

## Invariants
1. The annotations never change the PDF: the `imageFingerprint` node of the same flow proves the images are byte-identical.
2. `completed` has `result_sha256`; `failed` has a `reason`; `pending` and `notRun` have neither.
3. Every box is inside the page: `0 ≤ left < right ≤ 1` and `0 ≤ top < bottom ≤ 1`.
4. The state of the OCR job never depends on the annotations.
