# Coverage of the inputs: <domain>

Required only when the README lists Sources. Every input file is accounted for here, so nothing it says is silently lost.
`check_design.py` verifies this file against the inputs.

- **Markdown inputs:** every section (a heading with content) must be cited in the Source column, as `file §number` or the
  exact heading title. A range of sibling sections can be cited once: `file §11.1–11.7`.
- **OpenAPI/Swagger inputs:** no rows needed. They are compared with `openapi.yaml` automatically: operations, `operationId`s,
  parameters, response codes, schema shapes and scopes must all still be there.
- **Other inputs** (PDF, text, data): cite each at least once.

| Column | Meaning |
|---|---|
| Item | What the input says, in a few words |
| Source | `file §section` |
| Kind | `requirement`, `rule`, `entity`, `field`, `scope`, `error`, `datasource`, `operation` or `other` |
| Disposition | `covered`, `elsewhere`, `excluded` or `open` |
| Where | For `covered`: the `REQ-` id or the design file (in backticks) where it now lives. For `elsewhere`: the domain it belongs to, in backticks (an input that describes several domains is cited by each one) |
| Reason | For `excluded`: the owner's decision, citing `interview`. For `open`: the question. Not allowed to stay `open` once approved |

| Item | Source | Kind | Disposition | Where | Reason |
|---|---|---|---|---|---|
| <what the input says> | <input file §section> | rule | covered | `REQ-XXX-001` | |
