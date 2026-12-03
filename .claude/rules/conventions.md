# Conventions

## Language: everything in English
1. **English everywhere:** identifiers, comments, docstrings, specs (design and implementation), rules, skills, READMEs inside folders, commits, PR text, log event names, error `title`/`detail`, OpenAPI descriptions. **Exception:** the presentation documents at the root (`README.md`, `CHANGELOG.md`, `SECURITY.md`, `AUTHORS.md`) are in Spanish, the language of the DGA readers, following the owner's presentation standard (user-facing text, `coding.md#13`).
2. **Exceptions:** legacy source data values, proper nouns (institutions, untranslatable legal terms), quoted source material in `specs/design/`.
3. No Spanish identifiers. Legacy Spanish names only inside the repository mapper (`patterns.md`).

## Naming
| Element | Convention |
|---|---|
| Files, folders, modules, functions, variables | `snake_case` (`rate_limit.py`, `get_station`) |
| Classes | `PascalCase` |
| Constants | `UPPER_SNAKE_CASE` (`MAX_PAGE_SIZE`) |
| Services (use cases) | verb + object, one `execute` method (`GetStationDetail`) |
| Ports | role played (`StationRepository`) |
| Port implementations | source prefix + port name (`DgaStationRepository`) |
| Routes | plural English nouns, prefix `/<domain>/v1` (`/hello/v1/greetings/{name}`) |
| `operationId` | verb + object `camelCase` (`getGreeting`) |
| Error codes | `{DOMAIN}-{HTTP}-{sequence}` (`HEL-404-001`) |
| Environment variables | `APP_<AREA>_<NAME>` (`APP_MONGO_URL`) |

## Databases (schemas we own): `snake_case` everywhere
4. **Tables/collections:** plural (`water_rights`). **Columns/fields** (`created_at`, `basin_code`). Never `camelCase`, mixed case, quoted identifiers.
5. **Keys:** primary `id`; foreign `<singular>_id` (`station_id`). Business keys explicit (`code`, `case_number`), unique constraint.
6. **Timestamps:** `created_at` / `updated_at`, UTC, `timestamptz` (Postgres), BSON `Date` (Mongo). **Booleans:** `is_` / `has_` prefix (`is_active`).
7. **Enumerations:** lowercase `snake_case` strings, no magic numbers.
8. **Constraint/index names:** `pk_<table>`, `fk_<table>_<column>`, `uq_<table>_<columns>`, `ck_<table>_<rule>`, `ix_<table>_<columns>`. Alembic naming convention set once in SQLAlchemy metadata.
9. No abbreviations except widely understood (`id`, `url`, `rut` as legal term).
10. **Legacy sources** (SQL Server, Mongo): never rename schema; translate only in repository mapper.

## API JSON
11. Code attributes `snake_case`. JSON names follow **the contract** (`specs/design/<domain>/openapi.yaml`); DGA contracts use `camelCase` (`partyId`, `caseNumber`), so default `camelCase` via Pydantic `alias_generator=to_camel`, `populate_by_name=True` in `adapters/<domain>/http/schemas.py`.
12. **UTC times** (`coding.md`), ISO 8601 with `Z` (`2026-11-02T13:00:00Z`). Paths/queries: `api-design.md` (plural English nouns, no hyphens, general to particular). Exposed identifiers: business keys, never database ids.

## Comments, docs and commits
13. Comments explain **why**, never what. Public ports/services: one-line docstring.
14. Conventional Commits in English (`git.md`).
15. `.claude/rules/` is the single source: add missing rules here, same PR as the code.
