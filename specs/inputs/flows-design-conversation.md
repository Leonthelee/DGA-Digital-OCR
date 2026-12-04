# Flow with node contracts and vision node: decisions from the design conversation

Record of what the owner and the agent agreed on 2026-12-03 for the `flows` and `vision` design drafts. Items marked **proposal** were suggested by the agent in the plan the owner approved on 2026-12-03; they can still change in review. Anything not listed here is an open question in `specs/design/flows/dependencies.md` or `specs/design/vision/dependencies.md`.

## 1. Purpose
The owner wants a vision model (Ultralytics YOLO) "to see very old documents and verify them", and for that reason a flow in which the contract of each segment or node can be modified inside the same flow, so that what each node does is almost deterministic.

## 2. What the vision model must detect
Answer of the owner, 2026-12-03 (all options chosen, plus one of their own):
- Old freehand writing, such as documents from 1925, since the DGA exists.
- Stamps, seals and signatures.
- Handwritten versus typewritten text.
- Damage or deterioration (stains, tears, faded ink, illegible pages).
- Structure: tables and plans.

## 3. License of the vision model
Ultralytics YOLO is AGPL-3.0. Answer of the owner, 2026-12-03: a follow-up before production, recorded with Ghostscript; it is used locally, and before production the owner decides between a commercial license and an Apache-licensed alternative.

## 4. Hardware
Answer of the owner, 2026-12-03: the local machine has an NVIDIA GPU with 16 GB of VRAM or more. Everything is built and run locally.

## 5. Text model and agents
- A local Mistral model was recommended to the owner for text analysis. Agreed: it is a later node that reads the OCR text and proposes, never changes the PDF; it is not part of this design. Mistral OCR (a cloud API) is not used, because documents would leave the machine. **Proposal.**
- An agent in "YOLO mode" (approving every action without asking) is not used: it conflicts with change control under ISO/IEC 27001 and with the owner's STOP & VERIFY rule. **Proposal.**

## 6. Node contracts and flows
- Each node has a versioned contract: identifier, semantic version, input and output, parameters with bounds, model (name, SHA-256 of the weights, license), determinism settings (seed, device, deterministic flag, rasterization dpi, image size), timeout and failure policy. **Proposal.**
- A flow is an ordered list of nodes, each referenced as node and version. It starts linear. **Proposal.**
- Editing inside the flow: a new version of a node or of a flow is proposed as a draft, validated against its schema and bounds, and approved by a second person (four eyes) before it becomes active. Nothing is changed while running: each job pins the flow version when it is created, and an audit log records who changed what. **Proposal.**

## 7. Almost deterministic
Weights pinned by hash, fixed seed and deterministic flags, rasterization at a fixed dpi without Ghostscript, thresholds fixed in the contract, one manifest per run (input hash, flow and node versions, output hash) and a golden regression set: the same input with the same versions gives the same output within a declared tolerance. **Proposal.**

## 8. OCR as nodes
The fixed stages of the OCR job become nodes with contracts, reusing the existing ports. The `/ocr/v1` API does not change and its tests keep passing. The check that the images are unchanged (REQ-OCR-016) stays a mandatory node. **Proposal.**

## 9. The vision node
- It is advisory only: it never modifies the PDF. Its output is a list of regions per page (class, box, confidence) and pages flagged for human review. **Proposal.**
- Initial classes: old handwriting, typewritten text, stamp, seal, signature, table, plan, damage. **Proposal.**
- Rules in the contract: handwriting marks the page as "OCR not reliable, review"; a table or plan at 300 dpi suggests `fineDetail`. **Proposal.**
- YOLO locates old writing, it does not read it. Transcribing 1925 handwriting needs a handwritten text recognition (HTR) model: a follow-up. **Proposal.**

## 10. Dataset and training
There is no pretrained model for DGA files. Real pages are labeled locally with Label Studio, with no outbound network. Training tools split train, validation and test by file (expediente), not by page, and evaluate mAP per class. The owner sets the acceptance thresholds. The approved weights are pinned by hash in the node contract. The GPU image uses the NVIDIA Container Toolkit and a `gpu` profile in compose. **Proposal.**

## 11. Follow-ups
AGPL license of Ultralytics, an HTR node for old writing, a local Mistral node for text analysis, and the retention of the labeled dataset, which holds official documents. **Proposal.**

## 12. Answers of the owner, 2026-12-03 (closing interview)
- Old handwriting is its own class from the start, apart from modern handwriting.
- Acceptance thresholds: mAP at IoU 0.5 of at least 0.80 for signatures, stamps, seals, tables and plans; recall of at least 0.90 for handwriting and damage.
- The first labeling covers about 1,500 pages from at least 100 files spread over the decades, with at least 200 examples of each class.
- The bootstrap flow created by the migration is approved by the review of its pull request, by a person other than its author.

