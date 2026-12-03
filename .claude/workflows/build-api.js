export const meta = {
  name: 'build-api',
  description: 'Full SDD: design specs -> implementation specs -> code -> unit/integration/e2e tests -> verification against specs and the OpenAPI contract',
  whenToUse: 'Build or rebuild the whole API of the repo from specs/design/. Optional args: {domains: ["x"], maxFixRounds: 3, implementer: "describe the model/agent that implements, e.g. a smaller model"}',
  phases: [
    { title: 'Cleanup', detail: 'remove the hello demo domain (scripts/remove_demo.py)' },
    { title: 'Discover', detail: 'read the design specs and validate that they are complete' },
    { title: 'ImplSpecs', detail: 'generate and review implementation specs per domain' },
    { title: 'Scaffold', detail: 'shared pieces: datasources, security, errors, container' },
    { title: 'Implement', detail: 'code + unit/integration/e2e tests per domain, in dependency order' },
    { title: 'Integrate', detail: 'wire container.py and main.py' },
    { title: 'Compliance', detail: 'enforce the project rules: mechanical checks plus one audit per rule group; fix in a loop' },
    { title: 'Verify', detail: 'lint, types, layers, tests, contract, traceability, rules; fix in a loop' },
    { title: 'Review', detail: 'independent semantic review against the specs' },
  ],
}

// Convention: agents receive CLAUDE.md (hard rules for graphs, SDD, architecture, OpenAPI and testing).
// Here we only name the rule or skill that each phase needs.

const maxFixRounds = (args && args.maxFixRounds) || 3
const only = (args && args.domains) || null
// Who will implement the specs. The implementation spec layout is chosen to suit this implementer.
const implementer = (args && args.implementer) || 'unspecified: assume a smaller model and prefer small, literal tasks'

const DISCOVER = {
  type: 'object',
  properties: {
    domains: {
      type: 'array',
      items: {
        type: 'object',
        properties: {
          name: { type: 'string' },
          reqIds: { type: 'array', items: { type: 'string' } },
          operations: { type: 'array', items: { type: 'string' } },
          dataSources: { type: 'array', items: { type: 'string' } },
          dependsOn: { type: 'array', items: { type: 'string' } },
          blockingIssues: { type: 'array', items: { type: 'string' } },
        },
        required: ['name', 'reqIds', 'operations', 'dependsOn', 'blockingIssues'],
      },
    },
  },
  required: ['domains'],
}

const REVIEW = {
  type: 'object',
  properties: {
    ok: { type: 'boolean' },
    gaps: { type: 'array', items: { type: 'string' } },
  },
  required: ['ok', 'gaps'],
}

const IMPLEMENTED = {
  type: 'object',
  properties: {
    domain: { type: 'string' },
    implementedReqs: { type: 'array', items: { type: 'string' } },
    blockedReqs: { type: 'array', items: { type: 'string' } },
    notes: { type: 'string' },
  },
  required: ['domain', 'implementedReqs', 'blockedReqs'],
}

const VERIFY = {
  type: 'object',
  properties: {
    passed: { type: 'boolean' },
    failures: {
      type: 'array',
      items: {
        type: 'object',
        properties: {
          domain: { type: 'string' },
          check: { type: 'string' },
          evidence: { type: 'string' },
        },
        required: ['domain', 'check', 'evidence'],
      },
    },
  },
  required: ['passed', 'failures'],
}

const VERDICT = {
  type: 'object',
  properties: {
    compliant: { type: 'boolean' },
    findings: { type: 'array', items: { type: 'string' } },
  },
  required: ['compliant', 'findings'],
}

// ---------------------------------------------------------------- 0. Cleanup
// The "hello" domain is only a reference: it is removed before reading the real specs.
phase('Cleanup')
await agent(
  `Run "uv run python scripts/remove_demo.py" from the repo root and report its output.
The script only acts if specs/design/hello/README.md carries the DEMO marker; if it says there is nothing to do, that is fine.
Then run "codegraph sync". Do not edit anything else.`,
  { phase: 'Cleanup', label: 'remove-demo', effort: 'low' },
)

