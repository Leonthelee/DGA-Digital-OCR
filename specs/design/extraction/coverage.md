# Coverage of the inputs: extraction

Every section of the input is accounted for here, so nothing it says is silently lost.

| Item | Source | Kind | Disposition | Where | Reason |
|---|---|---|---|---|---|
| Vision model and editable node contracts | flows-design-conversation.md §1 | other | elsewhere | `flows` | |
| Detection targets of the vision model | flows-design-conversation.md §2 | requirement | elsewhere | `vision` | |
| AGPL license of Ultralytics | flows-design-conversation.md §3 | other | elsewhere | `vision` | |
| Local NVIDIA GPU, everything local | flows-design-conversation.md §4 | other | covered | `REQ-EXT-018` | |
| Local Mistral as a node that proposes and never changes the PDF | flows-design-conversation.md §5 | rule | covered | `REQ-EXT-005` | |
| Node contracts, flows, four eyes | flows-design-conversation.md §6 | rule | elsewhere | `flows` | |
| Determinism and pinned models | flows-design-conversation.md §7 | requirement | covered | `REQ-EXT-004` | |
| OCR stages as nodes | flows-design-conversation.md §8 | requirement | elsewhere | `flows` | |
| Vision node; transcription of old handwriting needs HTR | flows-design-conversation.md §9 | requirement | covered | `REQ-EXT-001` | |
| Dataset, labeling and evaluation | flows-design-conversation.md §10 | requirement | covered | `REQ-EXT-019` | |
| Follow-ups: HTR and Mistral nodes | flows-design-conversation.md §11 | other | covered | `README.md` | |
| Answers of the closing interview (vision) | flows-design-conversation.md §12 | rule | elsewhere | `vision` | |
| Answers of the second round (vision) | flows-design-conversation.md §13 | rule | elsewhere | `vision` | |
| Answers of the third round (flows, vision) | flows-design-conversation.md §14 | rule | elsewhere | `flows` | |
| HTR text only in the JSON, validated by a person | flows-design-conversation.md §15 | rule | covered | `REQ-EXT-002` | |
| JSON in MongoDB, PDF in the repository, linked by hash | flows-design-conversation.md §15 | datasource | covered | `REQ-EXT-009` | |
| Local Mistral with temperature 0 and pinned prompt | flows-design-conversation.md §15 | requirement | covered | `REQ-EXT-005` | |
| Open: HTR model, validation place, n8n license, which MongoDB | flows-design-conversation.md §15 | other | covered | `dependencies.md` | |
| Answers: Kraken, Ollama with Mistral Small, own validation screen, new MongoDB, CER thresholds, 5,000 lines, router 30%, `mode` field | flows-design-conversation.md §16 | rule | covered | `REQ-EXT-019` | |
| Starting values of `htr` and `aiAnalysis` | flows-design-conversation.md §17 | rule | elsewhere | `flows` | |
| Answers on the implementation questions: Kraken 7.2, evidence normalization, `llm` stub service, GPU override, Ollama digest, test weights, fields added by a person | flows-design-conversation.md §18 | rule | covered | `REQ-EXT-006` | |
