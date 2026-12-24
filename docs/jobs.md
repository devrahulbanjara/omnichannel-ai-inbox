# Background jobs

Code: `app/jobs/`, `app/worker.py`. Library: Procrastinate, which keeps its jobs in Postgres.

**Problem.** An AI answer takes seconds. If the web request did this work, a restart would lose it.

**The key idea.** The job is saved in the *same transaction* as the message. With a separate queue there is always a moment when the message is saved and the job is not. Here both exist or neither does.

| Job | Does |
|---|---|
| `answer_customer` | Waits 3 s for more messages, answers, then shortens a long history |
| `deliver_message` | Sends one message to the chat app |
| `receive_transfer_code` | Matches a transaction code with an order |
| `send_payment_link` | Gets the wallet's link and sends it |
| `check_payment` | Asks the wallet if the money came |
| `summarize_for_staff` | Writes the summary for a handoff |
| `expire_unpaid_orders` | Every minute |
| `restart_stalled_jobs` | Every minute: jobs of a dead worker go back into the queue |
| `clean_up` | Every night: old AI log texts, old jobs |

**Order.** Jobs with the same `lock` run one at a time. Different chats run in parallel, 10 at once per worker.

**A job can run twice.** A worker can die after doing the work and before writing it down. So each job first looks whether its work is already done.

Start more workers to do more: `uv run python -m app.worker`. On a normal stop, running jobs get 30 seconds to finish.