## 13. Answers of the owner, 2026-12-03 (second round)
- Typewritten text must reach recall of at least 0.90, like the other text classes.
- Tolerance between CPU and GPU on the golden set: IoU of at least 0.95 and confidence difference of at most 0.02, with the same classes per page.
- Test weights for CI and the local stack: a tiny model trained deterministically on synthetic pages by a script; only the script and the SHA-256 are committed.
- The labeled dataset is kept on an encrypted disk of the owner's machine; only its manifest of hashes is committed.

## 14. Answers of the owner, 2026-12-03 (third round)
- An approved node contract version can be retired (state `retired`), so no new flow uses it.
- A draft cannot be deleted by its author; it is only rejected by another person.
- The vision node starts with `rasterDpi` 150, `imageSize` 1280, confidence 0.25 and IoU 0.5, revised after the first evaluation.
- The dataset is split 70 / 15 / 15 into training, validation and test.

## 15. Two modes, n8n and the document JSON (owner, 2026-12-03)
The owner asked for the same flow with two distinct modes: one for old handwritten documents and one for normalized PDFs, each with analysis by an AI agent, and an intermediate box that takes them to a repository with OCR injected, transformed to JSON, perhaps uploaded to MongoDB. The owner wanted to use n8n for the flow. Answers and the redesign the owner accepted ("Sí, aplicarlo"):
- The vision model decides the mode; the system that sends the document can force it. The decision is recorded in the run manifest.
- n8n is an external orchestrator: it fetches the PDFs, creates jobs through the API, routes to human validation and takes the results to their destinations. Versioned contracts, four eyes and audit stay in the service; n8n workflow files are versioned in git and reviewed.
- Text read from handwriting by an HTR model goes only to the JSON, marked for validation by a person; it is never injected into the PDF.
- The JSON (text per page with its origin, annotations, AI proposals, hashes, validation state) is kept in MongoDB; the PDF/A with OCR goes to the document repository (Alfresco through `documents`), referenced from the JSON by hash.
- The flow: `pdfInspect`, `visionLayout`, `modeRouter`, then per mode `captureCheck`, `ocr`, `htr` (old handwriting only) and `aiAnalysis`, then the mandatory `imageFingerprint`, `pdfaValidate` and `antivirusScan`. Each mode has its own node contract versions.
- The AI agent is a local Mistral model with temperature 0 and its prompt pinned by hash; it proposes metadata and never writes the PDF.
- Open: the HTR model (candidates Kraken, Apache-2.0, and TrOCR, MIT), where the person validates the JSON, the license of n8n (Sustainable Use License), and whether MongoDB is a new database of this service or the one of `documents`.

## 16. Answers of the owner, 2026-12-03 (two modes, closing round)
- HTR model: Kraken.
- Language model: Ollama serving a quantized Mistral Small, taking turns on the GPU with the vision and HTR models.
- The person validates the JSON in a new screen of its own, signing in with their own identity.
- The JSON is kept in a new MongoDB database of this service.
- HTR acceptance: character error rate of at most 15% for modern handwriting and 25% for old handwriting on the test split.
- About 5,000 handwritten lines labeled with their text, taken from the 1,500 pages of the vision dataset (about 3,000 old and 2,000 modern), split by file like the vision dataset.
- The router sends a document to the old handwriting mode when at least 30% of its pages have old handwriting.
- The optional `mode` field is added to the approved OCR contract when the new designs are approved.

## 17. Answer of the owner, 2026-12-03 (last open question)
- The first HTR and AI analysis contracts use `rasterDpi` 300, `minLineConfidence` 0.5 and `maxOutputTokens` 1024, revised after the first evaluation.

## 18. Answers of the owner, 2026-12-03 (open questions of the implementation specs)
- Kraken 7.2 was verified to resolve on Python 3.13; it is pinned `>=7.2,<8` and used through its current recognition API.
- The evidence quotation is compared after normalizing Unicode and whitespace, keeping case and accents; a proposal without valid evidence is dropped alone.
- The language model stub runs as a compose service `llm`.
- The real models run with an override file `docker-compose.gpu.yml`.
- The Ollama model is created from the pinned file and its digest is checked by the node.
- Test weights are checked by SHA-256; if CI cannot reproduce them, the synthetic file is committed.
- A person who validates may add a field the machine did not propose; it is recorded as given by the person.
