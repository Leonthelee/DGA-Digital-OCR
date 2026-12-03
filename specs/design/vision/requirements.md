# Requirements: vision

Every requirement has a unique ID `REQ-VIS-NNN` and is written so it can be verified by a test. `C` stands for `flows-design-conversation.md`; the Source column writes the file name in full because `check_design.py` looks for it. Requirements about the training tools have no operation of their own; they name the operation whose answers depend on the weights they produce.

## The visionLayout node

| ID | Requirement | Operation(s) | Priority | Source |
|---|---|---|---|---|
| REQ-VIS-001 | The node must render every page of the input as displayed (after `/Rotate`) at the contract's `rasterDpi` with pypdfium2, never with Ghostscript, run the detector with the contract's weights, `imageSize`, `confidenceThreshold`, `iouThreshold` and `classes`, and record the annotations of every page. | `getVisionAnnotations` | must | flows-design-conversation.md §7, §9 |
| REQ-VIS-002 | The node must never write to the PDF of the job; after a flow that ran it, the image fingerprints of input and output must be equal (the `imageFingerprint` node of `flows`). | `getVisionAnnotations` | must | flows-design-conversation.md §9 |
| REQ-VIS-003 | Each region must carry one of the classes of `model.md`, a box in page fractions rounded to 4 decimals inside the page, and a confidence rounded to 3 decimals at or above `confidenceThreshold`. Regions of classes not in the contract's `classes` are not reported. | `getVisionAnnotations` | must | flows-design-conversation.md §2, §9 |
| REQ-VIS-004 | Each page must carry the review flags whose rules hold (`model.md`, `ReviewFlag`) and no other. | `getVisionAnnotations` | must | flows-design-conversation.md §9 |
| REQ-VIS-005 | Before loading weights, the node must compute the SHA-256 of the file and compare it with the contract's `weightsSha256`; a mismatch or a missing file ends the annotations `failed` with `modelIntegrityFailed` and the weights are not loaded. | `getVisionAnnotations` | must | flows-design-conversation.md §7 |
| REQ-VIS-006 | A contract with device `cuda` on a host with no usable GPU must end the annotations `failed` with `deviceUnavailable`; the node never falls back to another device. | `getVisionAnnotations` | must | flows-design-conversation.md §4, §7 |
| REQ-VIS-007 | Any failure of the node (including its timeout, `timeout`, and unexpected errors, `processingError`) must end the annotations `failed` and the step `flagged`, and the OCR job must continue to its next node and reach the same final state it would have reached without the node. | `getVisionAnnotations` | must | flows-design-conversation.md §9 |
| REQ-VIS-008 | With the same input, contract version, device model and driver, two runs must give byte-identical canonical annotations (same `result_sha256`). The node sets the contract's seed and the deterministic algorithms of the framework before every run. | `getVisionAnnotations` | must | flows-design-conversation.md §7 |
| REQ-VIS-009 | Running the golden set on `cpu` and on `cuda` with otherwise equal contracts must give, for every page, the same set of classes, and for every region matched across devices an IoU of at least 0.95 and a confidence difference of at most 0.02 (`dependencies.md`, decision 11). | `getVisionAnnotations` | should | flows-design-conversation.md §7, §13 |

## Reading the annotations

| ID | Requirement | Operation(s) | Priority | Source |
|---|---|---|---|---|
| REQ-VIS-010 | The system must answer the annotations of an OCR job with their state, model, weights hash, device, node version and pages. A job whose flow has no `visionLayout` answers state `notRun` with no pages; a job that has not reached the node answers `pending`. | `getVisionAnnotations` | must | flows-design-conversation.md §9 |
| REQ-VIS-011 | Annotations are visible only to the owner of the OCR job. A job that does not exist, belongs to someone else, or a `jobId` that is not a UUID answers 404 `VIS-404-001`. | `getVisionAnnotations` | must | flows-design-conversation.md §6 |
| REQ-VIS-012 | A request without a readable token, or whose token has no `sub`, must answer 401 `VIS-401-001`. | `getVisionAnnotations` | must | flows-design-conversation.md §6 |
| REQ-VIS-013 | The system must never log, store or return crops or renders of pages; rendered images live only in memory or in the job's work folder and are deleted with the job. Logs carry the `jobId`, the state, the reason, the counts of regions per class and the hashes. | `getVisionAnnotations` | must | flows-design-conversation.md §10 |

## Dataset and training (local tools)

| ID | Requirement | Operation(s) | Priority | Source |
|---|---|---|---|---|
| REQ-VIS-014 | The export tool must render the pages of local PDFs at a given `rasterDpi` with the same renderer as the node (REQ-VIS-001), so training and inference see the same pixels, and write a dataset manifest with the SHA-256 of every image and label file. | `getVisionAnnotations` | must | flows-design-conversation.md §7, §10 |
| REQ-VIS-015 | The split tool must assign all pages of the same file number to the same split; a dataset where one file number appears in two splits must be refused. | `getVisionAnnotations` | must | flows-design-conversation.md §10 |
| REQ-VIS-016 | The evaluation tool must report, per class, precision, recall, mAP at IoU 0.5 and mAP at IoU 0.5 to 0.95 on the test split, with the hashes of the dataset manifest and the weights, and must mark the weights `acceptable` only when every class meets the thresholds set by the owner (`dependencies.md`, decision 9). | `getVisionAnnotations` | must | flows-design-conversation.md §10, §12 |
| REQ-VIS-017 | Labeling, training and evaluation must run with no outbound network access; the tools must not download weights, datasets or packages at run time. | `getVisionAnnotations` | must | flows-design-conversation.md §4, §5, §10 |
