# Design changelog

Every change of an approved design, with its reason.

## Change 1 - 2026-12-03

Reason: the shared error handler of the service template answers an unexpected failure with `{PREFIX}-500-001`, not `-500-000`. The catalog is aligned with the code that every domain of the template shares; the meaning is unchanged.

Changed: `specs/design/ocr/errors.md` (`OCR-500-000` renamed `OCR-500-001` before any release).

Closed: 2026-12-03

## Change 2 - 2026-12-03

Reason: the approved contract (`openapi.yaml`) references the shared DGA parameter `IdempotencyKey` of `_shared/canonico.yaml`, which is required and a UUID: the canon makes it mandatory on every `POST` that creates something. REQ-OCR-009 and REQ-OCR-010 read as if the header were optional. The requirements now say what the approved contract already said; the contract is unchanged.

Changed: `specs/design/ocr/requirements.md` (REQ-OCR-009, REQ-OCR-010), `specs/design/ocr/errors.md` (OCR-422-001).

Closed: 2026-12-03
