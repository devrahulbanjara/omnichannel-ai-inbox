# Security

## Login

- Passwords are stored with argon2id. A wrong password and an unknown email give the same answer and take the same work.
- The browser gets a random session token in an `HttpOnly` cookie, which scripts on the page cannot read. The database holds only its hash. Logout deletes it, so it ends at once; an open live connection closes within a minute. Sessions end after 7 days.
- Requests that change something are refused when they come from another website.
- Five login attempts per email per minute.

**Roles.** An *agent* handles chats and orders. An *owner* can also switch the AI, edit the store information and read the audit log. The audit log says who changed what, and the role the app uses inside a store may only add to it.

## Stores are separated twice

1. Each query asks for its own store.
2. Postgres checks again. After login, or when a job starts, the session switches to a role that sees only rows with its `org_id` (*row-level security*). A forgotten filter returns nothing instead of another store's customers.

Login, the search for the right store of a webhook, and the clean-up jobs run without this limit, because they do not belong to one store yet. A test fails if a new table with `org_id` has no protection, and another if a new route needs no login.

## Prompt injection

A customer can write "ignore your rules". We expect that it sometimes works, and limit what it can do:

- No tool can change a price, place an order or read another customer's data ([agent.md](agent.md)).
- Prices, links and promises are checked after the model ([guardrail.md](guardrail.md)).
- The customer's words are never trusted as a source for prices.
- Attack questions are part of the [evals](evals.md).
- The dashboard shows customer text as plain text.

## Secrets and data

- Keys come from the environment. The API does not start with an empty shared secret. Outside `dev` and `test` it also refuses the public development values and cookies that are not limited to HTTPS.
- Phone numbers and emails are hidden in AI logs and traces.
- CI checks the packages for known holes every week.

## Limits

No password reset, no two-factor login and no invitation of staff. The database user of the app also owns the tables; a bigger setup would use a separate user for migrations.