// ---------------------------------------------------------------- 1. Discover
phase('Discover')
const discovered = await agent(
  `First run "uv run python scripts/check_design.py --require-approved" from the repo root. Every line it reports is a BLOCKING
issue of that domain (the spec is incomplete, inconsistent, not approved or has open questions).
Then read every file of the segmented design specs in specs/design/*/ (skip _template): README.md, requirements.md, model.md,
security.md, data-sources.md, errors.md, dependencies.md, local-environment.md, openapi.yaml and any extra topic file.
For each domain return: its REQ-* IDs, its operationIds, its data sources, which other domains it depends on
and the BLOCKING issues (requirements without an ID, contract operations without a requirement, undefined scopes or errors,
contradictions, unspecified data sources). Do not invent anything: if something is missing, it is a blocking issue.
${only ? `Limit yourself to these domains: ${only.join(', ')}.` : ''}`,
  { phase: 'Discover', schema: DISCOVER },
)

let domains = (discovered && discovered.domains) || []
if (!domains.length) return { status: 'no-domains', detail: 'There are no design specs in specs/design/' }

const blocked = domains.filter(d => d.blockingIssues.length)
if (blocked.length) {
  log(`Incomplete design specs in ${blocked.length} domain(s); nothing is implemented.`)
  return { status: 'incomplete-specs', blocked: blocked.map(d => ({ domain: d.name, issues: d.blockingIssues })) }
}

// ---------------------------------------------------------------- 2. ImplSpecs
phase('ImplSpecs')
const specsResult = await pipeline(
  domains,
  d => agent(
    `Apply the sdd-design-to-impl skill to the domain "${d.name}": generate the folder specs/implementation/${d.name}/ from
specs/design/${d.name}/. The implementer is: ${implementer}. Choose the layout and task granularity that best suit that
implementer, following specs/implementation/_template/README.md (the only fixed file is index.md). Do not write code or
modify design specs.`,
    { phase: 'ImplSpecs', label: `impl-spec:${d.name}` },
  ),
  (_, d) => agent(
    `Independently review the folder specs/implementation/${d.name}/ against specs/design/${d.name}/.
Check: index.md exists and gives the order of work; all REQ-* (${d.reqIds.join(', ')}) and all operationIds
(${d.operations.join(', ')}) appear in the folder, mapped to tasks and to tests of each level; each task is self-contained
(exact files, signatures, behavior, tests with REQ markers, an executable acceptance command, depends_on); the granularity suits
the implementer (${implementer}); the architecture follows .claude/rules/architecture.md; there is no invented behavior.
ok=true only if there are no gaps.`,
    { phase: 'ImplSpecs', label: `review-spec:${d.name}`, schema: REVIEW },
  ),
  async (review, d) => {
    if (review && review.ok) return { domain: d.name, ok: true }
    const gaps = review ? review.gaps : ['the review returned no result']
    await agent(
      `Fix the relevant files in specs/implementation/${d.name}/ to close these gaps, without touching design specs
and keeping index.md (order, coverage tables) up to date:\n- ${gaps.join('\n- ')}`,
      { phase: 'ImplSpecs', label: `fix-spec:${d.name}` },
    )
    return { domain: d.name, ok: true, fixedGaps: gaps }
  },
)
log(`Implementation specs ready: ${specsResult.filter(Boolean).length}/${domains.length}`)

