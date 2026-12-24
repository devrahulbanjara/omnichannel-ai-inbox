# The agent and its tools

Code: `apps/api/app/agent/loop.py`, `factory.py`, `tools/`

**What an agent is.** A model in a loop. The model may ask for a tool; code runs it and gives back the result; the model goes on until it writes an answer.

```
question ─▶ model ─▶ "search_products(suitcase)" ─▶ code runs it ─▶ result ─▶ model ─▶ answer ─▶ guardrails
```

At most 5 model calls per model, then staff take over.

`factory.py` puts the agent together from its parts: router, shortcuts, tools, guardrails. To change the agent, change a list there. Tests build it with fake models the same way.

## Tools

| Tool | The model may | Code makes sure |
|---|---|---|
| `search_products` | look for products of this store | prices and stock come from the database |
| `prepare_order` | propose an order | code checks the details, computes the total and writes the offer |
| `my_orders` | read this customer's orders | nobody else's |
| `hand_to_staff` | call a person, with a reason | the customer is told with a fixed text |
| `remember_customer` | save a lasting fact, such as shoe size | only allowed kinds, never contact data |

**No dangerous tools.** The model cannot place an order, change a price, give a refund or message another customer. A trick that fools the model still finds nothing to use.

**The model never says who it acts for.** The store, the customer and the chat come from our code in `ToolContext`. They are not tool arguments, so the model cannot ask for another customer's data.

**Photos are added by code.** The model only names a product. Code finds it in the reply and adds a card with its photo, name and price from the database: at most 5, and not again until the customer asks for photos. So a card can never show an invented price, and it costs no extra model call. The pictures are drawings in `apps/api/static/products/`; only the first demo store has them.

A wrong tool call (bad JSON, unknown name) gives the model an error text to learn from, not a crash.

## Add a tool

Write a `Tool` subclass with a name, a description and a Pydantic class for the arguments, and add an instance in `factory.py`. The description is part of the prompt: say when to use the tool.
