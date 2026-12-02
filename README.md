# DGA Digital OCR

Service that adds a searchable Spanish text layer (OCR) to scanned PDFs **without changing their images**, after checking the capture specifications of the DGA digitization procedure (resolution, color mode, orientation), and hands back a PDF/A for human quality control and the advanced electronic signature (FEA) of the Ministro de Fe.

**Status: design draft.** There is no code yet. The service will be built with SDD: the design spec rules, the code is derived from it.

## Contents

| Path | What it is |
|---|---|
| `specs/design/ocr/` | Design spec: purpose, requirements `REQ-OCR-*`, model, security, errors, data sources, local stack, open questions and the HTTP contract (`openapi.yaml`) |
| `specs/design/_shared/canonico.yaml` | Shared canonical types of the DGA API, referenced by the contract |
| `specs/inputs/` | Inputs of the design: the DGA digitization procedure and the record of the design conversation |

Start with `specs/design/ocr/README.md`. Open questions are in `specs/design/ocr/dependencies.md`.
