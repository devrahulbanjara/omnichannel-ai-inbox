<p align="center">
  <img src="static/brand/logo-512.webp" alt="RahulCoolGram" width="180">
</p>

# RahulCoolGram, RahulChat and CoolPay

Three simulated services in one small app. **RahulCoolGram** is described first; [RahulChat](#rahulchat)
and the [CoolPay wallet](#coolpay) follow.

A simple Instagram-DM clone that plays the **customer side** of the omnichannel inbox.
Customers chat with one store, **Himal Luggage Co.** Every message a customer sends is forwarded
to our omnichannel API, and the API answers by calling RahulCoolGram back. This lets us build the
inbox and the AI agent without connecting real Instagram.

```
 customer (phone UI) ──POST message──▶ RahulCoolGram ──POST webhook──▶ omnichannel API
                                            ▲                                  │
                                            └──── POST /api/store/messages ────┘
```

## Run it

From `apps/rahulcoolgram`:

```bash
uv sync
uv run fastapi dev --port 8100
```

- Phone UI: http://localhost:8100 (tap your avatar or username to switch customer)
- API docs: http://localhost:8100/docs

Data lives in `rahulcoolgram.db` (SQLite). Five demo customers are created on startup. Delete
the file to start fresh.

## Settings

Environment variables, or a `.env` file (see `.env.example`):

| Variable | Default | Meaning |
|---|---|---|
| `OMNICHANNEL_WEBHOOK_URL` | `http://localhost:8000/webhooks/rahulcoolgram` | Where customer messages are forwarded |
| `RAHULCOOLGRAM_WEBHOOK_SECRET` | `dev-webhook-secret` | Signs the events we send |
| `RAHULCOOLGRAM_API_KEY` | `dev-secret` | The store must send it in the `X-RahulCoolGram-Key` header |
| `RAHULCHAT_WEBHOOK_URL` | `http://localhost:8000/webhooks/rahulchat` | Where RahulChat events go |
| `WALLET_WEBHOOK_URL` | `http://localhost:8000/webhooks/wallet` | Where CoolPay callbacks go |
| `WALLET_API_KEY` | `dev-wallet-key` | The store must send it in the `X-Wallet-Key` header |
| `WALLET_WEBHOOK_SECRET` | `dev-wallet-secret` | Signs the CoolPay callbacks |
| `PUBLIC_URL` | `http://localhost:8100` | Start of the payment links |
| `DATABASE_PATH` | `rahulcoolgram.db` | SQLite file |

## API

### Used by the phone UI

| Method | Path | Body | Returns |
|---|---|---|---|
| `GET` | `/api/customers` | | `[{"id", "name", "username", "avatar"}]` |
| `GET` | `/api/store` | | `{"name", "username"}` |
| `GET` | `/api/customers/{customer_id}/messages` | | chat history, oldest first |
| `POST` | `/api/customers/{customer_id}/messages` | `{"text"}` | the saved message (`201`) |
| `POST` | `/api/customers/{customer_id}/seen` | | sends a read receipt to the store |

A message looks like:

```json
{"id": "…uuid…", "customer_id": "sujan", "sender": "customer", "text": "Do you have black bags?",
 "sent_at": "2026-10-24T10:35:00+00:00"}
```

`sender` is `"customer"` or `"store"`.

### What RahulCoolGram sends to the omnichannel API

An event for each customer message, and one when the customer opens the store's replies:

```http
POST {OMNICHANNEL_WEBHOOK_URL}
X-RahulCoolGram-Timestamp: 1792838100
X-RahulCoolGram-Signature: sha256=<HMAC-SHA256 of "timestamp.body" with the webhook secret>
Content-Type: application/json

{
  "event_id": "…uuid…",
  "type": "message",
  "message_id": "…uuid…",
  "customer": {"id": "sujan", "name": "Sujan Maharjan", "username": "sujan.mhj"},
  "text": "Do you have black bags?",
  "sent_at": "2026-10-24T10:35:00+00:00"
}
```

A read receipt is `{"event_id": "…", "type": "read", "message_ids": ["…"]}`.

An event is saved together with its message. If the API does not answer with 2xx, the event is
sent again after 1, 2, 4 … up to 60 seconds, 100 times at most. The same `event_id` can arrive
twice. Events of one customer arrive in order.

### How the omnichannel API replies

```http
POST /api/store/messages
X-RahulCoolGram-Key: dev-secret
Idempotency-Key: <any unique text>
Content-Type: application/json

{"customer_id": "sujan", "text": "Yes! We have three sizes in black."}
```

Returns `201 {"message_id": "…"}`. A wrong or missing key gives `401`, an unknown customer
gives `404`. A repeated `Idempotency-Key` returns the first message and saves nothing. The reply shows up in the customer's phone within about 1.5 s (the UI polls).

Try it without the omnichannel API:

```bash
curl -X POST localhost:8100/api/store/messages \
  -H 'X-RahulCoolGram-Key: dev-secret' -H 'Content-Type: application/json' \
  -d '{"customer_id": "sujan", "text": "Namaste! How can we help?"}'
```

A reply can also carry buttons: `"buttons": [{"title": "Yes, order it", "payload": "confirm:…"}]`. When
the customer taps one, the next event has its `payload`.

## RahulChat

Works like WhatsApp, at http://localhost:8100/rahulchat. A customer is a phone number. The store sends
with `POST /rahulchat/v1/send`, header `Authorization: Bearer <RAHULCOOLGRAM_API_KEY>` and body
`{"to", "body", "template", "actions"}`. More than 24 hours after the customer's last message only a
`template` is accepted. The formats are different from RahulCoolGram's on purpose.

## CoolPay

| Method | Path | Meaning |
|---|---|---|
| `POST` | `/wallet/api/payments` | The store starts a payment: `{"reference", "amount", "description"}`. The same reference returns the first payment |
| `GET` | `/wallet/api/payments/{id}` | The store asks for its state: `pending`, `completed` or `cancelled` |
| `GET` | `/wallet/pay/{id}` | The page where the customer pays or cancels |

After a payment, CoolPay calls the store with a signed `{"event_id", "payment_id"}`. It does not say
whether the money arrived; the store has to ask.

## Failure switches

Make it behave like a real platform on a bad day:

```bash
curl -X PUT localhost:8100/api/faults -H 'Content-Type: application/json' \
  -d '{"outage_sends": 2, "busy_sends": 0, "lost_answers": 0, "duplicate_webhooks": true}'
```

| Switch | Effect |
|---|---|
| `outage_sends` | The next N store messages get `503` |
| `busy_sends` | The next N store messages get `429` with `Retry-After: 2` |
| `lost_answers` | The next N store messages are saved, but the answer is `504` |
| `duplicate_webhooks` | Every event is sent twice |

Send `{}` to turn everything off. A restart also does.

## Develop

```bash
uv run pytest
uv run ruff check . && uv run ruff format --check .
```

## Files

| File | What it does |
|---|---|
| `main.py` | FastAPI app and all routes |
| `db.py` | SQLite tables, demo customers, queries |
| `webhooks.py` | Signs and sends events, with retries |
| `faults.py` | The failure switches |
| `rahulchat.py` | RahulChat: routes and rules |
| `wallet.py` | The CoolPay wallet |
| `settings.py` | Settings from environment variables |
| `static/` | Phone UI (`index.html`, `app.js`, `style.css`), logo and avatars |
| `tests/` | API tests |
