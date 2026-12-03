---
paths:
  - "src/jobs/**"
  - "src/adapters/**"
  - "src/infrastructure/messaging/**"
  - "deployment/**"
---

# Jobs

| Kind | Mechanism | Never use |
|---|---|---|
| Scheduled (cron) | **Kubernetes `CronJob`** | `cron` inside the container, APScheduler, Celery beat, `sleep` loops |
| Queue-driven | **NATS JetStream** | Redis lists, RabbitMQ, database polling tables |

Entry points in `jobs/` (CLI, one module per job, `python -m src.jobs.<name>`). Jobs orchestrate services, never repositories (`architecture.md`).

## Cron jobs
1. Idempotent: same schedule run twice gives the same result (Kubernetes may start jobs more than once or late).
2. Explicit window, never "now": job receives `--scheduled-at` (UTC) and processes the window ending there; a rerun processes the same window.
3. Idempotent writes: upserts by business key, unique constraints, or processed-window record. Appending rows without a dedup key is rejected.
4. Resumable: checkpoint in the data store (not pod disk) in small batches.
5. Bounded: time budget below `activeDeadlineSeconds`; batch size from settings.
6. Exit `0` on success (including "nothing to do"), non-zero on failure; never swallow an error to exit `0`.
7. Every log line carries `job` and `run_id`; end with one `job_completed` line with counts (read, written, skipped, failed) and duration. Alerts from Kubernetes job status (failed or missed schedule); short-lived pods cannot be scraped.
8. Manifest `deployment/<env>/cronjob_<name>.yaml` (API image, different command):

| Field | Value |
|---|---|
| `schedule` and `timeZone` | Cron expression, `timeZone: "Etc/UTC"` |
| `concurrencyPolicy` | `Forbid` |
| `startingDeadlineSeconds` | Set; a run unable to start in time is skipped, not piled up |
| `backoffLimit` | Small (e.g. 2); retries rely on idempotency |
| `activeDeadlineSeconds` | Set; stuck job is killed |
| `restartPolicy` | `Never` |
| `successfulJobsHistoryLimit` / `failedJobsHistoryLimit` | Set (e.g. 3 / 5) |
| `resources` | Requests and limits |

9. Secrets and configuration from `Secret`/`ConfigMap`, like the API.

## Queue jobs (NATS JetStream)
10. `nats-py` (async). Connection in `infrastructure/messaging/`; consumer and publisher per domain in `adapters/<domain>/queue/`, calling services.
11. Subjects: lowercase, dot-separated, no hyphens, general to particular, past-tense event: `<domain>.<entity>.<event>` (`parties.entities.created`). One stream per domain.
12. Envelope (JSON, UTC): `{id, type, time, trace, data}`. `id` unique business event id; `type` carries schema version (`parties.entities.created.v1`); `trace` = `X-Correlation-ID`. Only add optional fields; breaking change = new `type` version.
13. At-least-once delivery: every handler idempotent, dedupes by `id` (processed-ids record or upsert by business key).
14. Publish with header `Nats-Msg-Id` = event `id` (JetStream dedup within the stream's duplicate window).
15. Consumers: durable, **pull**, explicit ack. Set `ack_wait` to handler max duration, finite `max_deliver` with backoff list, `max_ack_pending` to bound in-flight work. Durable names: a single lowercase word.
16. Outcomes: success -> `ack`; transient failure -> `nak` with delay; long work -> `in_progress`; poison message (invalid or never succeeds) -> publish to `<domain>.<entity>.dead` with reason, then `term`. Messages exhausting `max_deliver` also dead-lettered. Alert on dead letters.
17. Workers: separate `Deployment` (same image, `python -m src.jobs.<name>`), scaled by consumer lag. On `SIGTERM` stop fetching, finish in-flight within grace period, drain connection.
18. Logs carry `stream`, `subject`, `message_id`, `delivery_count`; metrics: consumer lag, redeliveries, dead letters (low-cardinality labels).
19. Streams and consumers declared as code or manifests in `deployment/` with explicit retention and limits; never created at runtime.

## Tests
20. Unit: handler with fake message. Integration: consumer against NATS JetStream container (`testcontainers`), incl. redelivery and dead-letter. Cron job: test runs it twice for the same window, asserts same state.
