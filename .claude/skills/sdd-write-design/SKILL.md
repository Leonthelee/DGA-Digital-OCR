---
name: sdd-write-design
description: Writes the complete segmented design spec of a domain (specs/design/<domain>/) from input files (existing specs, OpenAPI/Swagger contracts, analysis documents, data dictionaries) AND by interviewing the owner, then verifies that nothing the inputs say was lost. Works with or without inputs, and resumes a draft. Usage /sdd-write-design <domain> [input paths...].
---

# Write a complete design spec from inputs and an interview

The design spec is written **by people**. You turn their material into the required format and **draw out what the material does not say** by interviewing them. When inputs are given, **the inputs are the authority**: the spec is written from them, preserving their names, values and wording, and you must be able to show that nothing they say was lost. You never invent requirements: whatever neither the inputs nor the owner have decided becomes an open question.

## Arguments and modes
`/sdd-write-design <domain> [input paths...]`: `<domain>` is one lowercase word, no hyphens (it becomes `/<domain>/v1`); inputs are files, folders or globs (specs `.md`/`.txt`/`.pdf`, OpenAPI/Swagger `.yaml`/`.json`, analysis documents, data dictionaries). Inputs are **read-only**.

| Situation | What you do |
|---|---|
| Inputs given | Inventory them, write from them, interview, then verify coverage (all steps) |
| No inputs | Interview from scratch with the question bank (skip steps 2 to 6 and the input checks of step 9) |
| `specs/design/<domain>/` exists | **Resume:** read the draft, its open questions and its coverage ledger, and continue from there; never start over |

## Procedure
1. **Start from the template** (or the existing draft): `specs/design/<domain>/` from `specs/design/_template/`.
2. **Inventory every input without flooding your context.** Delegate each input over ~20 KB, and any large set, to sub-agents (one per input or per group of sections). Ask for: every section heading (number and title), every atomic item (rule, requirement, entity and field, enumeration, scope, error code, data source, operation, constant, example), each with its `file §section`, how sure it is, and any contradictions. Read short inputs yourself. Never paste an input wholesale into a spec.
3. **Map each piece to its file:**

| Found in the inputs | Goes to |
|---|---|
| Purpose, scope, glossary | `README.md` |
| Business rules, use cases, acceptance criteria | `requirements.md` (one verifiable `REQ-<PREFIX>-NNN` each) |
| Entities, fields, enumerations, validity, invariants | `model.md` |
| Scopes, roles, who sees what | `security.md` |
| Databases, collections, tables, integrations, legacy names | `data-sources.md` |
| Error codes and causes | `errors.md` |
| Other domains, pending decisions, contradictions | `dependencies.md` → Open questions |
| What is needed to run and test the app locally (stores, mocks, seed data, how a test gets a token) | `local-environment.md` (**always written**, even when no input mentions it: derive services from `data-sources.md`, then interview) |
| An OpenAPI/Swagger contract | `openapi.yaml`, normalized as in step 4 |

4. **Normalize an input contract without changing its meaning.** `servers` becomes the single entry `- url: /<domain>/v1`. Paths, methods, `operationId`s, parameters, schemas, response codes and scopes stay exactly as they are. A Swagger 2.0 input is converted to OpenAPI 3.1 keeping every operation, parameter, response and schema. Copy shared files it references once to `specs/design/_shared/` and rewrite the `$ref`s to `../_shared/<file>`. Add `summary` or `tags` only when derivable; error responses use `application/problem+json`. Run `uv run python scripts/check_rules.py`: a violation that would need renaming a public name is **not fixed**; it becomes a *Choose* question.
5. **Record provenance and keep the coverage ledger.** List every input under `## Sources` in `README.md`. Fill the **Source** column of each requirement (`file §section`; answers from the owner cite `interview`). Create `coverage.md` from the template: every section or item of every non-contract input gets a row (siblings may share a range, `file §2.1–2.7`) with a disposition: `covered` (name the `REQ-` id or design file where it went), `elsewhere` (the item belongs to another domain: name it; this is how an input that describes several domains is handled), `excluded` (only when the owner decided, citing `interview` in Reason) or `open` (the question). You never exclude something on your own judgment.
6. **Never resolve a conflict silently.** Two inputs that disagree become a *Choose* question with both versions and their sources.
7. **Plan the interview from what you found.** List *Confirm* (ambiguous or costly if wrong), *Choose* (contradictions, rule-versus-input conflicts), *Fill* (topics of the quality bar no input covers) and *Probe* (requirements with undefined edges) items, ordered by impact: public behavior, security and data first.
8. **Interview.** Read `.claude/skills/sdd-write-design/interview.md` and follow its principles: informed questions that cite the source, at most 4 per round, grouped by topic, a recommendation first when there are options, always a "not decided yet" option, in the owner's language. **Write the draft and update the ledger after every round** (an `open` row becomes `covered` or `excluded`). Do not ask what an input already answers clearly.
9. **Verify that nothing was lost. The inputs are the authority, so this is not optional.**
   - **a. The script:** `uv run python scripts/check_design.py <domain>`. It compares each input contract with `openapi.yaml` (operations, `operationId`s, parameters, response codes, schema shapes, scopes), requires every section of every markdown input to be cited in the ledger, every `covered` row to point at something that exists, every exclusion to cite `interview`, and no `open` rows once approved. Fix every report; never silence a check.
   - **b. The reverse audit:** for each input, launch an independent sub-agent with the input and the finished spec (all files and `openapi.yaml`) and ask: "List every statement, rule, field, value, constant, scope, error, constraint and example in the input that is NOT represented in the design spec, or that the spec contradicts. Ignore wording and ordering." Turn each finding into a fix, an owner question or a ledger row, and repeat until the audit returns nothing.
   - **c. The local stack:** `local-environment.md` must let someone run `docker compose up -d --wait` and test every operation: one service per data source (real image or mock), `Not emulated` with a reason for the rest, seed data, and how tests mint a token. Use the "Local environment" topic of `interview.md`.
10. **Close.** Read the spec back to the owner in a short summary and apply corrections. Leave `Status: draft`. Report: the files written, the ledger totals per source (covered, excluded, open), and the open questions. Only the owner sets `approved`, the gate for `build-api`.

## Quality bar
- Every item of every input has a disposition; nothing is dropped without the owner's decision.
- Every requirement can be checked by a test; no "fast", "user-friendly" or "robust" without a number.
- Every operation of the contract appears in a requirement, every secured one in `security.md`, and every error status the contract declares has a code in `errors.md`.
- Every error cause has its own code, and every requirement has its edge cases asked about (at least: empty, invalid, duplicate, forbidden).
- No placeholders (`<...>`, `TODO`, `TBD`, `XXX`) outside code spans. Files are in English (quoted source material excepted).
- Nothing without a source: if it came from neither an input nor the owner, delete it.
