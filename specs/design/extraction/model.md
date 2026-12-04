# Domain model: extraction

## Entities

### Extraction (one per OCR job that ends `completed`)
| Attribute | Type | Notes |
|---|---|---|
| `job_id` | UUID | The OCR job; exposed as `jobId`. Unique. |
| `owner` | text | `sub` of the OCR job owner. Never exposed. |
| `schema_version` | text | `1.0`; raised when the shape changes. |
| `state` | `ExtractionState` | See below. |
| `mode` | `normalized` or `oldHandwriting` | From the run manifest (`flows`). |
| `flow_id`, `flow_version` | | From the run manifest. |
| `input_sha256`, `output_sha256` | 64 lowercase hex | Of the scanned PDF and of the PDF/A; the PDF/A is found in the repository by `output_sha256`. |
| `pages` | list of `PageText` | Every page, in order. |
| `htr` | `NodeResult`, nullable | Null when the branch had no `htr` node. |
| `analysis` | `NodeResult`, nullable | Null when the branch had no `aiAnalysis` node. |
| `proposals` | list of `Proposal` | Empty when `analysis` is null or failed. |
| `validation` | `Validation`, nullable | Set when a person decides. |
| `content_sha256` | 64 lowercase hex | SHA-256 of the canonical JSON of the machine output (`pages`, `proposals`, `htr`, `analysis`); never changes. |
| `created_at` | UTC timestamp | |

### PageText
| Attribute | Type | Notes |
|---|---|---|
| `page` | integer from 1 | |
| `ocr_text` | text | Text of the OCR layer of the PDF/A for this page, as extracted with pypdfium2. Empty when the page has no recognizable text. |
| `lines` | list of `HtrLine` | Empty in `normalized` mode or when `htr` failed. |
| `flags` | list of review flags | Copied from the vision annotations (`vision`), for the person who validates. |

### HtrLine
`index` (integer from 0, order on the page, top to bottom then left to right), `box` (`[left, top, right, bottom]` page fractions, 4 decimals), `text`, `confidence` (0 to 1, 3 decimals), `low_confidence` (true when below the contract's `minLineConfidence`), `region_class` (`handwriting` or `oldHandwriting`, or null when the whole page was read).

### NodeResult
`state` (`completed` or `failed`), `reason` (nullable: `modelIntegrityFailed`, `deviceUnavailable`, `timeout`, `invalidOutput`, `processingError`), `node_id`, `node_version`, `node_content_sha256`, `model_name`, `weights_sha256`, `result_sha256` (nullable).

### Proposal
| Attribute | Type | Notes |
|---|---|---|
| `field` | `ProposalField` | |
| `value` | text, 1 to 500 characters | Dates as `YYYY-MM-DD` when the full date is known, `YYYY-MM` or `YYYY` otherwise. |
| `evidence` | list of `Evidence`, at least one | |

### Evidence
`page` (integer from 1), `source` (`ocr` or `htr`), `quote` (1 to 200 characters, found word for word in that page's text of that source).

### Validation
| Attribute | Type | Notes |
|---|---|---|
| `decision` | `validated` or `rejected` | |
| `validated_by` | text | `sub` of the person; never the `owner`. |
| `validated_at` | UTC timestamp | |
| `comment` | text, 1 to 500 characters | Required when `rejected`. |
| `proposal_corrections` | list of `field` and `value` (or null to drop the proposal) | Applied on top of the machine proposals. A field with no machine proposal is added as given by the person, with no evidence (`dependencies.md`, decision 18). |
| `line_corrections` | list of `page`, `index`, `text` | Corrected HTR lines. |
| `validated_sha256` | 64 lowercase hex | SHA-256 of the canonical JSON of the record after corrections. |

## Enumerations
- **`ExtractionState`**: `pendingValidation` (created when the job ends `completed`), `validated`, `rejected`.
- **`ProposalField`**: `documentDate`, `fileNumber`, `parties`, `documentType`, `region`, `summary`.

## State transitions
```
pendingValidation ──► validated
                  └─► rejected
```
Both are final. A rejected extraction is not corrected again here; the document is sent again as a new OCR job.

## Rules
1. The record is created only for jobs that end `completed`; `rejected` and `failed` jobs have no extraction.
2. A proposal whose evidence quotation is not found word for word in the cited page and source is dropped before the record is stored; the number of dropped proposals is logged.
3. The machine output and `content_sha256` never change; corrections live in `validation`.
4. `parties` holds the names as written in the document; a person may appear more than once.