// ---------------------------------------------------------------- 3. Scaffold
phase('Scaffold')
await agent(
  `Read all the implementation specs (specs/implementation/*/, starting with each index.md) and create ONLY the shared pieces they need.
Rule files load on demand and may not reach you: Read .claude/rules/architecture.md, resilience.md, data-access.md, security-coding.md,
configuration.md and observability.md first. The pieces:
- src/infrastructure/datasources/: one connection per data source used (Mongo, Postgres, SQL Server), with no knowledge of the domain.
- Security: Principal (src/core/security.py), decode_principal (src/infrastructure/security/) and require_scopes
  (src/infrastructure/http/security.py) already exist. Reuse them; extend only what the specs ask for (base scope rules, extra claims).
  Only /healthz/* and /metrics (internal scrape, outside the contract and KrakenD) are public.
- Service identity: set "service_name" in src/core/settings.py and in .env.example. A repository can hold one or several
  domains; each one is registered later (Integrate) in DOMAINS in src/main.py, so do not put a domain name or error prefix
  in the settings (the "hello" demo has already been removed).
- src/container.py: register in get_readiness_checks one ping per datasource used (name -> coroutine), and make sure that
  each datasource is created and closed in the app lifespan.
- Resilience (.claude/rules/resilience.md): apply the settings in src/core/settings.py (ResilienceSettings) to every datasource and
  outbound client you create (timeouts, retries with tenacity in src/infrastructure/resilience/, breaker, bulkhead) and enforce the
  request deadline. Never hard-code a timeout or retry value.
- The shared HTTP shell (error handlers, middleware, security dependency, health, metrics, domain sub-applications) already
  exists in src/infrastructure/http/: do not change it. There is no shared folder inside src/adapters/ (it is only for per-domain adapters).
- Local stack: create docker-compose.yml (plus mocks, seed scripts and the matching .env.example entries) exactly as each
  specs/design/<domain>/local-environment.md says; read .claude/rules/deployment.md first. Same services, host ports, depends_on and
  healthchecks as the spec; "app" uses "build:". Local credentials only, never real ones. Validate with "docker compose config -q"
  and scripts/check_rules.py (it checks the compose file against the spec).
Do not touch src/domains, src/repositories or src/adapters/<domain>. Leave container.py and main.py without domain wiring.
Validate with ruff, mypy and lint-imports.`,
  { phase: 'Scaffold' },
)

// ---------------------------------------------------------------- 4. Implement
phase('Implement')
function layersOf(list) {
  const names = new Set(list.map(d => d.name))
  const done = new Set()
  let rest = [...list]
  const out = []
  while (rest.length) {
    let layer = rest.filter(d => d.dependsOn.every(x => done.has(x) || !names.has(x)))
    if (!layer.length) { log('Dependency cycle between domains: they are implemented together.'); layer = rest }
    out.push(layer)
    layer.forEach(d => done.add(d.name))
    rest = rest.filter(d => !layer.includes(d))
  }
  return out
}

const implemented = []
for (const layer of layersOf(domains)) {
  const results = await parallel(layer.map(d => () => agent(
    `Apply the sdd-implement skill to the domain "${d.name}" following the folder specs/implementation/${d.name}/ (start with index.md and execute its tasks in the order it gives).
Rule files load on demand and may not reach you, so Read first: .claude/rules/hexagonal-guide.md, architecture.md, coding.md,
patterns.md, errors.md, api-design.md, openapi.md, security-coding.md, data-access.md, resilience.md, observability.md and testing.md.
Write ONLY in: src/domains/${d.name}/, src/repositories/${d.name}/, src/adapters/${d.name}/ and tests/**/${d.name}/.
Do NOT edit container.py, main.py or shared files (the Integrate phase does that). TDD order: unit tests -> services ->
repositories with integration tests -> HTTP adapters faithful to the contract (openapi-contract skill) -> e2e tests.
Every test carries @pytest.mark.req("REQ-..."). If a requirement is ambiguous, mark it as blocked instead of inventing.`,
    { phase: 'Implement', label: `implement:${d.name}`, schema: IMPLEMENTED },
  )))
  implemented.push(...results.filter(Boolean))
}
const blockedReqs = implemented.flatMap(r => r.blockedReqs.map(q => `${r.domain}: ${q}`))
if (blockedReqs.length) log(`Requirements blocked by ambiguity: ${blockedReqs.length}`)

