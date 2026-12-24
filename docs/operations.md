# Running it

## Start

The README shows how to start everything, in Docker or for development. Four programs must run: API, worker, dashboard and simulated apps. Without the worker, messages are saved but not answered; it catches up when it starts.

## Is it healthy?

| Address | Tells |
|---|---|
| `/health/live` | the API process runs |
| `/health/ready` | it reaches the database |
| `/health/metrics` | numbers in the Prometheus format; needs `Authorization: Bearer $METRICS_TOKEN` |

Watch these first:

| Number | Trouble if |
|---|---|
| `inbox_workers_alive` | it is 0 |
| `inbox_oldest_scheduled_job_seconds` | it grows: too few workers, or a slow model |
| `inbox_jobs_failed` | it is not 0. A staff summary also counts here when no model answers; the chat still reaches staff |
| `inbox_messages_not_delivered_last_hour` | it is not 0 |
| `inbox_ai_unavailable_last_hour` | it grows: no model answers, often a used-up quota |

**Find one problem.** Each error shows a request ID. The same ID is in the logs of the API and of the worker. `LOG_JSON=true` writes one JSON object per line.

## Measured

On one Mac, everything on the same machine, with the AI switched off:

| | |
|---|---|
| Webhooks sent | 1,000, 20 at a time |
| Accepted | 407 per second |
| Time for one | 45 ms in the middle, 69 ms for 95 of 100 |
| All jobs done | 2.5 s after the last webhook |
| Lost or failed | 0 |

With the AI on, the model's quota is the limit, not this code. Repeat it with `scripts/load_test.py`, only on a throwaway database.

## Broken on purpose

| Test on the running system | Result |
|---|---|
| Worker killed in the middle of an answer | A new worker found the job and restarted it. One reply |
| Chat app down for 2 sends, 1 lost answer, each webhook sent twice | One reply arrived, once |
| Wallet down while ordering | 4 tries in 45 s, then staff were called. The order stayed |
| Transfer code, then quickly "thank you" | The code was matched, both messages were answered |
| "Yes" tapped twice | One order |
| Both models out of quota | The customer heard that staff will reply |

## Backup

`docker/backup.sh` saves the database, restores the copy into a second database and compares the row counts. The files hold customer data and are ignored by git. Copy them to another machine: a backup on the same disk does not survive the disk.

## Before a public deploy

- `ENVIRONMENT=production`, `SECURE_COOKIES=true`, and own values for the four shared secrets. The API does not start without them.
- `CORS_ORIGINS` with the real address of the dashboard, and `METRICS_TOKEN` if the numbers are read.
- `PUBLIC_URL` with the real address of the API, or customers see no product photos.
- HTTPS in front of the dashboard and the API.
- Another password for Postgres and for the demo users.
- `uv run alembic upgrade head` before the new version starts.

## Limits

No public deploy yet, and no alarms: something outside has to read the numbers. Rate limits are counted per process ([rate-limit.md](rate-limit.md)).
