# Rate limits

Code: `apps/api/app/core/rate_limit.py`

**Problem.** One person, or one broken script, can use up a free model quota for everybody or guess passwords all day.

**How it works.** `RateLimiter(limit, window_seconds)` remembers the times of the last uses per key. `acquire(key)` returns `0` if the use is allowed, or the seconds to wait. A refused use is not counted. This is called a *sliding window*: unlike "10 per clock minute", nobody can do 20 around the full minute.

| Where | Key | Limit | When it is reached |
|---|---|---|---|
| AI replies | conversation | 10 per minute (`AGENT_MESSAGES_PER_MINUTE`) | Staff take over, reason `too_many_messages` |
| Login | email | 5 per minute | `429 too_many_requests` |

The limiter knows nothing about chats or logins. `MessageRateGuardrail` gets one in its constructor.

Two other things also save quota: three quick messages from a customer get one answer (the worker waits `AGENT_WAIT_SECONDS`), and one reply makes at most 5 calls per model.

**The other direction.** When the model provider or a chat app limits *us*, it answers 429 with `Retry-After`. See [retries.md](retries.md).

**Limit.** Counts live in the memory of one process. Two workers together allow twice as much, and a restart clears the counts. With several servers, the counts belong in Postgres or Redis; only this class would change.
