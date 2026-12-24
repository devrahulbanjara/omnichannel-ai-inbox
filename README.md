# Omnichannel AI Inbox

One inbox for every customer conversation a store has, with an AI agent that answers questions, recommends products and places orders like a trained staff member. Staff can watch every conversation and take over at any time.

The model talks, code decides. Prices, totals, stock and order numbers always come from the database, every reply is checked before it is sent, and a person takes over when the AI should not continue.

This is a learning project. The chat apps and the wallet are [simulated](docs/simulators.md), but they behave like real ones: signed webhooks, repeats, outages and lost answers.

## What is inside

- **AI agent** with typed tools, a small and a large model chosen by rules, and code that answers before any model where possible
- **Guardrails** for prices, links, promises, language and length, one small class each
- **Orders and payments**: the offer, the "yes", the stock and the money are handled by code only
- **Memory**: a summary of long chats and a few lasting facts about a customer, which staff can delete
- **AI log**: every model call, tool call and blocked draft behind each answer, in the dashboard
- **Evaluations** with DeepEval in English, Nepali, Roman Nepali and mixed language
- **Reliable work**: jobs saved in the same transaction as the message, retries, no double sends
- **Staff dashboard**: handoff with reason and summary, notes, labels, quick replies, orders, analytics
- **Several stores**, separated by Postgres row-level security, with login, roles and an audit log

**[How it works, component by component →](docs/README.md)**

## Demo

https://github.com/user-attachments/assets/021b00eb-55fa-4824-a6d0-793af72fb43e

1. A customer sends a message from RahulCoolGram.
2. It reaches the inbox through a webhook and appears on the staff dashboard live, over a WebSocket.
3. The AI agent owns the conversation by default. It searches the product catalog and answers the customer in their own language.
4. A staff member takes the conversation over (the button is now called "Take over"). The AI stays quiet, and the staff reply is delivered to the customer.
5. "Hand to AI" gives the conversation back to the agent.

<details>
<summary>Earlier demo: staff replies only, before the AI agent</summary>

https://github.com/user-attachments/assets/0b9a349b-6b40-4407-8c99-7dbfba5da6ca

1. A customer sends a message from RahulCoolGram.
2. It reaches the inbox through a webhook and appears on the staff dashboard live, over a WebSocket.
3. A staff member replies from the dashboard.
4. The reply is delivered to RahulCoolGram through its API and shows up on the customer's screen.

</details>

## What we simulate: RahulCoolGram

<img src="docs/assets/rahulcoolgram.png" alt="RahulCoolGram logo" width="180" align="right">

Real stores get customer messages from Instagram, Messenger, WhatsApp and similar apps. Connecting to those platforms needs app reviews, business accounts and a public server, which slows down learning. So this project ships its own social app, **RahulCoolGram**, a simple Instagram clone that plays both sides:

- **The customer's phone.** An Instagram-style DM screen: pick a customer, message the store, see replies live.
- **The platform.** A small REST API. Every customer message is sent to the inbox backend as a webhook, and the backend replies by calling RahulCoolGram's API. Both sides share secrets, and every webhook is signed.

To the inbox backend, RahulCoolGram is just one channel, so a real channel like Instagram or Telegram later is a new adapter, not a redesign.

<br clear="right">

## Repository

| Path | What it is |
|---|---|
| `apps/api` | Backend: FastAPI, Python 3.14, Postgres. Also the worker (`app/worker.py`) and the evals |
| `apps/web` | Staff dashboard: Next.js |
| `apps/rahulcoolgram` | The simulated apps: RahulCoolGram, RahulChat and the FoneDey wallet ([README](apps/rahulcoolgram/README.md)) |
| `docs/` | [How each component works](docs/README.md), blueprint, roadmap, learning map, decision records |

`apps/api/app` in one look:

| Folder | Holds |
|---|---|
| `agent/` | the agent loop, model routing, shortcuts, guardrails, tools, prompts |
| `llm/` | one interface for all models, with retries, the AI log and tracing around it |
| `services/` | business logic as classes: conversations, orders, payments, memory, analytics |
| `jobs/` | background jobs, saved in Postgres |
| `channels/`, `payments/` | adapters to the chat apps and the wallet |
| `routers/`, `schemas/` | thin HTTP endpoints and their shapes |
| `models/`, `core/` | tables; settings, database, store separation, logging, errors |

## Run it

**Everything in Docker.** Put a free [Groq](https://console.groq.com) key into `apps/api/.env`, then:

```bash
cp apps/api/.env.example apps/api/.env   # set GROQ_API_KEY and GROQ_MODEL
docker compose -f docker-compose.yaml -f docker-compose.app.yaml up --build -d --wait
```

**For development:**

```bash
docker compose up -d --wait              # Postgres
cd apps/api
cp .env.example .env
uv run alembic upgrade head              # create the tables
uv run python -m scripts.seed            # demo data (--reset to start over)
cd ../web && npm install && cd ../..
./dev.sh                                 # API, worker, dashboard and simulated apps
```

| Open | What |
|---|---|
| http://localhost:3000 | Dashboard. Log in as `owner@himal.test` or `asmita@himal.test` (staff), password `demo-password` |
| http://localhost:8100 | RahulCoolGram: write as a customer |
| http://localhost:8100/rahulchat | RahulChat: the same with phone numbers |
| http://localhost:8000/docs | API |

Without a model key everything runs, and each customer message waits for staff.

Requirements: [uv](https://docs.astral.sh/uv/) (installs Python 3.14 for you), Docker and Node.js.
