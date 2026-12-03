# Local environment: <domain>

The `docker compose` stack that lets anyone run the service and test it end to end on a laptop. The implementation creates
`docker-compose.yml` from this file, and `check_rules.py` verifies that both agree. A person must be able to run
`docker compose up -d --wait` and then the e2e tests, with nothing else installed except Docker and `uv`.

## Services
One row per container. `app` is the service under test and always exists. Name every data source and external system of
`data-sources.md` in the Covers column of the service that stands for it (a real database, or a mock).

| Service | Image | Role | Covers | Ports | Depends on | Healthcheck |
|---|---|---|---|---|---|---|
| `app` | `build` | The service under test | <the API itself> | `8000:80` | <`mongo`> | <`GET /healthz/readiness`> |
| `<store>` | `<image:tag>` | <what it is for> | <data source names, as in data-sources.md> | `<host:container>` | none | <command or request> |

## Not emulated
Data sources or systems that cannot run locally, each with the reason and what the tests do instead (a fake, a skipped
test, a recorded response). Write `None` if everything is emulated.

- <data source name>: <reason and what replaces it>

## Environment
Variables the `app` container receives. Only local values: hosts are service names, passwords are obvious local ones.

| Variable | Value | Notes |
|---|---|---|
| `APP_SERVICE_NAME` | `<service name>` | |

## Seed data
What the stack loads so the tests have something to work with. Write `None` for a stateless service.

| Data | Used by | How it is loaded |
|---|---|---|
| <fixtures, collections, users, files> | <which tests or operations> | <script or mount path> |

## Authentication
How a test obtains a token. The API trusts the gateway for the signature, so a test mints a token with the claims and
scopes it needs; state which claims the operations read and how identities (citizen, official) are represented.

## How to run
```bash
uv export --no-dev --no-hashes -o requirements.txt
docker compose up -d --wait
# run the e2e tests against the stack
docker compose down -v
```

## Smoke checks
Requests that prove the stack is healthy, with the expected result.

- <request> → <expected status or body>
