# 0005: Postgres for jobs and live events

Status: accepted. Replaces the in-process event hub of 0004.

## Context

The AI answer takes seconds and must survive a restart, so it moved from the API into a worker process. The worker needs a queue, and its results must reach dashboards that are connected to the API.

## Decision

Both go through the Postgres we already have. Procrastinate keeps jobs in tables. `NOTIFY` and `LISTEN` carry events between processes. The database driver is psycopg for everything, so a job can be added inside a SQLAlchemy transaction.

## Why not Redis with Celery, ARQ or similar

A message and its job must be saved together. With two systems there is always a moment when one is saved and the other is not, and closing that gap needs an outbox table and a process that empties it. One system is also less to run, to watch and to back up.

## Consequences

- A job exists only if its data was committed.
- The queue adds load to the database. `scripts/load_test.py` shows how much it carries; a store's chat traffic is far below it.
- `NOTIFY` is not stored. A dashboard that was offline reloads everything.