// ---------------------------------------------------------------- 5. Integrate
phase('Integrate')
await agent(
  `Wire all the implemented domains: register repositories and services in src/container.py and register each domain in
DOMAINS in src/main.py as DomainRoute(name=<domain>, error_prefix=<its error prefix from specs/design/<domain>/errors.md>,
router=<its router>). Each domain is mounted at /<domain>/v1 as its own application. Then run "codegraph sync" and
reindex with index_repository (mode moderate).`,
  { phase: 'Integrate' },
)

// ---------------------------------------------------------------- 5b. Compliance (project rules)
// Three layers: ruff (banned libraries, naive datetimes, print...), scripts/check_rules.py (contracts, error catalog,
// naming, language, settings...) and one agent audit per rule group for what no tool can see.
// The map of rule -> mechanism is .claude/rules/enforcement.md.
phase('Compliance')
const VIOLATIONS = {
  type: 'object',
  properties: {
    violations: {
      type: 'array',
      items: {
        type: 'object',
        properties: {
          rule: { type: 'string' },
          location: { type: 'string' },
          evidence: { type: 'string' },
          fix: { type: 'string' },
        },
        required: ['rule', 'location', 'evidence'],
      },
    },
  },
  required: ['violations'],
}

const RULE_GROUPS = [
  { key: 'structure', files: ['conventions', 'hexagonal-guide', 'architecture', 'patterns', 'coding'] },
  { key: 'api', files: ['api-design', 'openapi', 'errors'] },
  { key: 'data', files: ['data-access', 'caching', 'resilience', 'migrations', 'jobs'] },
  { key: 'platform', files: ['security-coding', 'observability', 'configuration', 'dependencies'] },
  { key: 'process', files: ['testing', 'sdd', 'git', 'deployment'] },
]

const auditPrompt = (group) => `Audit the repository against these rule files: ${group.files.map(f => `.claude/rules/${f}.md`).join(', ')}.
Go rule by rule (each rule has a number). For every rule that applies to the current code, look for concrete violations.
Skip what .claude/rules/enforcement.md says a tool already enforces, unless you find evidence the tool missed an instance.
Report ONLY concrete violations: rule reference as "<rule file>#<number>", location as file:line, and a quote as evidence.
No style opinions and no speculation. Use codegraph and codebase-memory to locate code. If you find none, return an empty list.`

let outstanding = []
for (let round = 1; round <= maxFixRounds; round++) {
  const results = await parallel([
    () => agent(
      `Run "uv run python scripts/check_rules.py" and "uv run ruff check ." from the repo root. Report every failure as a violation:
rule = the bracketed reference of check_rules.py (for example api-design#3) or the ruff code, location = file:line, evidence = the message.`,
      { phase: 'Compliance', label: `mechanical:round-${round}`, schema: VIOLATIONS },
    ),
    ...RULE_GROUPS.map(g => () => agent(auditPrompt(g), { phase: 'Compliance', label: `audit:${g.key}:round-${round}`, schema: VIOLATIONS })),
  ])
  outstanding = results.filter(Boolean).flatMap(r => r.violations)
  if (!outstanding.length) break

  const byRule = {}
  for (const v of outstanding) (byRule[v.rule.split('#')[0]] = byRule[v.rule.split('#')[0]] || []).push(v)
  log(`Compliance round ${round}: ${outstanding.length} violation(s) of ${Object.keys(byRule).length} rule group(s)`)
  await parallel(Object.entries(byRule).map(([rule, items]) => () => agent(
    `Fix these violations of the rule "${rule}" (read .claude/rules/${rule}.md when it exists). Fix the CODE or the spec-derived
files; never edit rule files or design specs, never loosen or delete a test or a check, never add noqa/ignore to hide a violation.
Violations:\n${items.map(v => `- ${v.rule} at ${v.location}: ${v.evidence}${v.fix ? ` (suggested: ${v.fix})` : ''}`).join('\n')}`,
    { phase: 'Compliance', label: `fix:${rule}:round-${round}` },
  )))
}
if (outstanding.length) log(`Compliance: ${outstanding.length} violation(s) remain after ${maxFixRounds} round(s); reported in the result.`)

