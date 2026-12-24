# How this system works

A store gets customer messages from several chat apps. This system puts them in one inbox, lets an AI agent answer and sell, and lets staff take over at any moment. The chat apps and the wallet are [simulated](simulators.md), but they behave like real ones: they sign their webhooks, send them twice, go down and lose answers.

## The path of one message

```
customer ─▶ chat app ─▶ signed webhook ─▶ API: save event + message + job, in one transaction
                                                         │
dashboard ◀── live event ◀── Postgres ◀──────────────────┤
                                                         ▼
                                                      worker
            1. money and stock: "yes", a button, a transaction code   (code)
            2. too many messages?                                     (input guardrail)
            3. "thank you", "I want a human"                          (shortcuts)
            4. small or large model?                                  (router)
            5. model ⇄ tools                                          (agent loop)
            6. price, promise, link, language … checks                (output guardrails)
            7. save the reply and its delivery job, in one transaction
                                                         │
customer ◀── chat app ◀── deliver, retry, never send twice ◀┘
```

## What makes it different

Many chatbots are a prompt with a model behind it. Here the model is one part, and the least trusted one.

1. **The model chooses, code decides.** The model picks a product; code reads its price and stock, writes the offer, understands the "yes" and places the order. No model text can change a total. See [orders.md](orders.md).
2. **Every reply is checked before it is sent.** A price, link or promise that the store's data does not support is blocked. The model gets one chance to fix it, then the larger model, then a person. See [guardrail.md](guardrail.md).
3. **Code first, model second.** A thank-you, a request for a human, a "yes" to an order: no tokens, the same answer every time. See [shortcuts.md](shortcuts.md).
4. **It costs as little as it can.** Easy messages go to a small model, hard ones to a large one, and the rules for that are plain code. See [model-routing.md](model-routing.md).
5. **No message is lost or answered twice.** Jobs live in the same database as the messages and are saved in the same transaction. A killed worker, a lost answer and a doubled webhook were all tried on the running system. See [jobs.md](jobs.md) and [operations.md](operations.md).
6. **You can see why the AI said something.** Every model call, tool call and blocked draft is stored and shown in the dashboard. See [ai-log.md](ai-log.md).
7. **Quality is measured.** A fixed set of questions in English, Nepali, Roman Nepali and mixed language is scored before a prompt changes. See [evals.md](evals.md).
8. **People stay in charge.** Staff can take over, switch the AI off, see what it remembers about a customer and delete it. See [handoff.md](handoff.md) and [memory.md](memory.md).
9. **Stores are separated by the database itself,** not only by our queries. See [security.md](security.md).

## All components

| Topic | File |
|---|---|
| Guardrails | [guardrail.md](guardrail.md) |
| Rate limits | [rate-limit.md](rate-limit.md) |
| Retries | [retries.md](retries.md) |
| Agent loop and tools | [agent.md](agent.md) |
| Model layer and routing | [model-routing.md](model-routing.md) |
| Shortcuts (code before the model) | [shortcuts.md](shortcuts.md) |
| Prompt and context | [context.md](context.md) |
| Memory | [memory.md](memory.md) |
| AI log, tracing, logging, errors | [ai-log.md](ai-log.md) |
| Evaluations | [evals.md](evals.md) |
| Handoff to staff | [handoff.md](handoff.md) |
| Orders and payments | [orders.md](orders.md) |
| Webhooks and channels | [channels.md](channels.md) |
| Background jobs | [jobs.md](jobs.md) |
| Live updates | [live-updates.md](live-updates.md) |
| Security, login, stores | [security.md](security.md) |
| Running it: health, load, backup, deploy | [operations.md](operations.md) |
| Simulated apps and wallet | [simulators.md](simulators.md) |

## Left out on purpose

| Not here | Why |
|---|---|
| Vector search (RAG) | The catalog and the store information are small and structured. Word search finds the products the evals ask for, and the store information fits in the prompt. Vectors would add a second model and an index to keep fresh. They become useful with long documents or thousands of products. |
| Several agents talking to each other | One agent with five tools does the job. More agents mean more tokens and more ways to fail. |
| LangChain or another agent framework | The loop is about 100 lines. Owning it makes every step visible. |
| Redis, Kafka | Postgres already does the queue and the live events. One system to run and to back up. |
| A paid guardrail service | The checks that matter here compare a reply with our own database. No outside service has it. |
