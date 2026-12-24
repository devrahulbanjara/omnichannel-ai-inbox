# Retries

Code: `apps/api/app/core/retry.py`

**Problem.** Networks fail for a second. Trying again at once makes it worse, and trying again blindly can send a message twice.

`RetryPolicy` answers one question: how long until the next try, or stop? The wait doubles each time, with a random part so that many callers do not come back at the same moment. If the other side says how long to wait (`Retry-After`), that is used. If it asks for too long, we give up at once.

| What | Tries again | Then |
|---|---|---|
| Model call | 2 times, only for timeouts, 429 and 5xx | the other model, then staff |
| Whole AI answer (job) | 3 attempts | staff, reason `ai_unavailable` |
| Sending to a chat app (job) | 5 times, 2 to 60 s apart | `failed` or `unknown` in the dashboard |
| Getting a payment link (job) | 4 attempts | staff, reason `payment_problem`; the order stays |
| Asking the wallet if it was paid (job) | 8 attempts, growing waits | the order expires unpaid |
| The dashboard's own "send" | 2 times, only if the API was not reached | the text returns to the box |

A model reply also has a total time limit (`AGENT_TURN_SECONDS`, 75 s) over all models and tries. A free model that is over its limit per minute asks for a wait of some seconds; up to 30 are accepted. Giving up there once lost an order in the middle. An empty daily quota asks for minutes, so the other model takes over at once.

## Why a retry does no harm

Each repeated action carries a key that stays the same:

- A message to a chat app carries its own id as `Idempotency-Key`. The app ignores a key it has seen.
- A webhook has an `event_id` with a unique rule in our database.
- A staff reply has a key made by the browser.
- A payment has our payment id as its reference.

**Failed or unknown?** "Could not connect" means the customer did not get the message. "No answer in time" means nobody knows. If any try ended like that, the message is shown as *Maybe not delivered*, so staff check before sending again.
