# Coverage of the inputs: ocr

Every section of the input is accounted for here, so nothing it says is silently lost. `P` below is `procedimiento-digitalizacion-documental.pdf`; the Source column writes it in full.

| Item | Source | Kind | Disposition | Where | Reason |
|---|---|---|---|---|---|
| Digitize paper documents received by the DGA so the copies are faithful (authenticity, integrity, availability, conservation) | procedimiento-digitalizacion-documental.pdf §1 | other | covered | `README.md` | |
| Objective: requirements and steps of the digitization | procedimiento-digitalizacion-documental.pdf §2 | other | covered | `README.md` | |
| Scope: all Oficinas de Partes, from SSD registration to physical referral | procedimiento-digitalizacion-documental.pdf §3 | other | covered | `README.md` | |
| Legal frame (Ley 18.845, DFL 4/1991, Ley 19.880, DS 77/2004, DS 83/2005, Ley 20.285, Circular 51/2009, Instructivo 1/2019, Ley 21.180, DFL 1/2021, DS 23/2021, MOP security policy) | procedimiento-digitalizacion-documental.pdf §4 | other | covered | `security.md` | |
| Inconsistent reference: DFL 1 of 2021 in the body, of 2020 in footnote 1 | procedimiento-digitalizacion-documental.pdf §1 | other | covered | `dependencies.md` | |
| Glossary (accessibility, authenticity, classification, CCD, conservation, description, document, hybrid file, integrity, series, TRD, document type) | procedimiento-digitalizacion-documental.pdf §5 | other | covered | `README.md` | |
| Principles of integrity, fidelity, indelibility and legibility of the digital copy | procedimiento-digitalizacion-documental.pdf §6.1 | rule | covered | `REQ-OCR-016` | |
| Authenticity backed by digital signatures that certify the faithful copy | procedimiento-digitalizacion-documental.pdf §6.1 | rule | covered | `REQ-OCR-005` | |
| Roles, training and Ministro de Fe qualification | procedimiento-digitalizacion-documental.pdf §6.2.1 | other | excluded | | interview 2026-12-03: out of scope (`dependencies.md` decision 16) |
| High-productivity duplex scanner, computers, FEA | procedimiento-digitalizacion-documental.pdf §6.2.2 | other | excluded | | interview 2026-12-03: out of scope (`dependencies.md` decision 16) |
| OCR software and PDF editing software | procedimiento-digitalizacion-documental.pdf §6.2.2 | requirement | covered | `REQ-OCR-015` | |
| Institutional repository with the CCD structure | procedimiento-digitalizacion-documental.pdf §6.2.2 | datasource | elsewhere | `documents` | |
| DIRH and DTI document security, use, storage, access and distribution policies | procedimiento-digitalizacion-documental.pdf §6.2.3 | rule | covered | `security.md` | |
| Approved CCD and TRD for naming and normalization | procedimiento-digitalizacion-documental.pdf §6.2.3 | rule | covered | `data-sources.md` | |
| Oficinas de Partes digitize daily; DIRH and DTI keep the procedure working | procedimiento-digitalizacion-documental.pdf §6.3 | other | excluded | | interview 2026-12-03: out of scope (`dependencies.md` decision 16) |
| Four stages, starting after SSD registration | procedimiento-digitalizacion-documental.pdf §7 | other | covered | `README.md` | |
| Preparation: remove clips, repair tears with invisible tape | procedimiento-digitalizacion-documental.pdf §7.1 | other | excluded | | interview 2026-12-03: out of scope (`dependencies.md` decision 16) |
| Capture: choose the scanner and capture with the provided software | procedimiento-digitalizacion-documental.pdf §7.2 | other | excluded | | interview 2026-12-03: out of scope (`dependencies.md` decision 16) |
| Capture: save in PDF/A | procedimiento-digitalizacion-documental.pdf §7.2 | requirement | covered | `REQ-OCR-018` | |
| Quality control by a person other than the one who captured | procedimiento-digitalizacion-documental.pdf §7.3 | rule | covered | `model.md` | |
| Quality control: small text clear, no specks, nothing missing at the edges, same size, correct orientation, not too light or dark | procedimiento-digitalizacion-documental.pdf §7.3 | rule | excluded | | interview 2026-12-03: only orientation is measured here (REQ-OCR-013); the rest is the human quality control (`dependencies.md` decisions 16 and 17) |
| Quality control: PDF/A format | procedimiento-digitalizacion-documental.pdf §7.3 | requirement | covered | `REQ-OCR-018` | |
| Quality control: 300 dpi or more | procedimiento-digitalizacion-documental.pdf §7.3 | requirement | covered | `REQ-OCR-011` | |
| A copy that fails is captured again | procedimiento-digitalizacion-documental.pdf §7.3 | rule | covered | `REQ-OCR-021` | |
| FEA of the Ministro de Fe turns the copy into a faithful copy | procedimiento-digitalizacion-documental.pdf §7.3 | rule | covered | `model.md` | |
| Storage: upload to the CCD folder of the series and the file | procedimiento-digitalizacion-documental.pdf §7.4 | operation | elsewhere | `documents` | |
| Storage: record the metadata the repository asks | procedimiento-digitalizacion-documental.pdf §7.4 | field | covered | `REQ-OCR-020` | |
| Step 1: communication and annexes as a single record, faithful representation | procedimiento-digitalizacion-documental.pdf §8 | rule | covered | `REQ-OCR-001` | |
| Specification: 300 dpi for text, 600 dpi for fine details | procedimiento-digitalizacion-documental.pdf §8 | requirement | covered | `REQ-OCR-011` | |
| Specification: file format PDF/A | procedimiento-digitalizacion-documental.pdf §8 | requirement | covered | `REQ-OCR-018` | |
| Specification: 8-bit gray for text, 24-bit RGB for color | procedimiento-digitalizacion-documental.pdf §8 | requirement | covered | `REQ-OCR-012` | |
| Specification: vertical orientation | procedimiento-digitalizacion-documental.pdf §8 | requirement | covered | `REQ-OCR-013` | |
| Specification: keep the original sheet size | procedimiento-digitalizacion-documental.pdf §8 | requirement | excluded | | interview 2026-12-03: checked by the human quality control (`dependencies.md` decision 17) |
| Specification: lossless compression, only above 20% visual content | procedimiento-digitalizacion-documental.pdf §8 | requirement | excluded | | interview 2026-12-03: compression is a task of the capture software (`dependencies.md` decision 18) |
| Specification: OCR for search, including blocks and tables, independent of indexing | procedimiento-digitalizacion-documental.pdf §8 | requirement | covered | `REQ-OCR-015` | |
| Specification: integrity, no cuts, specks, shadows or omissions | procedimiento-digitalizacion-documental.pdf §8 | requirement | covered | `REQ-OCR-016` | |
| Specification: image optimization (black borders, brightness, contrast, dirty backgrounds) | procedimiento-digitalizacion-documental.pdf §8 | requirement | excluded | | interview 2026-12-02: the box never changes images; integrity and fidelity (§6.1) win (`dependencies.md` decision 8) |
| Step 2: quality control, back to capture when it fails | procedimiento-digitalizacion-documental.pdf §8 | rule | covered | `REQ-OCR-021` | |
| Step 3: FEA at the lower left corner certifying the faithful copy | procedimiento-digitalizacion-documental.pdf §8 | rule | covered | `REQ-OCR-005` | |
| Step 4: upload with annexes to the repository, indexed by the CCD | procedimiento-digitalizacion-documental.pdf §8 | operation | elsewhere | `documents` | |
| Step 5: physical referral of originals and digital copies | procedimiento-digitalizacion-documental.pdf §8 | other | excluded | | interview 2026-12-03: out of scope (`dependencies.md` decision 16) |
| Purpose: intermediate box that adds OCR before Alfresco; scans come from the Microsystem platform | ocr-design-conversation.md §1 | other | covered | `README.md` | |
| Flow: capture, box, quality control, FEA, upload; the box never signs or uploads | ocr-design-conversation.md §2 | rule | covered | `REQ-OCR-005` | |
| Asynchronous jobs with 202 and polling | ocr-design-conversation.md §3 | operation | covered | `REQ-OCR-001` | |
| Checks before OCR, rejection with reasons, pages without image | ocr-design-conversation.md §4 | requirement | covered | `REQ-OCR-014` | |
| OCRmyPDF and Tesseract in Spanish, PDF/A, skip pages with text, no image cleaning | ocr-design-conversation.md §5 | requirement | covered | `REQ-OCR-016` | |
| Input and output SHA-256 as metadata, result served with its hash | ocr-design-conversation.md §6 | requirement | covered | `REQ-OCR-020` | |
| ClamAV on input and output, no outbound network, limits, deletion, no names in logs | ocr-design-conversation.md §7 | rule | covered | `security.md` | |
| Owner-only access, idempotent creation, 401 without `sub` | ocr-design-conversation.md §8 | rule | covered | `REQ-OCR-022` | |
| Bounded running jobs, timeout, metrics | ocr-design-conversation.md §9 | requirement | covered | `REQ-OCR-025` | |
| Owner works under ISO/IEC 27001 | ocr-design-conversation.md §10 | other | covered | `security.md` | |
| Answers 2026-12-02: no image change, reject 1-bit, Postgres registry, own service | ocr-design-conversation.md §11 | rule | covered | `dependencies.md` | |
| Answers 2026-12-03: limits, PDF/A-2b and veraPDF, largest image only, retention, scope, sheet size, compression, fineDetail, follow-ups, approval | ocr-design-conversation.md §12 | rule | covered | `dependencies.md` | |
