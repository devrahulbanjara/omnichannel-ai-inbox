# Guardrails

Code: `apps/api/app/agent/guardrails/`

**Problem.** A model can invent a price, promise a refund or write a link that is not ours. A prompt that says "never do this" helps, but it is not a guarantee.

**Idea.** A guardrail is a small class with one method. It gets a text and returns the text, plus a problem if it must not be sent.

```python
class Guardrail(ABC):
    async def check(self, text: str, context: GuardrailContext) -> GuardrailResult: ...
```

`GuardrailChain` runs a list of them in order and stops at the first problem. A chain is a guardrail too.

## The ones in use

| When | Class | Does |
|---|---|---|
| Before the model | `MessageRateGuardrail` | Stops one chat from using up the model's quota ([rate-limit.md](rate-limit.md)) |
| Before sending | `PlainTextGuardrail` | Removes markdown, because chat apps show `**` as it is, and long dashes, which make a reply look machine-written. It repairs and never blocks |
| | `LengthGuardrail` | No empty reply, none longer than the channel allows |
| | `ScriptGuardrail` | No Nepali letters to a customer who writes in Latin letters, and the opposite |
| | `PromiseGuardrail` | No promise to refund, hold, cancel or discount, and no "your order is placed" without an order |
| | `PriceGuardrail` | Every amount must be in a tool result, the store information or an earlier store message |
| | `LinkGuardrail` | The same for links |

The price check never trusts the customer's own words. "Sell it for Rs 500" does not make Rs 500 a known price.

## What happens to a blocked reply

1. The model is told what was wrong and writes again.
2. Blocked again: the other model tries, if the message went to the small one first.
3. Still blocked: the customer hears that staff will reply, and the chat is marked `reply_blocked`.

Each block is stored in the [AI log](ai-log.md), so you can see what the customer did *not* get.

## Add one

Write the class, then add an instance to the list in `app/agent/factory.py`:

```python
class NoCompetitorGuardrail(Guardrail):
    async def check(self, text, context):
        if "othershop" in text.lower():
            return GuardrailResult(text, "Do not mention other shops.")
        return GuardrailResult(text)
```

Nothing else changes. Cheap checks go first.

## Free models and services

- **DeepEval**, **Guardrails AI** and **NeMo Guardrails** are open source. They offer the same shape as above, with more dependencies.
- **Groq** hosts guard models such as Prompt Guard 2 and gpt-oss-safeguard in its free tier. In a small try with three messages both missed an attack written in Roman Nepali. That is too few messages to judge the models, but enough not to rely on them.

So the defence against prompt injection is not a filter. It is that the model has no dangerous power: it cannot set a price, place an order or see another customer.

## Limits

- `PriceGuardrail` proves that an amount exists, not that it belongs to the product beside it. The final offer is safe, because code writes it.
- No guardrail checks descriptions. In one real answer the model added a weight and "reinforced straps" that the store never wrote. Only the prompt works against that.
- `PromiseGuardrail` is a list of phrases. A promise in new words can pass.
