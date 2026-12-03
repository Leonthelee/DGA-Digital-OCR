# Data sources: vision

| Source | Technology | What it holds / what we do | Notes |
|---|---|---|---|
| Annotations | Postgres | Tables `vision_annotations` (one per OCR job whose flow has `visionLayout`) and `vision_regions` (one per region, with page, class, box and confidence). Read and write. | Same database as `ocr` and `flows`. Kept as long as the OCR job row. No images. |

**Model store (not a data source).** A read-only volume at `APP_MODEL_DIR` with weight files named `<sha256>.pt`. People copy approved weights there; the service only reads them.

**Labeled dataset (not a data source of the service).** Page images, labels and the dataset manifest live on the owner's machine under a folder given to the training tools, never in the repository or in an image (`security.md`).