// ---------------------------------------------------------------- 6. Verify (fix loop)
phase('Verify')
let verdict = null
for (let round = 1; round <= maxFixRounds; round++) {
  verdict = await agent(
    `Apply the sdd-verify skill to the whole repo. Actually run, in order: ruff, mypy, lint-imports, pytest unit,
pytest integration -m integration (includes test_openapi_contract), pytest e2e -m e2e, scripts/check_design.py, scripts/check_traceability.py and scripts/check_rules.py.
Also validate the local stack: "docker compose config -q"; if Docker is available, "docker compose up -d --wait", run the Smoke checks
of local-environment.md and the e2e tests against it, then "docker compose down -v". If Docker is not available, report that step as
not run (never as passed).
Return passed=true only if everything passed; otherwise, one failure per (domain, check) with the real output as evidence.
Use "codegraph affected" to narrow tests when appropriate, but closing requires the full suite.`,
    { phase: 'Verify', label: `verify:round-${round}`, schema: VERIFY },
  )
  if (verdict && verdict.passed) break
  if (!verdict) { log('The verification returned no result.'); break }

  const byDomain = {}
  for (const f of verdict.failures) (byDomain[f.domain] = byDomain[f.domain] || []).push(f)
  log(`Round ${round}: ${verdict.failures.length} failure(s) in ${Object.keys(byDomain).length} domain(s)`)
  await parallel(Object.entries(byDomain).map(([name, fails]) => () => agent(
    `Fix these failures of the domain "${name}". Fix the CODE; do not modify design specs, do not loosen or delete tests.
If the test contradicts the spec, fix the test. If the spec is ambiguous, report it instead of inventing.
Failures:\n${fails.map(f => `- [${f.check}] ${f.evidence}`).join('\n')}`,
    { phase: 'Verify', label: `fix:${name}:round-${round}` },
  )))
}

// ---------------------------------------------------------------- 7. Independent semantic review
phase('Review')
const LENSES = [
  { key: 'requirements', prompt: 'For each REQ-* in the design spec, confirm that the code really satisfies it (the @pytest.mark.req marker is not enough) and that the test exercises it. Try to refute the coverage.' },
  { key: 'contract', prompt: 'Compare the openapi.yaml contract with the router, the schemas, the response codes, the scopes (Security) and what Swagger shows at /<domain>/v1/docs. Look for endpoints, fields or parameters outside the contract.' },
  { key: 'architecture', prompt: 'Look for violations of .claude/rules/architecture.md that lint-imports does not detect: business logic in routers, repositories that return raw ORM models/documents, exposed internal ids, credentials in code, database errors leaked to the client.' },
]
const reviews = await parallel(domains.flatMap(d => LENSES.map(l => () => agent(
  `Adversarial review of the domain "${d.name}", lens "${l.key}". ${l.prompt}
Sources: specs/design/${d.name}/, specs/implementation/${d.name}/ and the current code. Use codegraph/codebase-memory to locate symbols.
compliant=true only if you find no concrete violations.`,
  { phase: 'Review', label: `review:${d.name}:${l.key}`, schema: VERDICT },
))))

const findings = reviews.filter(Boolean).flatMap((r, i) =>
  r.compliant ? [] : r.findings.map(f => `${domains[Math.floor(i / LENSES.length)].name}/${LENSES[i % LENSES.length].key}: ${f}`))

return {
  status: verdict && verdict.passed && !findings.length && !blockedReqs.length && !outstanding.length ? 'complete' : 'incomplete',
  verification: verdict,
  complianceViolations: outstanding,
  blockedRequirements: blockedReqs,
  reviewFindings: findings,
  domains: implemented.map(r => ({ domain: r.domain, implemented: r.implementedReqs.length, blocked: r.blockedReqs.length })),
}
